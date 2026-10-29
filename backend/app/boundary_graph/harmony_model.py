"""HarmonyGNN in PyTorch: the frozen checkpoint of the offline final evaluation, run live.

The module classes are the ones the checkpoint was trained with (reproduce/harmony_gnn.py), so
`harmony.pt` loads with strict key and shape checking exactly as reproduce/step3_evaluate.py loads
it, and the forward pass is the same torch code. Only inference is kept: the EMA teacher update,
the masked training pass and the masking schedule are not needed to embed a population.

  * node features and graph tensors  <- reproduce/step1_build_cache.py and data.build
  * checkpoint, standardiser, embed  <- reproduce/step3_evaluate.py and HarmonyGNN.embed
  * prototype scoring                <- reproduce/visrevamp_repair.prototype_support

No app imports, so reproduce/check_backend_parity.py can load this file on its own and compare it
with the reference on all 923 evaluation populations.
"""

from __future__ import annotations

import hashlib
import io
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from scipy import sparse

TORCH_VERSION = torch.__version__
AUXILIARY_CHANNELS = ("schema", "candidate", "prediction", "lexical")
CHECKPOINT_FILES = ("harmony.pt", "standardiser.pt")


# ------------------------------------------------------------ model (reproduce/harmony_gnn.py)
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
    """Joint Structural Node Encoding (Eqns 6-8) + encoding cross-attention (Eqns 9-13)."""

    def __init__(self, in_dim, channels=128, heads=4):
        super().__init__()
        C = channels
        self.linear = nn.Linear(in_dim, C)  # Eqn 6
        self.mlp = nn.Sequential(nn.Linear(in_dim, 4 * C), nn.GELU(), nn.Linear(4 * C, C))  # Eqn 7
        self.wgcn1 = WGCN(in_dim, C, layers=1)  # 1-hop
        self.wgcn2 = WGCN(in_dim, C, layers=2)  # 2-hop
        self.gate = EdgeGate()
        self.attention = nn.MultiheadAttention(C, heads, batch_first=True)  # Eqns 9-11
        self.norm1, self.norm2 = nn.LayerNorm(C), nn.LayerNorm(C)
        self.project = nn.Linear(C, C)  # Eqn 12
        self.ffn = nn.Sequential(nn.Linear(C, 4 * C), nn.GELU(), nn.Linear(4 * C, C))  # Eqn 13
        self.norm_out = nn.LayerNorm(C)  # bounds the residual stream (stability adaptation)
        self.out_dim = 4 * C

    def forward(self, x, edge_index, edge_weight, degree):
        n = x.shape[0]
        gated = self.gate(edge_weight, degree[edge_index[0]], degree[edge_index[1]])
        adjacency = normalised_adjacency(gated, edge_index, n, x.device)
        tokens = torch.stack(
            [self.linear(x), self.mlp(x), self.wgcn1(x, adjacency), self.wgcn2(x, adjacency)],
            dim=1,
        )
        attended, _ = self.attention(tokens, tokens, tokens, need_weights=False)
        tokens = tokens + self.norm1(self.project(attended))  # Eqn 12
        tokens = tokens + self.norm2(self.ffn(tokens))  # Eqn 13
        return self.norm_out(tokens).reshape(n, -1)  # Eqns 14/15 Flatten


class HarmonyGNN(nn.Module):
    """The checkpoint's teacher-student container. Inference uses the EMA teacher only."""

    def __init__(self, in_dim, channels=128, heads=4):
        super().__init__()
        self.student = JointStructuralEncoder(in_dim, channels, heads)
        self.teacher = JointStructuralEncoder(in_dim, channels, heads)
        self.mask_token = nn.Parameter(torch.zeros(in_dim))  # training only; loaded, not used
        self.out_dim = self.student.out_dim

    @torch.no_grad()
    def embed(self, x, edge_index, edge_weight, degree):
        """Inference uses the teacher (the stable EMA target network) on the full graph."""
        return self.teacher(x, edge_index, edge_weight, degree)


# ------------------------------------------------------------------------------- checkpoint
@dataclass(frozen=True)
class HarmonyCheckpoint:
    model: HarmonyGNN
    mean: torch.Tensor
    std: torch.Tensor
    in_dim: int
    channels: int
    heads: int
    sha256: dict[str, str]


def load_checkpoint(directory: Path) -> HarmonyCheckpoint:
    """Load harmony.pt and standardiser.pt, refusing any file that does not match its manifest."""
    manifest = json.loads((directory / "manifest.json").read_text())
    loaded = {}
    for name in CHECKPOINT_FILES:
        data = (directory / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != manifest["sha256"][name]:
            raise ValueError(f"{name} does not match its manifest checksum")
        loaded[name] = torch.load(io.BytesIO(data), map_location="cpu", weights_only=True)
    in_dim, channels, heads = (int(manifest[key]) for key in ("in_dim", "channels", "heads"))
    model = HarmonyGNN(in_dim, channels=channels, heads=heads)
    model.load_state_dict(loaded["harmony.pt"])  # strict: every key and shape must match
    model.eval()
    stats = loaded["standardiser.pt"]
    return HarmonyCheckpoint(
        model, stats["mean"], stats["std"], in_dim, channels, heads, dict(manifest["sha256"])
    )


# ------------------------------------------------------------------- inputs (adaptation A2)
def node_features(semantic: np.ndarray, channels: dict[str, sparse.spmatrix]) -> np.ndarray:
    """[384-d semantic || mean and max similarity on each other channel], as in step1."""
    n = semantic.shape[0]
    aggregates = []
    for name in AUXILIARY_CHANNELS:
        matrix = channels[name].tocsr()
        similarity = (matrix @ matrix.T).toarray()
        np.fill_diagonal(similarity, 0.0)
        aggregates.append(similarity.sum(axis=1) / max(n - 1, 1))
        aggregates.append(similarity.max(axis=1) if n > 1 else np.zeros(n))
    auxiliary = np.column_stack(aggregates).astype(np.float32)
    return np.hstack([semantic.astype(np.float32), auxiliary]).astype(np.float32)


def graph_tensors(adjacency: sparse.spmatrix):
    """Edge index, float32 edge weights and normalised degree, exactly as data.build."""
    adjacency = adjacency.tocsr()
    n = adjacency.shape[0]
    rows = np.repeat(np.arange(n), np.diff(adjacency.indptr))
    weights = adjacency.data.astype(np.float32)
    dense = np.zeros((n, n), dtype=np.float32)
    dense[rows, adjacency.indices] = weights
    return (
        torch.from_numpy(np.vstack([rows, adjacency.indices]).astype(np.int64)),
        torch.from_numpy(weights),
        torch.from_numpy(dense.sum(1) / max(n - 1, 1)),
    )


def embed(checkpoint: HarmonyCheckpoint, x: np.ndarray, adjacency: sparse.spmatrix) -> torch.Tensor:
    """Teacher embedding of one population graph, computed as step3_evaluate.py computes it."""
    if x.shape[1] != checkpoint.in_dim:
        raise ValueError(f"HarmonyGNN expects {checkpoint.in_dim} input features, got {x.shape[1]}")
    edge_index, edge_weight, degree = graph_tensors(adjacency)
    features = (
        torch.from_numpy(np.asarray(x, dtype=np.float32)) - checkpoint.mean
    ) / checkpoint.std
    return checkpoint.model.embed(features, edge_index, edge_weight, degree)


# -------------------------------------------------------------------------------- scoring
def prototype_scores(
    embedding: torch.Tensor, positives: Sequence[int], negatives: Sequence[int]
) -> np.ndarray:
    """cos(cell, supporting prototype) - cos(cell, counterexample prototype).

    The evaluated case (a supporting example is present) runs prototype_support's exact ops.
    With counterexamples only (live-only, never evaluated) the score is -cos(cell,
    counterexample prototype), so it still leans away from the counterexample.
    """
    z = F.normalize(embedding, dim=1)
    signed = torch.zeros(z.shape[0], dtype=z.dtype)
    if positives:
        positive = F.normalize(z[list(positives)].mean(0, keepdim=True), dim=1)
        signed = (z @ positive.T).squeeze(1)
    if negatives:
        negative = F.normalize(z[list(negatives)].mean(0, keepdim=True), dim=1)
        signed = signed - (z @ negative.T).squeeze(1)
    return signed.detach().cpu().numpy()
