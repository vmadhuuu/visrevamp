"""Phase 46: faithful adaptations of HarmonyGNNs and HeroFilter.

HarmonyGNNs  - Xue & Wu, ICLR 2026 (arXiv:2504.11699 as H^3GNNs). Equation numbers below refer
               to that paper.
HeroFilter   - Zhang et al., NeurIPS 2025 (arXiv:2510.10864). Equation numbers likewise.

THREE ADAPTATIONS ARE REQUIRED. Each is forced by our setting and documented in the report:

  (A1) WGCN edge weights. The paper's WGCN (Eqn 5) uses a FREE learnable scalar per edge,
       A_hat_ij = e_ij, which is well defined because it trains transductively on one fixed
       graph. We train across 923 disjoint population graphs and must generalise to unseen
       ones, so the free per-edge parameter becomes a SHARED FUNCTION of that edge's observable
       similarity and endpoint degrees. The mechanism -- learned, non-uniform, per-edge message
       weighting that can suppress dissimilar neighbours -- is preserved; only its
       parameterisation becomes inductive.

  (A2) HeroFilter frequency weights. Eqn 6 defines g(Lambda) = sum_k sigma(w_k * Lambda^k) with
       w_k in R^n, one weight per eigenvalue of that graph. n varies per population, so w_k
       cannot transfer. We parameterise w_k as a shared function of the eigenvalue itself,
       w_k(lambda) = MLP(lambda)_k, which keeps the filter frequency-specific and adaptive
       while making it size-agnostic.

  (A3) Input feature space. The fused five-channel vector uses per-population vocabularies for
       schema/candidate/prediction/lexical, so it is not a common space. We use the 384-d MiniLM
       semantic channel, which is identical across populations, concatenated with
       population-invariant aggregate similarities from the other four channels.

The reviewer evidence is converted to a boundary score by PROTOTYPE SCORING on the learned
representation. No Poisson or clamped propagation runs underneath either model.
"""
import math

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F


# --------------------------------------------------------------------------- shared utilities
def normalised_adjacency(weights, index, n, device):
    """Symmetric normalisation of a weighted adjacency with self-loops: D^-1/2 (A+I) D^-1/2."""
    dense = torch.zeros(n, n, device=device)
    dense[index[0], index[1]] = weights
    dense = dense + torch.eye(n, device=device)
    degree = dense.sum(1).clamp(min=1e-8).pow(-0.5)
    return degree.unsqueeze(1) * dense * degree.unsqueeze(0)


class EdgeGate(nn.Module):
    """Adaptation A1: a shared edge-weight function replacing the paper's free per-edge scalar."""

    def __init__(self, hidden=16):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(3, hidden), nn.GELU(), nn.Linear(hidden, 1))

    def forward(self, similarity, degree_source, degree_target):
        features = torch.stack([similarity, degree_source, degree_target], dim=-1)
        return F.softplus(self.net(features)).squeeze(-1) * similarity


class WGCN(nn.Module):
    """Weighted GCN, Eqn 5: H^(l+1) = sigma(A_hat H^(l) W^(l)), A_hat learned per edge."""

    def __init__(self, in_dim, out_dim, layers):
        super().__init__()
        dims = [in_dim] + [out_dim] * layers
        self.layers = nn.ModuleList(nn.Linear(dims[i], dims[i + 1]) for i in range(layers))

    def forward(self, x, adjacency):
        for index, layer in enumerate(self.layers):
            x = adjacency @ layer(x)
            if index < len(self.layers) - 1:
                x = F.gelu(x)
        return x


class JointStructuralEncoder(nn.Module):
    """Joint Structural Node Encoding (Eqns 6-8) + encoding cross-attention (Eqns 9-13).

    f(v) = [ f_Linear(v) || f_MLP(v) || H^(1)(v) || H^(2)(v) ]  -- four C-dim tokens (Eqn 8),
    mixed by a Transformer block over the S=4 token axis, exactly as the paper does.
    """

    def __init__(self, in_dim, channels=128, heads=4):
        super().__init__()
        C = channels
        self.linear = nn.Linear(in_dim, C)                                   # Eqn 6
        self.mlp = nn.Sequential(nn.Linear(in_dim, 4 * C), nn.GELU(),
                                 nn.Linear(4 * C, C))                        # Eqn 7
        self.wgcn1 = WGCN(in_dim, C, layers=1)                               # 1-hop
        self.wgcn2 = WGCN(in_dim, C, layers=2)                               # 2-hop
        self.gate = EdgeGate()
        self.attention = nn.MultiheadAttention(C, heads, batch_first=True)   # Eqns 9-11
        self.norm1, self.norm2 = nn.LayerNorm(C), nn.LayerNorm(C)
        self.project = nn.Linear(C, C)                                       # Eqn 12
        self.ffn = nn.Sequential(nn.Linear(C, 4 * C), nn.GELU(), nn.Linear(4 * C, C))  # Eqn 13
        # The residual stream of Eqns 12-13 is otherwise unbounded. With an EMA teacher that
        # lags the student, an unbounded stream makes the student-teacher gap self-amplifying
        # and training diverges (observed: loss 2.3e2 -> 4.1e11). A final feature normalisation
        # bounds the representation that Eqns 14/15 flatten, and is what "Norm(.) is a feature
        # normalization function" implies for the encoder output.
        self.norm_out = nn.LayerNorm(C)
        self.out_dim = 4 * C

    def forward(self, x, edge_index, edge_weight, degree):
        n = x.shape[0]
        gated = self.gate(edge_weight, degree[edge_index[0]], degree[edge_index[1]])
        adjacency = normalised_adjacency(gated, edge_index, n, x.device)
        tokens = torch.stack([self.linear(x), self.mlp(x),
                              self.wgcn1(x, adjacency), self.wgcn2(x, adjacency)], dim=1)
        attended, _ = self.attention(tokens, tokens, tokens, need_weights=False)
        tokens = tokens + self.norm1(self.project(attended))                 # Eqn 12
        tokens = tokens + self.norm2(self.ffn(tokens))                       # Eqn 13
        return self.norm_out(tokens).reshape(n, -1)                          # Eqns 14/15 Flatten


class HarmonyGNN(nn.Module):
    """Teacher-student predictive SSL (Sec 2.2.2-2.2.3). Teacher is an EMA of the student."""

    def __init__(self, in_dim, channels=128, heads=4, momentum=0.996):
        super().__init__()
        self.student = JointStructuralEncoder(in_dim, channels, heads)
        self.teacher = JointStructuralEncoder(in_dim, channels, heads)
        self.teacher.load_state_dict(self.student.state_dict())              # Psi_0 = Phi_0
        for parameter in self.teacher.parameters():
            parameter.requires_grad_(False)
        self.mask_token = nn.Parameter(torch.randn(in_dim))                  # Sec 2.2.1
        self.momentum = momentum
        self.out_dim = self.student.out_dim

    @torch.no_grad()
    def update_teacher(self):
        """Eqn 1: Psi_i = alpha * Psi_{i-1} + (1 - alpha) * Phi_i."""
        for teacher, student in zip(self.teacher.parameters(), self.student.parameters()):
            teacher.mul_(self.momentum).add_(student, alpha=1.0 - self.momentum)
        for teacher, student in zip(self.teacher.buffers(), self.student.buffers()):
            teacher.copy_(student)

    def forward(self, x, edge_index, edge_weight, degree, mask):
        masked = torch.where(mask.unsqueeze(1), self.mask_token.expand_as(x), x)
        student = self.student(masked, edge_index, edge_weight, degree)
        with torch.no_grad():
            teacher = self.teacher(x, edge_index, edge_weight, degree)
        return student, teacher

    @torch.no_grad()
    def embed(self, x, edge_index, edge_weight, degree):
        """Inference uses the teacher (the stable EMA target network) on the full graph."""
        return self.teacher(x, edge_index, edge_weight, degree)


def difficulty_mask(n, ratio, difficulty, exploitation, generator):
    """Node-Difficulty Driven Dynamic Masking, +Prob variant (Eqn 17).

    p_v = p0 + delta_v,  p0 = (1 - r) * R,  delta_v = (Diffi(v) / Diffi_max) * r * R
    """
    if difficulty is None or float(difficulty.max()) <= 0:
        probability = torch.full((n,), ratio)
    else:
        p0 = (1.0 - exploitation) * ratio
        delta = (difficulty / difficulty.max()) * exploitation * ratio
        probability = (p0 + delta).clamp(0.0, 1.0)
    mask = torch.rand(n, generator=generator) < probability
    if not mask.any():                    # sanity check called for in Sec 2.2.5
        mask[torch.randint(n, (1,), generator=generator)] = True
    return mask


# ------------------------------------------------------------------------------- HeroFilter
class SpectralPatcher(nn.Module):
    """HeroFilter Patcher, Eqns 6-9, with adaptation A2 for cross-graph transfer."""

    def __init__(self, order=3, hidden=16):
        super().__init__()
        self.order = order
        self.frequency = nn.Sequential(nn.Linear(1, hidden), nn.GELU(),
                                       nn.Linear(hidden, order))             # w_k(lambda)

    def relevance(self, eigenvalues, eigenvectors):
        weights = self.frequency(eigenvalues.unsqueeze(-1))                  # (n, K)
        powers = torch.stack([eigenvalues ** (k + 1) for k in range(self.order)], dim=-1)
        response = torch.sigmoid(weights * powers).sum(-1)                   # g(Lambda), Eqn 6
        return eigenvectors @ torch.diag(response) @ eigenvectors.T          # R, Eqn 7


class HeroFilter(nn.Module):
    """Patcher + dual-axis Mixer (Eqns 10-11) with a binary boundary head."""

    def __init__(self, in_dim, hidden=128, patch=8, order=3):
        super().__init__()
        self.patch = patch
        self.patcher = SpectralPatcher(order)
        self.embed = nn.Linear(in_dim, hidden)
        self.norm_patch, self.norm_feature = nn.LayerNorm(hidden), nn.LayerNorm(hidden)
        self.patch_mix = nn.Sequential(nn.Linear(patch, 2 * patch), nn.GELU(),
                                       nn.Linear(2 * patch, patch))          # Eqn 10
        self.feature_mix = nn.Sequential(nn.Linear(hidden, 2 * hidden), nn.GELU(),
                                         nn.Linear(2 * hidden, hidden))      # Eqn 11
        self.head = nn.Linear(hidden, 1)
        self.out_dim = hidden

    def forward(self, x, eigenvalues, eigenvectors):
        n = x.shape[0]
        relevance = self.patcher.relevance(eigenvalues, eigenvectors)
        p = min(self.patch, n)
        top = torch.topk(relevance, p, dim=1).indices                        # Eqn 8
        features = self.embed(x)
        patches = features[top]                                              # Eqn 9: (n, p, h)
        if p < self.patch:
            patches = F.pad(patches, (0, 0, 0, self.patch - p))
        mixed = patches + self.patch_mix(
            self.norm_patch(patches).transpose(1, 2)).transpose(1, 2)        # Eqn 10
        mixed = mixed + self.feature_mix(self.norm_feature(mixed))           # Eqn 11
        pooled = mixed.mean(dim=1)                                           # global aggregation
        return pooled, self.head(pooled).squeeze(-1)
