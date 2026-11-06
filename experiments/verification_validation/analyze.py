"""Summarise outputs/results.json into outputs/summary.md (simulated reviewers; preliminary only)."""

from __future__ import annotations

import json
import random
from collections import Counter
from pathlib import Path
from statistics import mean, median

HERE = Path(__file__).resolve().parent
R = json.loads((HERE / "outputs" / "results.json").read_text())
MEDIUM = {p["id"]: p["medium"] for p in R["populations"]}
BUDGETS = ["0", "1", "2", "3", "5", "8"]
QUESTION = ["dsv", "largest_reach", "uncertainty", "diversity", "random", "dsv_noisy15", "oracle_best"]
MENTION = ["mention_uncertainty", "mention_random"]


def value(runs: list[dict], budget: str, metric: str) -> float:
    return mean(run[budget].get(metric, 0) for run in runs)


def table(draft: str, medium: str, metric: str) -> list[str]:
    lines = ["| method | " + " | ".join(f"B={b}" for b in BUDGETS) + " |", "|---" * (len(BUDGETS) + 1) + "|"]
    for method in QUESTION + MENTION:
        runs = R["runs"].get(f"{draft}|{method}", {})
        pops = [p for p in runs if MEDIUM[p] == medium]
        if not pops:
            continue
        lines.append(f"| {method} | " + " | ".join(f"{sum(value(runs[p], b, metric) for p in pops):.1f}" for b in BUDGETS) + " |")
    if draft == "gold_intent":
        runs = R["runs"]["none|mention_uncertainty_nodraft"]
        pops = [p for p in runs if MEDIUM[p] == medium]
        lines.append("| mention_uncertainty_nodraft (B+1 mentions) | " + " | ".join(f"{sum(value(runs[p], b, metric) for p in pops):.1f}" for b in BUDGETS) + " |")
    return lines


def paired(draft: str, a: str, b: str, budget: str, medium: str) -> str:
    ra, rb = R["runs"][f"{draft}|{a}"], R["runs"][f"{draft}|{b}"]
    pops = [p for p in ra if p in rb and MEDIUM[p] == medium]
    diffs = [value(ra[p], budget, "net") - value(rb[p], budget, "net") for p in pops]
    rng = random.Random(0)
    boots = sorted(mean(rng.choice(diffs) for _ in diffs) for _ in range(2000))
    wins = sum(d > 0 for d in diffs), sum(d < 0 for d in diffs)
    return f"{a} − {b}: mean {mean(diffs):+.2f} per population [95% CI {boots[50]:+.2f}, {boots[1949]:+.2f}], wins/losses {wins[0]}/{wins[1]} of {len(pops)}"


def main() -> None:
    out = ["# Simulated comparison (PRELIMINARY: oracle reviewers, not humans)", ""]
    for medium in ("table", "text"):
        pops = [p for p in R["populations"] if p["medium"] == medium]
        heading = (f"## {medium}: {len(pops)} held-out populations, {sum(p['gold'] for p in pops)} gold-labelled mentions, "
                   f"AI correct {sum(p['ai_correct'] for p in pops)}")
        out += [heading, ""]
        for draft in ("gold_intent", "ai_majority"):
            for metric in ("net", "repairs", "damage", "abstained", "inspected"):
                out += [f"### {draft} · {metric} (sum over populations; B = questions or mentions after the draft)", "", *table(draft, medium, metric), ""]
            out += [f"Paired differences in net repairs ({draft}, {medium}):", ""]
            for budget in ("1", "3", "8"):
                for other in ("largest_reach", "uncertainty", "diversity", "random", "mention_uncertainty"):
                    try:
                        out.append(f"- B={budget}: " + paired(draft, "dsv", other, budget, medium))
                    except (KeyError, ZeroDivisionError, IndexError):
                        pass
            out.append("")
    ranking = R["ranking"]
    out += ["## Ranking audit (first question pool, gold-intent draft)", "",
            f"- pools: {len(ranking)}; median pool size {median(r['n'] for r in ranking.values())}",
            f"- Spearman(score, |affected|): median {median(r['rho_score_size'] for r in ranking.values()):.2f}",
            f"- Spearman(score, balance): median {median(r['rho_score_balance'] for r in ranking.values()):.2f}",
            f"- top question is also the largest-reach question: {sum(r['top_is_largest'] for r in ranking.values())}/{len(ranking)}",
            f"- top question is the most balanced split: {sum(r['top_is_most_balanced'] for r in ranking.values())}/{len(ranking)}", ""]
    for draft in ("gold_intent", "ai_majority"):
        logs = [entry for key, log in R["logs"].items() if key.startswith(draft) for entry in log]
        kinds = Counter(e["kind"] for e in logs)
        amended = [e for e in logs if e["amended"]]
        keep_ai = [e for e in amended if e["kind"] == "exception"]
        out += [f"## Questions asked by dsv ({draft})", "",
                f"- asked {len(logs)}: {dict(kinds)}; answered with an amendment {len(amended)}",
                f"- amendments that restore the AI's current links (exceptions): {len(keep_ai)}, of which the AI's links in the group were coherent (≥80% one link): {sum(e['ai_coherent'] for e in keep_ai)}",
                f"- questions whose simulated answer kept the draft unchanged (no information gained for the plan): {len(logs) - len(amended)}", ""]
    (HERE / "outputs" / "summary.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
