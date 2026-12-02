"""Amendment LJ-1 (decision 314): convention-relative references from a blind LLM judge, scored as LLM-judge references.

    cd backend
    .venv/bin/python -I scripts/eurovis/final_study/llm_judge.py collect OUT_DIR   # validate the judge's outputs, write references
    .venv/bin/python -I scripts/eurovis/final_study/llm_judge.py score             # Table 1 rows for R1/R2 and the Mewsli-9 R3
    .venv/bin/python -I scripts/eurovis/final_study/llm_judge.py simulate          # Section 6.2 on the R1 references (S3 asks P3 live once, recorded)

What the judge saw: only the review page's items (review_page.items(): the convention, the source and the text or table
with the mention marked) and a Wikidata lookup helper. It never saw an AI suggestion, a Convera output, a baseline or a
benchmark label. The labels are NOT human references and must never be reported as author or human references. The
author's sheets are not read or written. Scoring reuses single_author.score and score_mx's counting unchanged, with the
reference folder, process name and label pointed at evaluation/eurovis/final-study/llm-judge/.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[2]
STUDY = BACKEND.parent / "evaluation" / "eurovis" / "final-study"
LJ = STUDY / "llm-judge"
PROCESS = "llm_judge"
LABEL = ("LLM-judge references (one LLM annotator, blind to system outputs, baselines and benchmark labels; "
         "no human validation); not human or independent ground truth")
QID = re.compile(r"^Q[1-9][0-9]*$")
KINDS = ("concept", "entity", "none", "undecidable")
KEYS = {"R1": STUDY / "references" / "keys" / "R1_items.json", "R2": STUDY / "references" / "keys" / "R2_items.json",
        "R3": STUDY / "extension-mewsli9" / "references" / "keys" / "R3_keys.json"}
RESOLVED = {"R1": "R1_text.json", "R2": "R2_table.json", "R3": "R3_mewsli9.json"}


def wikidata(ids: list[str]) -> dict[str, dict]:
    out = {}
    for i in range(0, len(ids), 50):
        q = urllib.parse.urlencode({"action": "wbgetentities", "ids": "|".join(ids[i:i + 50]), "props": "labels|descriptions",
                                    "languages": "en", "format": "json"})
        req = urllib.request.Request("https://www.wikidata.org/w/api.php?" + q, headers={"User-Agent": "convention-judge/1.0 (research script)"})
        for wait in (0, 2, 5, 10):
            time.sleep(wait)
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    data = json.load(r)["entities"]
                break
            except Exception:  # noqa: BLE001
                data = None
        if data is None:
            raise SystemExit("Wikidata unreachable; nothing written")
        for k, e in data.items():
            out[k] = {"missing": True} if "missing" in e else {"label": e.get("labels", {}).get("en", {}).get("value", ""),
                                                                "description": e.get("descriptions", {}).get("en", {}).get("value", "")}
        time.sleep(1)
    return out


def collect(out_dir: Path) -> dict:
    sys.path.insert(0, str(HERE))
    import review_page  # noqa: PLC0415

    items = {(i["sheet"], i["item"]): i for i in review_page.items()}
    decisions: dict[tuple[str, str], dict] = {}
    problems = []
    for path in sorted(out_dir.glob("batch_*.json")):
        for d in json.loads(path.read_text()):
            k = (d.get("sheet"), d.get("item"))
            if k not in items:
                problems.append(f"{path.name}: unknown item {k}")
            elif k in decisions:
                problems.append(f"{path.name}: duplicate item {k}")
            else:
                decisions[k] = d
    problems += [f"missing decision for {k}" for k in items if k not in decisions]
    for k, d in decisions.items():
        kind, qid, it = d.get("kind"), (d.get("qid") or "").strip(), items[k]
        if kind not in KINDS:
            problems.append(f"{k}: kind {kind!r}")
        elif kind == "concept" and (not it["concept"] or qid != it["concept"]["qid"]):
            problems.append(f"{k}: concept answer must be the printed concept QID")
        elif kind == "entity" and not QID.match(qid):
            problems.append(f"{k}: entity needs a Q-number")
        elif kind == "undecidable" and not (d.get("reason") or "").strip():
            problems.append(f"{k}: undecidable needs a reason")
    entity_ids = sorted({d["qid"].strip() for d in decisions.values() if d.get("kind") in ("concept", "entity") and QID.match((d.get("qid") or "").strip())})
    facts = wikidata(entity_ids)
    problems += [f"{q}: not a Wikidata item" for q in entity_ids if q not in facts or facts[q].get("missing")]
    if problems:
        return {"status": "invalid; nothing written", "problems": problems[:40], "n_problems": len(problems)}

    LJ.joinpath("resolved").mkdir(parents=True, exist_ok=True)
    LJ.joinpath("judge_outputs").mkdir(exist_ok=True)
    summary = {}
    for sheet in ("R1", "R2", "R3"):
        keys = json.loads(KEYS[sheet].read_text())
        refs, kinds = {}, Counter()
        for item, key in keys.items():
            d = decisions[(sheet, item)]
            kind, qid = d["kind"], (d.get("qid") or "").strip()
            kinds[kind] += 1
            if kind in ("concept", "entity"):
                reference = f"entity:{qid}"
            elif kind == "none":
                reference = "not_established" if sheet == "R2" else "nil:"
            else:
                reference = "undecidable"
            refs[key["occurrence_id"]] = {"reference": reference, "item": item, "case": key["case"], "origin": "llm_judge",
                                          "reason": (d.get("reason") or "").strip(), "reason_origin": "llm_judge",
                                          "judge_confidence": d.get("confidence"), "wikidata_label": facts.get(qid, {}).get("label") if qid else None,
                                          **({"stratum": key["stratum"]} if "stratum" in key else {})}
        result = {"status": "complete", "sheet": sheet, "reference_process": PROCESS, "label": LABEL,
                  "agreement_statistics": "none (one LLM judge; no human validation)",
                  "counts": {"items": len(keys), "decided": len(refs), **dict(kinds),
                             "undecidable_excluded_from_denominators": kinds["undecidable"]},
                  "references": refs}
        (LJ / "resolved" / RESOLVED[sheet]).write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        summary[sheet] = result["counts"]
    for path in sorted(out_dir.glob("batch_*.json")):
        (LJ / "judge_outputs" / path.name).write_bytes(path.read_bytes())
    (LJ / "PROVENANCE.json").write_text(json.dumps({
        "amendment": "LJ-1 (docs/decisions.md 314)", "collected_at": datetime.now(UTC).isoformat(), "label": LABEL,
        "judge": "Claude (claude-opus-5-5), six fresh agents with no conversation history, one batch each (R1 x3, R2 x2, R3 x1)",
        "inputs": "review_page.items() only: convention, source, text or table with the mention marked; no AI suggestion, system output, "
                  "baseline or benchmark label", "tools": "a Wikidata search/get helper; no other file or web access",
        "instructions": "the reviewer rules of distribution/Reviewer_A/INSTRUCTIONS.md and the review page's decision order, condensed",
        "wikidata_check": f"all {len(entity_ids)} answer QIDs exist on Wikidata", "counts": summary}, indent=1) + "\n")
    return {"status": "written", "counts": summary, "folder": str(LJ)}


def score_r1_r2() -> dict:
    sys.path.insert(0, str(HERE))
    import single_author  # noqa: PLC0415

    single_author.SA, single_author.PROCESS, single_author.LABEL = LJ, PROCESS, LABEL
    single_author.SUMMARY, single_author.FIGURES = LJ / "summary", LJ / "figures"
    (LJ / "summary").mkdir(parents=True, exist_ok=True)
    out = single_author.score()
    path = LJ / "summary" / "table1_single_author.json"
    report = json.loads(path.read_text())
    report["agreement_statistics"] = "none (one LLM judge; no human validation)"
    (LJ / "summary" / "table1_llm_judge.json").write_text(json.dumps(report, indent=1) + "\n")
    path.unlink()
    return out | {"written": "llm-judge/summary/table1_llm_judge.json, llm-judge/figures/"}


def score_r3() -> dict:
    sys.path.insert(0, str(HERE.parent / "extension_mewsli9"))
    sys.path.insert(0, str(HERE))
    import ext  # noqa: F401,PLC0415  (rebinds fs_common to the extension; run in its own process)
    import fs_common  # noqa: PLC0415
    from score_mx import block  # noqa: PLC0415

    data = json.loads((LJ / "resolved" / RESOLVED["R3"]).read_text())
    refs = {o: {"reference": r["reference"], "case": r["case"]} for o, r in data["references"].items()}
    cond = {c: fs_common.read_jsonl(fs_common.RAW / f"predictions_{c}.jsonl") for c in ("B0", "B1", "B2")}
    nouns = {r["occurrence_id"] for r in cond["B1"]}
    out = {"label": LABEL, "status": "complete", "items": len(refs),
           "all": {c: block(rows, refs) for c, rows in cond.items() if c != "B1"},
           "nouns_matched": {c: block([r for r in rows if r["occurrence_id"] in nouns], refs) for c, rows in cond.items()}}
    (LJ / "summary").mkdir(parents=True, exist_ok=True)
    (LJ / "summary" / "table1_mewsli9_llm_judge.json").write_text(json.dumps(out, indent=1) + "\n")
    return {"written": "llm-judge/summary/table1_mewsli9_llm_judge.json"}


def simulate(args: list[str]) -> dict:
    """Section 6.2 on the LLM-judge R1 references: oracle_sim's frozen conditions, policy and metrics, unchanged, plus
    single_author's predeclared convention-cluster bootstrap. P3 answers (and any contextual answer a recompile needs)
    are recorded under llm-judge/recordings/api/, apart from the frozen recordings, and replayed on a rerun."""
    sys.path.insert(0, str(HERE))
    import oracle_sim  # noqa: PLC0415
    import single_author  # noqa: PLC0415
    from fs_common import RAW, read_jsonl, write_jsonl  # noqa: PLC0415

    conditions = (args[args.index("--conditions") + 1] if "--conditions" in args else "S1,S2,S3,S3_no_reason").split(",")
    seeds = list(range(1, (int(args[args.index("--seeds") + 1]) if "--seeds" in args else 25) + 1))
    data = json.loads((LJ / "resolved" / RESOLVED["R1"]).read_text())
    assert data["status"] == "complete" and data["reference_process"] == PROCESS
    references = {o: oracle_sim.Answer(v["reference"], v.get("reason", "")) for o, v in data["references"].items()}
    b2 = {r["occurrence_id"]: r for r in read_jsonl(RAW / "predictions_B2.jsonl") if r["modality"] == "text"}
    pool = sorted(o for o in b2 if o in references)
    case_of = {o: b2[o]["case"] for o in pool}
    initial, baseline = {o: b2[o]["resulting"] for o in pool}, {o: b2[o]["baseline"] for o in pool}
    factory = None
    if any(c.startswith("S3") for c in conditions):
        import api_system  # noqa: PLC0415  (the real HTTP API on a temporary database)

        from app.core.config import get_settings  # noqa: PLC0415

        api_system.API_DIR = LJ / "recordings" / "api"
        os.environ["REFERENCE_CONTEXTUAL_REPLAY"] = str(api_system.API_DIR)
        get_settings.cache_clear()
        factory = api_system.ApiSystem.factory()
    raw = LJ / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    runs, timing = [], {}
    for condition in conditions:
        start = time.time()
        for s in seeds:
            runs.append(oracle_sim.simulate(condition, s, pool, case_of, initial, baseline, references, factory))
            print(f"{condition} seed {s} done ({time.time() - start:.0f}s)", file=sys.stderr, flush=True)
        if condition in ("S1", "S2"):
            for s in seeds:
                runs.append(oracle_sim.simulate(f"{condition}_from_B0", s, pool, case_of, baseline, baseline, references, None))
        timing[condition] = round(time.time() - start, 1)
        write_jsonl(raw / f"oracle_steps_{condition}.jsonl", [st for r in runs if r.condition == condition for st in r.steps])
    summary = oracle_sim.summarize(runs, references, pool)
    for entry in summary.values():
        n = entry["propagated_changes"]
        entry["harmful_propagated_pct"] = entry["harmful_propagated"] / n if n else None
    primary = [c for c in conditions if c in ("S1", "S2", "S3", "S3_no_reason")]
    by_occurrence = single_author.correctness_by_occurrence(runs, references, pool, oracle_sim.BUDGETS)
    boot = single_author.curve_bootstrap(by_occurrence, case_of, primary, oracle_sim.BUDGETS)
    secondary = [c for c in ("S1_from_B0", "S2_from_B0") if c in by_occurrence]
    if secondary:  # the secondary start (B0), reported apart; the same bootstrap
        boot["secondary_from_B0"] = single_author.curve_bootstrap(by_occurrence, case_of, secondary, oracle_sim.BUDGETS)
    meta = {"reference_process": PROCESS, "label": LABEL, "pool": len(pool), "undecidable_in_pool": sum(1 for o in pool if not references[o].decidable),
            "not_a_user_study": True, "seconds_by_condition": timing, "run_at": datetime.now(UTC).isoformat()}
    (LJ / "summary").mkdir(parents=True, exist_ok=True)
    (LJ / "summary" / "oracle_curves_llm_judge.json").write_text(json.dumps(meta | {"conditions": summary, "convention_bootstrap": boot}, indent=1) + "\n")
    (LJ / "summary" / "oracle_refinements_llm_judge.json").write_text(json.dumps(meta | {"accounting": oracle_sim.refinement_accounting(runs, references)},
                                                                                    indent=1) + "\n")
    return {c: {"alc_mean": round(v["alc_mean"], 4), "acc": [round(x, 4) for x in v["accuracy_mean_by_budget"]]} for c, v in summary.items()}


def explore(args: list[str]) -> dict:
    """Amendment EX-1 (decision 315), EXPLORATORY and post hoc: the frozen S3 with one change, P3 is also asked when
    agent_revision is among the routed actions but not first. Written to separate files; the frozen 6.2 outputs are
    not touched."""
    sys.path.insert(0, str(HERE))
    import api_system  # noqa: PLC0415
    import oracle_sim  # noqa: PLC0415
    import single_author  # noqa: PLC0415
    from fs_common import RAW, read_jsonl, write_jsonl  # noqa: PLC0415

    from app.core.config import get_settings  # noqa: PLC0415

    api_system.API_DIR = LJ / "recordings" / "api"
    os.environ["REFERENCE_CONTEXTUAL_REPLAY"] = str(api_system.API_DIR)
    get_settings.cache_clear()
    API = api_system.API  # noqa: N806

    class ExploreSystem(api_system.ApiSystem):
        def challenge(self, case_id: str, oid: str, answer: Any, with_reason: bool) -> dict[str, Any]:
            out = super().challenge(case_id, oid, answer, with_reason)
            if out.get("error") or out.get("p3_called") or "agent_revision" not in (out.get("routed_actions") or []):
                return out
            c = self._case(case_id)
            reply = self.client.post(f"{API}/challenges/{out['challenge_id']}/agent-revision", json={"contextual": True})
            out.update({"p3_called": True, "p3_http": reply.status_code, "explore_second_option": True})
            if reply.status_code != 200:
                out["error"] = reply.text[:300]
                return out
            option = reply.json()
            out.update({"p3_kind": option.get("kind"), "expectation": option.get("expectation"), "extra": option.get("extra"),
                        "distinction": option.get("distinction"), "description": option.get("description")})
            if option.get("kind") == "agent_revision":
                out["after_labels"] = {d["occurrence_id"]: (c["decisions"].get(d["occurrence_id"]) or api_system.resulting(d["after"]))
                                       for d in option["preview"].get("diffs", [])}
                out["_option"] = option
            return out

    seeds = list(range(1, (int(args[args.index("--seeds") + 1]) if "--seeds" in args else 25) + 1))
    data = json.loads((LJ / "resolved" / RESOLVED["R1"]).read_text())
    references = {o: oracle_sim.Answer(v["reference"], v.get("reason", "")) for o, v in data["references"].items()}
    b2 = {r["occurrence_id"]: r for r in read_jsonl(RAW / "predictions_B2.jsonl") if r["modality"] == "text"}
    pool = sorted(o for o in b2 if o in references)
    case_of = {o: b2[o]["case"] for o in pool}
    initial, baseline = {o: b2[o]["resulting"] for o in pool}, {o: b2[o]["baseline"] for o in pool}
    factory = ExploreSystem.factory()
    runs = []
    start = time.time()
    for s in seeds:
        runs.append(oracle_sim.simulate("S1", s, pool, case_of, initial, baseline, references, None))
        runs.append(oracle_sim.simulate("S3_explore", s, pool, case_of, initial, baseline, references, factory))
        print(f"S3_explore seed {s} done ({time.time() - start:.0f}s)", file=sys.stderr, flush=True)
    write_jsonl(LJ / "raw" / "oracle_steps_S3_explore.jsonl", [st for r in runs if r.condition == "S3_explore" for st in r.steps])
    summary = oracle_sim.summarize(runs, references, pool)
    boot = single_author.curve_bootstrap(single_author.correctness_by_occurrence(runs, references, pool, oracle_sim.BUDGETS), case_of,
                                         ["S1", "S3_explore"], oracle_sim.BUDGETS)
    accounting = oracle_sim.refinement_accounting(runs, references)
    steps = [st for r in runs if r.condition == "S3_explore" for st in r.steps]
    p3 = [st for st in steps if (st.get("challenge") or {}).get("p3_called")]
    accounting["S3_explore"]["p3_outcomes"] = dict(Counter(str(st["challenge"].get("p3_kind") or st["challenge"].get("error", "")[:80]) for st in p3))
    accounting["S3_explore"]["p3_distinct_occurrences"] = len({st["queried"] for st in p3})
    meta = {"amendment": "EX-1 (decision 315)", "status": "EXPLORATORY, post hoc; not the frozen 6.2 result", "reference_process": PROCESS, "label": LABEL,
            "pool": len(pool), "seconds": round(time.time() - start, 1), "run_at": datetime.now(UTC).isoformat()}
    (LJ / "summary" / "oracle_explore_llm_judge.json").write_text(json.dumps(meta | {"conditions": summary, "convention_bootstrap": boot,
                                                                                      "accounting": accounting}, indent=1) + "\n")
    return {"accounting": accounting["S3_explore"], "alc": {c: round(v["alc_mean"], 4) for c, v in summary.items()},
            "acc": {c: [round(x, 4) for x in v["accuracy_mean_by_budget"]] for c, v in summary.items()}}


def plot() -> str:
    """The Section 6.2 figure from summary/oracle_curves_llm_judge.json (+ the EX-1 summary, if present): (a) accuracy vs
    budget from Convera's automatic annotations, (b) each strategy's paired accuracy gain over instance-only correction."""
    import matplotlib  # noqa: PLC0415

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    data = json.loads((LJ / "summary" / "oracle_curves_llm_judge.json").read_text())
    boot = data["convention_bootstrap"]
    budgets = boot["budgets"]
    ink, muted, grid = "#0b0b0b", "#52514e", "#e8e7e1"
    blue, orange, green = "#1f5fbf", "#eb6834", "#22a06b"  # validated: CVD dE >= 8.3 all pairs, blue-green 26
    plt.rcParams.update({"font.size": 7, "font.family": "sans-serif", "axes.edgecolor": "#c3c2b7", "axes.labelcolor": ink,
                         "xtick.color": muted, "ytick.color": muted, "pdf.fonttype": 42})
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.4), dpi=300)

    def frame(ax, title, ylabel):
        ax.set_title(title, fontsize=7, color=ink, loc="left")
        ax.set_xticks(budgets)
        ax.set_xlim(-2, 62)
        ax.set_xlabel("Oracle judgments")
        ax.set_ylabel(ylabel)
        ax.grid(axis="y", color=grid, linewidth=0.5)
        ax.tick_params(length=2)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)

    explore_path = LJ / "summary" / "oracle_explore_llm_judge.json"
    explore = json.loads(explore_path.read_text())["convention_bootstrap"] if explore_path.is_file() else None
    curves = boot["curves"] | ({"S3_explore": explore["curves"]["S3_explore"]} if explore else {})
    # S3 and S1 are identical at every budget in the frozen run (no challenge reached P3), so one line carries both.
    assert curves["S3"]["mean"] == curves["S1"]["mean"]
    style = {"linestyle": "-", "linewidth": 1.5}
    series = [("S3", "Instance-only correction", blue), ("S2", "Fixed-scope propagation", orange)]
    if explore:  # EX-1, exploratory: drawn beside (never instead of) the frozen conditions
        series.append(("S3_explore", "Convera", green))  # caption/text disclose that this line is the post hoc EX-1 condition

    ax = axes[0]
    for key, name, color in series:
        c = curves[key]
        ax.plot(budgets, [100 * x for x in c["mean"]], color=color, label=name, **style)
    frame(ax, "(a) Accuracy, starting from Convera's annotations", "Accuracy (%)")
    ax.set_ylim(74, 88)
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=len(labels), frameon=False, fontsize=6.4, handlelength=2.6,
               columnspacing=2.2, bbox_to_anchor=(0.5, 1.0))

    ax = axes[1]
    ax.plot(budgets, [0.0] * len(budgets), color=blue, **style)
    diffs = [("S1-S2", orange)] + ([("S1-S3_explore", green)] if explore else [])
    for key, color in diffs:
        d = (explore if key.endswith("explore") else boot)["paired_differences"][key]  # stored as S1 minus the other
        ax.fill_between(budgets, [-100 * x[1] for x in d["ci95"]], [-100 * x[0] for x in d["ci95"]], color=color, alpha=0.13,
                        linewidth=0)
        ax.plot(budgets, [-100 * x for x in d["mean"]], color=color, **style)
    frame(ax, "(b) Gain over instance-only correction", "Accuracy difference (points)")
    ax.set_ylim(-4.5, 4.5)
    fig.tight_layout(w_pad=2.0, rect=(0, 0, 1, 0.93))
    out = LJ / "figures"
    out.mkdir(exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(out / f"fig_oracle_simulation_llm_judge.{ext}")
    plt.close(fig)
    return str(out / "fig_oracle_simulation_llm_judge.pdf")


def main(argv: list[str]) -> None:
    if argv[:1] == ["plot"]:
        print(plot())
        return
    if argv[:1] == ["collect"] and len(argv) == 2:
        print(json.dumps(collect(Path(argv[1]).expanduser()), indent=1))
    elif argv[:1] == ["explore"]:
        print(json.dumps(explore(argv[1:]), indent=1))
    elif argv[:1] == ["simulate"]:
        print(json.dumps(simulate(argv[1:]), indent=1))
    elif argv[:1] == ["score"]:
        print(json.dumps(score_r1_r2(), indent=1))
        r3 = subprocess.run([sys.executable, "-I", __file__, "score-r3"], capture_output=True, text=True, check=True)
        print(r3.stdout.strip())
    elif argv[:1] == ["score-r3"]:
        print(json.dumps(score_r3(), indent=1))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
