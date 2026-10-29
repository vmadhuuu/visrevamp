"""Aggregate runs into baseline_comparison.csv / boundary_ablation.csv, graph diagnostics, figures.

Run: python -I src/aggregate.py s2abel aida aidaclean cweb wnedwiki
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
import matplotlib.ticker

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import OUT, ROOT, total_spent, write_json
from protocol import pool

METRICS = ["initial_accuracy", "final_accuracy", "benefit_direct", "benefit_propagated", "benefit", "damage", "wrong_to_wrong",
           "net_gain", "net_gain_propagated", "propagated_changes", "propagation_precision", "recall_repairable_errors",
           "errors_unresolved_frac", "abstained", "detection_precision", "detection_recall", "propagated_repairs_per_judgment",
           "damage_per_judgment", "harm_rate", "harm_rate_propagated", "llm_calls", "llm_cost_usd"]

ABLATION = {  # arm -> (graph construction, scorer, negatives, scope)
    "D0_blanket_same_surface": ("none: same normalized surface", "none (apply to all)", False, False),
    "D1p_emb_threshold_population": ("none: raw MiniLM cosine, same surface", "cosine to corrected-seed prototype >= tau", False, False),
    "D1g_emb_threshold_global": ("none: raw MiniLM cosine, any surface with same current label", "max cosine to a corrected seed >= tau", False, False),
    "D2_knn_lp_posonly": ("global k-NN (k=10) MiniLM cosine graph, cross-surface", "label spreading (alpha .9) >= tau", False, False),
    "D2n_knn_lp_posneg": ("global k-NN (k=10) MiniLM cosine graph, cross-surface", "label spreading, pos > neg and >= tau", True, False),
    "Cx_fused_proto_posneg_noGNN": ("VisRevamp ExactContextualKnn per surface (k=15, fused 5-channel cosine >= .35, semantic >= .45 or schema >= .65)", "fused-feature prototype + R1 gates (no GNN)", True, False),
    "C1_harmony_posonly": ("VisRevamp ExactContextualKnn per surface", "HarmonyGNN prototype + R1 gates", False, False),
    "C2_harmony_posneg": ("VisRevamp ExactContextualKnn per surface", "HarmonyGNN prototype + R1 gates", True, False),
    "C3_harmony_posneg_scope": ("VisRevamp ExactContextualKnn per surface", "HarmonyGNN prototype + R1 gates", True, True),
    "C3o_harmony_scope+ORACLE_authorization": ("VisRevamp ExactContextualKnn per surface", "C3 + simulated-oracle bulk authorization (+1 judgment/population)", True, True),
}

PLOT_ARMS = [  # fixed categorical order (validated palette slots 1-6)
    ("B_direct", "B direct only", "#2a78d6", "o"),
    ("C3_harmony_posneg_scope", "C VisRevamp (pos+neg+scope)", "#eb6834", "s"),
    ("D0_blanket_same_surface", "D0 same-surface blanket", "#1baf7a", "^"),
    ("D1p_emb_threshold_population", "D1 embedding threshold", "#eda100", "D"),
    ("D2n_knn_lp_posneg", "D2 k-NN label spreading", "#e87ba4", "v"),
    ("E_llm_inferred_rules", "E LLM-inferred rules", "#008300", "P"),
]


def load_runs(datasets: list[str]) -> pd.DataFrame:
    frames = [pd.read_csv(OUT / "runs" / f"free_arms_{ds}.csv") for ds in datasets if (OUT / "runs" / f"free_arms_{ds}.csv").exists()]
    if (OUT / "runs" / "llm_arms.csv").exists():
        frames.append(pd.read_csv(OUT / "runs" / "llm_arms.csv"))
    runs = pd.concat(frames, ignore_index=True)
    return runs[runs.dataset.isin(datasets)]


def summarise(runs: pd.DataFrame) -> pd.DataFrame:
    g = runs.groupby(["dataset", "pool", "arm", "budget"], dropna=False)
    mean = g[METRICS].mean().round(3)
    sd = g[["net_gain", "damage", "benefit_propagated"]].std().round(2).add_suffix("_sd")
    n = g.size().rename("trials")
    used = g.judgments_used.mean().rename("judgments_used_mean")
    out = pd.concat([n, used, mean, sd], axis=1).reset_index()
    out["feedback"] = np.where(out.budget == 0, "none (autonomous)", "SIMULATED oracle from reference labels")
    out["ground_truth"] = "benchmark reference labels (not independently adjudicated)"
    return out


def graph_diagnostics(ds: str) -> dict:
    """Edge density of the backend population graphs on the llm pool (explains C's coverage)."""
    from methods import _population_graph, register_frame

    frame = pool(ds, "test", "llm")
    register_frame(ds, frame)
    stats = []
    for key, members in frame.groupby("key"):
        ids = tuple(sorted(members.mention_id))
        a = _population_graph(ds, key, ids).adjacency
        deg = np.diff(a.indptr)
        n = len(ids)
        stats.append({"n": n, "edges": int(a.nnz // 2), "density": a.nnz / max(n * (n - 1), 1), "isolated": int((deg == 0).sum()),
                      "same_container_share": members.container_id.value_counts().iloc[0] / n})
    s = pd.DataFrame(stats)
    return {"populations": len(s), "mean_density": round(float(s.density.mean()), 3), "isolated_nodes_share": round(float(s.isolated.sum() / s.n.sum()), 3),
            "populations_fully_connected": int((s.density >= 0.999).sum()), "populations_with_no_edges": int((s.edges == 0).sum())}


def _grid(datasets: list[str]):
    """At most three panels per row; unused panels are hidden."""
    cols = min(3, len(datasets))
    rows = -(-len(datasets) // cols)
    fig, axes = plt.subplots(rows, cols, figsize=(5.2 * cols, 3.8 * rows), squeeze=False)
    for ax in axes.flat[len(datasets):]:
        ax.set_visible(False)
    return fig, axes


def plots(summary: pd.DataFrame, datasets: list[str]) -> None:
    fig_dir = ROOT / "figures"
    fig_dir.mkdir(exist_ok=True)
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#8a8a85",
                         "axes.labelcolor": "#3b3b38", "xtick.color": "#5c5c58", "ytick.color": "#5c5c58", "figure.facecolor": "#fcfcfb",
                         "axes.facecolor": "#fcfcfb"})
    pool_llm = summary[summary.pool == "llm"]
    # 1. Net gain vs judgments (with the autonomous agent as a reference line)
    fig, axes = _grid(datasets)
    for ax, ds in zip(axes.flat, datasets, strict=False):
        d = pool_llm[pool_llm.dataset == ds]
        for arm, label, color, marker in PLOT_ARMS:
            x = d[d.arm == arm].sort_values("budget")
            if x.empty:
                continue
            ax.plot(x.budget, x.net_gain, color=color, lw=2, marker=marker, ms=6, label=f"{label} (n={int(x.trials.min())})",
                    markeredgecolor="#fcfcfb", markeredgewidth=1.5)
        a = d[d.arm == "A_agent_conservative_verified"]
        if len(a):
            ax.axhline(a.net_gain.iloc[0], color="#8a8a85", lw=1.5, ls="--")
            ax.text(50, a.net_gain.iloc[0], "A agent alone (0 judgments) ", color="#5c5c58", fontsize=8, va="bottom", ha="right")
        ax.set_xscale("log")
        ax.set_xticks([2, 5, 10, 20, 50], ["2", "5", "10", "20", "50"])
        ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
        ax.set_xlabel("simulated reviewer judgments")
        ax.set_ylabel("net gain (benefit − damage)")
        ax.set_title(f"{ds} (label-blind 20-population pool)", fontsize=10, loc="left")
        ax.grid(axis="y", color="#e5e4df", lw=0.8)
    axes.flat[0].legend(frameon=False, fontsize=7, loc="upper left")
    fig.tight_layout()
    fig.savefig(fig_dir / "net_gain_vs_budget.png", dpi=180)
    plt.close(fig)
    # 2. Benefit-damage (propagated only), one point per budget
    fig, axes = _grid(datasets)
    for ax, ds in zip(axes.flat, datasets, strict=False):
        d = summary[(summary.pool == "full") & (summary.dataset == ds)]
        src = "full test pool"
        for arm, label, color, marker in PLOT_ARMS[1:5]:
            x = d[d.arm == arm].sort_values("budget")
            if x.empty:
                continue
            ax.plot(x.damage, x.benefit_propagated, color=color, lw=2, marker=marker, ms=6, label=label, markeredgecolor="#fcfcfb", markeredgewidth=1.5)
            ax.annotate(f"{label.split(' ')[0]} @50", (x.damage.iloc[-1], x.benefit_propagated.iloc[-1]), xytext=(4, 0), textcoords="offset points", fontsize=8, color="#3b3b38")
        lim = max(1.0, float(d[d.arm.isin([a for a, *_ in PLOT_ARMS])].benefit_propagated.max() or 1))
        ax.plot([0, lim], [0, lim], color="#c3c2b7", lw=1, ls=":")
        ax.text(lim * 0.6, lim * 0.62, "benefit = damage", color="#8a8a85", fontsize=7, rotation=0)
        ax.set_xlabel("correct links damaged (mean of 5 trials)")
        ax.set_ylabel("propagated repairs (excl. seeds)")
        ax.set_title(f"{ds} ({src}; budgets 2→50)", fontsize=10, loc="left")
        ax.grid(color="#e5e4df", lw=0.8)
    axes.flat[0].legend(frameon=False, fontsize=7, loc="lower right")
    fig.tight_layout()
    fig.savefig(fig_dir / "benefit_vs_damage.png", dpi=180)
    plt.close(fig)
    # 3. Quality-coverage: propagation precision vs propagated changes
    fig, axes = _grid(datasets)
    for ax, ds in zip(axes.flat, datasets, strict=False):
        d = pool_llm[pool_llm.dataset == ds]
        for arm, label, color, marker in PLOT_ARMS[1:]:
            x = d[d.arm == arm].sort_values("budget")
            x = x[x.propagated_changes > 0]
            if x.empty:
                continue
            cov = x.propagated_changes / d.initial_errors.iloc[0] if "initial_errors" in d else x.propagated_changes
            ax.plot(cov, x.propagation_precision, color=color, lw=2, marker=marker, ms=6, label=label, markeredgecolor="#fcfcfb", markeredgewidth=1.5)
            ax.annotate(f"{label.split(' ')[0]} @50", (cov.iloc[-1], x.propagation_precision.iloc[-1]), xytext=(4, -10), textcoords="offset points", fontsize=7, color="#3b3b38")
        ax.set_ylim(0, 1.05)
        ax.set_xlabel("propagated changes / initial errors in pool")
        ax.set_ylabel("propagation precision")
        ax.set_title(f"{ds} (llm pool; budgets 2→50)", fontsize=10, loc="left")
        ax.grid(color="#e5e4df", lw=0.8)
    axes.flat[0].legend(frameon=False, fontsize=7, loc="lower left")
    fig.tight_layout()
    fig.savefig(fig_dir / "quality_vs_coverage.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    datasets = sys.argv[1:]
    runs = load_runs(datasets)
    initial_errors = runs.groupby(["dataset", "pool"]).initial_errors.first()
    summary = summarise(runs)
    summary["initial_errors"] = [initial_errors.get((d, p)) for d, p in zip(summary.dataset, summary.pool, strict=True)]
    summary.to_csv(ROOT / "baseline_comparison.csv", index=False)
    abl = summary[summary.arm.isin(ABLATION)].copy()
    abl["graph_construction"] = abl.arm.map(lambda a: ABLATION[a][0])
    abl["scorer"] = abl.arm.map(lambda a: ABLATION[a][1])
    abl["uses_negatives"] = abl.arm.map(lambda a: ABLATION[a][2])
    abl["uses_scope"] = abl.arm.map(lambda a: ABLATION[a][3])
    cols = ["dataset", "pool", "arm", "graph_construction", "scorer", "uses_negatives", "uses_scope", "budget", "trials", "benefit_propagated",
            "damage", "net_gain_propagated", "net_gain", "net_gain_sd", "propagation_precision", "harm_rate_propagated", "abstained"]
    abl[cols].to_csv(ROOT / "boundary_ablation.csv", index=False)
    write_json(OUT / "graph_diagnostics.json", {ds: graph_diagnostics(ds) for ds in datasets})
    plots(summary, datasets)
    print("total LLM spend (ledger):", total_spent())
