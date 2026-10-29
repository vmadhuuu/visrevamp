"""Colorblind-safe PDF figures for simulation outputs."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from mpl_toolkits.axes_grid1.inset_locator import inset_axes

PALETTE = {
    "random": "#999999",
    "confidence": "#0072B2",
    "uniform_reannotate": "#E69F00",
    "adaptive": "#009E73",
    "size_greedy": "#CC79A7",
    "oracle_ranking_cell_only": "#D55E00",
}
LABELS = {
    "random": "Random",
    "confidence": "Label-blind risk",
    "uniform_reannotate": "Uniform reannotate",
    "adaptive": "Adaptive",
    "size_greedy": "Size greedy",
    "oracle_ranking_cell_only": "Oracle ranking, cell-only scope",
}


def _policy_figure(runs: pd.DataFrame, metric: str, ylabel: str, output: Path) -> None:
    compute_budgets = sorted(runs["compute_budget"].unique())
    fig, axes = plt.subplots(1, len(compute_budgets), figsize=(4.2 * len(compute_budgets), 4.2), sharey=True)
    axes = np.atleast_1d(axes)
    for ax, compute in zip(axes, compute_budgets, strict=True):
        subset = runs[runs["compute_budget"].eq(compute)]
        inset = inset_axes(ax, width="44%", height="42%", loc="lower right", borderpad=1.0)
        for policy, policy_label in LABELS.items():
            grouped = subset[subset["policy"].eq(policy)].groupby("human_effort_budget")[metric].mean().sort_index()
            if grouped.empty:
                continue
            style = "--" if policy == "oracle_ranking_cell_only" else "-"
            ax.plot(grouped.index, grouped.values, color=PALETTE[policy], linestyle=style, marker="o", markersize=3, label=policy_label)
            supplemental = grouped[grouped.index >= 40]
            inset.plot(supplemental.index, supplemental.values, color=PALETTE[policy], linestyle=style, marker=".", linewidth=1)
        ax.set_xscale("log")
        ax.set_xlim(1.8, 45)
        ax.set_xticks([2, 5, 10, 15, 25, 40], labels=["2", "5", "10", "15", "25", "40"])
        ax.set_title(f"Compute budget {compute}")
        ax.set_xlabel("Reviewer effort units")
        ax.grid(axis="y", color="#dddddd", linewidth=0.6)
        ax.spines[["top", "right"]].set_visible(False)
        inset.set_xscale("log")
        inset.set_xticks([75, 150, 300, 600], labels=["75", "150", "300", "600"], fontsize=6)
        inset.tick_params(axis="y", labelsize=6)
        inset.set_title("Saturation", fontsize=7)
        inset.grid(axis="y", color="#e5e5e5", linewidth=0.4)
    axes[0].set_ylabel(ylabel)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, frameon=False, fontsize=8)
    fig.subplots_adjust(left=0.06, right=0.99, bottom=0.15, top=0.78, wspace=0.24)
    fig.savefig(output, bbox_inches="tight")
    plt.close(fig)


def _scope_figure(scope: pd.DataFrame, output: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(9, 4), sharex=True)
    colors = ["#0072B2", "#E69F00", "#009E73", "#CC79A7"]
    for ax, metric, title in zip(axes, ["precision", "recall"], ["Affected-set precision", "Affected-set recall"], strict=True):
        taught = scope[scope["model"].eq("boundary_taught")]
        for color, tau in zip(colors, sorted(taught["tau"].unique())):
            values = taught[taught["tau"].eq(tau)].groupby("k")[metric].mean().sort_index()
            ax.plot(values.index, values.values, marker="o", color=color, label=f"Boundary taught, τ={tau:.2f}")
            baseline = scope[(scope["model"].eq("propagate_all")) & scope["tau"].eq(tau)][metric].mean()
            ax.axhline(baseline, color=color, linestyle=":", linewidth=1, label=f"Propagate all, τ={tau:.2f}")
        grasp = scope[scope["model"].eq("grasp_safe_propagate")][metric].mean()
        ax.axhline(grasp, color="#666666", linestyle="--", linewidth=1.2, label="GRASP safe propagate")
        ax.set_title(title)
        ax.set_xlabel("Positive examples and counterexamples (k each)")
        ax.set_xticks(sorted(taught["k"].unique()))
        ax.set_ylim(0, 1.02)
        ax.grid(axis="y", color="#dddddd", linewidth=0.6)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Mean over fixed seed sample")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, frameon=False, fontsize=7)
    fig.tight_layout(rect=(0, 0, 1, 0.79))
    fig.savefig(output, bbox_inches="tight")
    plt.close(fig)


def _risk_blind_spot_figure(risk: pd.DataFrame, output: Path) -> None:
    fig, ax = plt.subplots(figsize=(6.5, 4.2))
    classes = ["wrong-QID", "over-link", "under-link"]
    colors = ["#0072B2", "#D55E00", "#009E73"]
    bins = np.linspace(0, 1, 21)
    for label, color in zip(classes, colors, strict=True):
        values = risk.loc[risk["error_class"].eq(label), "risk_percentile"]
        if values.empty:
            continue
        ax.hist(values, bins=bins, density=True, histtype="step", linewidth=2,
                color=color, label=label)
    ax.axvline(0.9, color="#666666", linestyle=":", linewidth=1, label="Top-decile threshold")
    ax.set_xlabel("Corpus risk-score percentile")
    ax.set_ylabel("Density")
    ax.set_xlim(0, 1)
    ax.grid(axis="y", color="#dddddd", linewidth=0.6)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(output, bbox_inches="tight")
    plt.close(fig)


def create_all_plots(output: Path) -> None:
    runs = pd.read_csv(output / "runs.csv")
    scope = pd.read_csv(output / "scope_benchmark.csv")
    risk = pd.read_csv(output / "risk_blind_spot.csv")
    _policy_figure(runs, "net_benefit", "Net benefit", output / "net_benefit_vs_human_effort.pdf")
    _policy_figure(runs, "damage", "Damage", output / "damage_vs_human_effort.pdf")
    _policy_figure(runs, "trusted_coverage", "Trusted coverage", output / "trusted_coverage_vs_human_effort.pdf")
    _policy_figure(runs, "annotations_touched", "Annotations touched", output / "annotations_touched_vs_human_effort.pdf")
    _scope_figure(scope, output / "affected_set_precision_recall_vs_k.pdf")
    _risk_blind_spot_figure(risk, output / "risk_score_percentiles_by_error_class.pdf")
