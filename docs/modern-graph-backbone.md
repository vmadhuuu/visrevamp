# Final graph backbone: HarmonyGNN vs HeroFilter vs poisson_hybrid

**Phase 46.** Development for all architecture and hyperparameter selection; one confirmatory
held-out pass with nothing retuned. No production code changed. **This phase closes backend
algorithm exploration.**

> **Status: adopted, and running live since 2026-09-29.** The offline final evaluation runs it in
> the standalone [`reproduce/`](../reproduce/) package (PyTorch). The live backend runs the same
> frozen checkpoint in PyTorch (`backend/app/boundary_graph/harmony_model.py`, decision 148),
> selected in `live_mechanism.yaml`. [`check_backend_parity.py`](../reproduce/check_backend_parity.py)
> compares it with the reference on all 923 evaluation populations: identical scores, zero Change
> mismatches, and its decisions re-score the corpus to 3,185 repairs and net +2,969.
> View 5 visualizes the live proposals; it is not a visualization of the corpus results in this
> document (decision 147).

## Recommendation

**Ship HarmonyGNN + R1** — shipped to the live backend on 2026-09-29, running the PyTorch
checkpoint itself (see Status above).

| Held-out, 368 populations | Newly correct | Broken | Net | Harm rate | Precision | Recall | Corpus F1 | ms/pop |
|---|---|---|---|---|---|---|---|---|
| `poisson_hybrid` + R1 *(current)* | 1,140 | 30 | 1,110 | 0.0251 | 0.9556 | 0.8108 | 0.7700 | 3.03 |
| **HarmonyGNN + R1** | **1,146** | **24** | **1,122** | **0.0202** | **0.9655** | **0.8151** | **0.7702** | 3.17 |
| HeroFilter + R1 | 1,113 | **19** | 1,094 | **0.0164** | 0.9587 | 0.7916 | 0.7699 | 2.56 |

HarmonyGNN is better on every quality axis: more cells repaired, **20% fewer broken**, higher
precision, higher recall, equal-or-better F1, and a 5% runtime cost. It satisfies all three
adoption conditions.

**But the margin is thin and you should know exactly how thin.**

---

## 1. Exact adaptations from each published architecture

Both papers were read in full before implementation. Equation numbers refer to
[H³GNNs / HarmonyGNNs, arXiv:2504.11699](https://arxiv.org/pdf/2504.11699) and
[HeroFilter, arXiv:2510.10864](https://arxiv.org/pdf/2510.10864).

### Implemented faithfully

**HarmonyGNN** — Joint Structural Node Encoding (Eqn 8) as four C-dim tokens: linear projection
(Eqn 6), MLP projection (Eqn 7), 1-hop WGCN and 2-hop WGCN (Eqn 5); encoding cross-attention as
a Transformer block over the S=4 token axis (Eqns 9–13); flattened student/teacher outputs
(Eqns 14–15); latent whole-graph prediction loss over all nodes (Eqn 2); EMA teacher
(Eqn 1) initialised identically to the student; masked node modelling with a learnable mask
token; node-difficulty dynamic masking, **+Prob** variant (Eqns 16–17) with random warm-up,
including the paper's sanity check against degenerate masks. C = 128, D = 4C = 512, R = 0.5,
r = 0.5, α = 0.996.

**HeroFilter** — learnable polynomial spectral filter (Eqn 6), node–node relevance matrix by
exact eigendecomposition (Eqn 7), top-p patching (Eqns 8–9), and the dual-axis Mixer with
patch-mixing (Eqn 10) and feature-mixing (Eqn 11) plus global patch aggregation. We use the
**exact** spectral patcher rather than the Fast-HeroFilter Neumann approximation (Eqns 12–15),
because our populations are small enough for exact eigendecomposition (1 s for all 555
development graphs) — the more faithful choice.

### Three adaptations were required

**A1 — WGCN edge weights become a shared function.** Eqn 5 sets `Â_ij = e_ij`, a *free learnable
scalar per edge*, which is well defined because the paper trains transductively on one fixed
graph. We train across 923 disjoint population graphs and must generalise to unseen ones, so the
free per-edge parameter becomes a shared function of that edge's observable similarity and its
endpoint degrees. The mechanism — learned, non-uniform, per-edge weighting able to suppress
dissimilar neighbours — is preserved; only the parameterisation becomes inductive.

**A2 — HeroFilter frequency weights become a function of the eigenvalue.** Eqn 6 uses
`w_k ∈ ℝⁿ`, one weight per eigenvalue of *that* graph. Since n varies per population, `w_k`
cannot transfer. We parameterise `w_k(λ)` as a shared MLP of the eigenvalue, keeping the filter
frequency-specific and adaptive while making it size-agnostic.

**A3 — Input feature space.** The fused five-channel vector cannot be used directly: schema,
candidate, prediction and lexical are per-population vocabularies (3–73 dims, varying — verified
by probe), so there is no common input space. We use the 384-d MiniLM semantic channel, which is
identical across every population, concatenated with eight population-invariant aggregate
similarities (mean and max) from the other four channels.

### One stability fix, and it is not cosmetic

**The first HarmonyGNN training run diverged**: loss 2.3×10² → 7.7×10⁸ → 5.7×10¹⁰ → 4.1×10¹¹.

The residual stream of Eqns 12–13 applies `Norm(·)` to each *sublayer output*, leaving the
stream itself unbounded. That is stable against a fixed target, but the teacher here is an EMA
that *lags* the student: if the student's representation scale grows, the teacher trails it, the
student–teacher gap widens, gradients grow, and the scale grows further. Self-amplifying.

Fix: a final feature normalisation on the encoder output before Eqns 14/15 flatten it, plus
gradient clipping at 1.0. The paper states "Norm(·) is a feature normalization function such as
layer norm", so bounding the representation the loss is computed on is consistent with it.
After the fix, loss falls monotonically 80.85 → 6.42 over 60 epochs.

**Training budget.** The paper runs 200 epochs on one graph — 200 gradient updates. We batch
over 555 graphs, so 60 epochs is 33,300 updates, already far more optimisation than the paper's
setting. Loss curves are recorded in the artifacts.

### Converting reviewer evidence to a boundary score

**No Poisson or clamped propagation runs underneath either model.** For HarmonyGNN the frozen
teacher embeds the population, and the score is cosine similarity to the corrected-positive
prototype minus, when a counterexample exists, similarity to the counterexample prototype.
HeroFilter is supervised and conditions on the evidence through its inputs (positive/negative
indicators and prototype similarities), emitting a per-node logit.

The only step retained from VisRevamp is the **population-relative calibration** — dividing the
signed score by its own spread over untaught cells — because R1's authorization thresholds are
*defined* on that scale. This is a calibration of the new model's output, not a fallback to the
old operator, and it is applied identically to both backbones.

### One design point the comparison forced

In the reference mechanism, one-sided (clamped) evidence is decided by the path-product
connection measure **alone** — the support array is never consulted. Left unchanged, the backbone
could only ever matter on the ~40% of populations with two-sided evidence. The phase brief asks
that one-sided evidence be scored "relative to the corrected positive seed/prototype", so for
both modern backbones we additionally require the model's own dominance to clear a threshold τ,
selected on development. **τ = 0 reproduces the reference behaviour exactly and was in the
grid**, so the selection could have rejected the model score entirely.

## 2. Development selection

Reference on development: net 1,865, harm rate 0.0363.

| τ | HarmonyGNN net | HarmonyGNN harm | HeroFilter net | HeroFilter harm |
|---|---|---|---|---|
| 0.0 | 1,846 | 0.0310 | 1,890 | 0.0281 |
| 0.5 | 1,846 | 0.0310 | **1,944** | **0.0000** |
| 0.7 | 1,846 | 0.0310 | 1,944 | 0.0000 |
| **0.9** | **1,847** | **0.0305** | 1,942 | 0.0000 |

Rule, declared in advance: maximise net subject to harm rate ≤ the reference. **Frozen:
τ_HarmonyGNN = 0.9, τ_HeroFilter = 0.5.** Held-out was then opened once.

## 3. Confirmatory held-out results

![Backbone comparison](benchmarks/phase46-backbone/backbone-comparison.png)

### Strata — the backbone only matters where Phase 42 said it would

| Stratum | Method | Net | Harm rate | Recall |
|---|---|---|---|---|
| **Heterogeneous** (n=193) | poisson_hybrid | 332 | 0.0723 | 0.6340 |
| | **HarmonyGNN** | **344** | **0.0587** | **0.6445** |
| | HeroFilter | 325 | 0.0485 | 0.6025 |
| **Two-sided** (n=152) | poisson_hybrid | 147 | 0.0355 | 0.4461 |
| | **HarmonyGNN** | **160** | **0.0000** | **0.4665** |
| | HeroFilter | 152 | 0.0057 | 0.4461 |
| Homogeneous (n=175) | poisson_hybrid | 778 | 0.0000 | 0.9317 |
| | HarmonyGNN | 778 | 0.0000 | 0.9317 |
| | HeroFilter | 769 | 0.0000 | 0.9210 |
| One-sided (n=216) | poisson_hybrid | 963 | 0.0234 | 0.9285 |
| | HarmonyGNN | 962 | 0.0235 | 0.9276 |
| | HeroFilter | 942 | 0.0183 | 0.9031 |

**On two-sided evidence HarmonyGNN breaks zero cells**, against 5 for the reference, while
raising recall. On homogeneous and one-sided populations it is indistinguishable from the
reference — as it should be, since there is no heterophily to resolve.

### Paired bootstrap, 2,000 resamples

| Method | Net difference | 95% CI | P(worse) | Better / worse populations | Non-inferior (5% margin) |
|---|---|---|---|---|---|
| **HarmonyGNN** | **+12** | [−3, +34] | 0.128 | 2 / 2 | **yes** |
| HeroFilter | −16 | [−42, +7] | 0.899 | 4 / 13 | yes |

### How thin the win actually is

**HarmonyGNN changes the outcome on 4 of 368 populations (1.1%).** The whole effect is:

| Population | poisson_hybrid | HarmonyGNN | Δ | |
|---|---|---|---|---|
| `buenos aires` | 1 | 9 | **+8** | two-sided, heterogeneous |
| `london` | **−5** | **+1** | **+6** | two-sided, heterogeneous |
| `→` | 2 | 1 | −1 | two-sided, heterogeneous |
| `1997` | 7 | 6 | −1 | one-sided, heterogeneous |

The confidence interval includes zero. **This is not a demonstrated improvement in net repair;
it is non-inferiority plus a directional gain concentrated in two populations.** Notably one of
them is `london`, a known damage case that goes from **net −5 to +1**.

The damage reduction is on a slightly firmer footing — 30 broken cells to 24 — but rests on the
same small set.

HeroFilter differs on 17 of 368 populations and regresses, with `1991` alone at −9.

## 4. Why HeroFilter loses, and it is about our setting

HeroFilter's Patcher exists to select spectrally relevant neighbours *beyond* the immediate
neighbourhood, because "traditional GNNs aggregate over immediate neighbors, implicitly assuming
local homophily." Our graphs make that motivation void:

| | |
|---|---|
| Median population size | **10 nodes** (p25 = 6, p75 = 17, max 561) |
| Median edge density | **1.000** |
| Populations effectively complete (density ≥ 0.9) | **78.6%** |
| Populations where k=15 reaches every node | **73.3%** |
| Labelled nodes per population | **exactly 2, always** |

In 78.6% of our graphs every node is already an immediate neighbour of every other node — there
is no "beyond" to reach. HeroFilter is also supervised, and it fit development to a training loss
of 0.009 while regressing on held-out, which is the expected shape of overfitting.

**HarmonyGNN's self-supervised formulation is the better fit for exactly this reason**: it needs
no labels, and its architecture explicitly carries non-graph branches (linear and MLP
projections) alongside the graph branches, which is what keeps it useful when message passing on
a near-complete graph is uninformative.

## 5. Adoption decision

| Condition | Result |
|---|---|
| Does not materially increase collateral damage | **Reduces it**: 30 → 24 broken, harm 0.0251 → 0.0202 ✓ |
| Statistically / operationally non-inferior in net repair | **+12**, CI [−3, +34], passes the 5% margin ✓ |
| Equal or better corpus F1 | **0.7702 ≥ 0.7700** ✓ |

All three met. **Adopt HarmonyGNN + R1.** HeroFilter regresses and is not adopted.

Note the F1 gain is **+0.0002**, below the "+0.001 would be enough" figure in the brief. Adoption
rests on the three stated conditions — all satisfied — plus the damage reduction and the
methodological fit, not on a corpus-level performance claim.

## 6. Method-section sentences for the paper

Scope: these sentences describe the evaluated system in `reproduce/`. The interactive workspace runs
the same mechanism (the same PyTorch checkpoint, parity-verified), so a figure of View 5 may say it shows HarmonyGNN
+ R1 proposals for one live session. It must not present them as the corpus result.

> VisRevamp's repair-boundary inference is built on HarmonyGNNs (Xue & Wu, ICLR 2026), a
> self-supervised graph encoder that harmonises homophilic and heterophilic structure by encoding
> each node jointly through linear, MLP and weighted-GCN projections and fusing them with
> cross-attention, trained by teacher–student latent prediction under node-difficulty-driven
> masking. We adapt it in three ways: its per-edge weights become a shared function of observable
> edge similarity so the encoder transfers across mention populations rather than a single fixed
> graph; the encoder operates on the population-invariant semantic channel augmented with
> aggregate cross-channel similarities; and reviewer evidence is converted into a boundary score
> by prototype similarity in the learned space rather than by label propagation. Because the
> encoder is trained without annotation labels, no gold entity information enters graph
> construction, representation learning or inference.

## 7. Caveats

1. **The net-repair gain is not statistically demonstrated.** +12 with a 95% CI of [−3, +34],
   arising from 4 of 368 populations. Adoption rests on non-inferiority plus reduced damage.
2. **Asymmetric supervision, faithful to each paper.** HarmonyGNN sees no gold at any stage;
   HeroFilter trains on development labels. HeroFilter therefore had an advantage and still lost.
3. **HarmonyGNN's first training run diverged** and required the stability fix in §1. The
   reported model is the fixed one; the divergence is recorded in the artifacts.
4. **Oracle-reviewer simulation throughout** (`docs/decisions.md` entry 120).
5. **One confirmatory pass.** The bootstrap is an uncertainty estimate on that measurement.
6. **PyTorch is a new dependency** for this backbone. It was installed in an isolated scratchpad
   environment for the experiment; shipping HarmonyGNN would add it to the backend, which is a
   real deployment cost to weigh against a +0.0002 F1 gain.
7. Populations with fewer than 5 occurrences and multi-repair scenarios remain excluded.

## Reproducing

`reproduce/` is a standalone package that rebuilds the graphs, trains the encoder and scores the
corpus. See `reproduce/README.md`.

## Artifacts

- `docs/benchmarks/phase46-backbone/backbone-comparison.{png,svg,pdf}`
- `docs/benchmarks/phase46-backbone/results.json` — development grid, frozen τ, held-out metrics,
  strata, paired bootstrap, per-population differences
- `docs/benchmarks/phase46-backbone/training.json` — loss curves, the divergence record and fix
- `docs/benchmarks/phase46-backbone/scripts/` — models, data assembly, inference, training,
  evaluation, plotting
