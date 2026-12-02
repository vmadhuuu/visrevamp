"""EuroVis evaluation: OFFLINE replay of A and B from the recordings (no network, no model, no gold).

Held-out cases: the frozen reading (recorded/readings), the pinned Wikidata snapshot (recorded/kg) and the
recorded P2 answers (recorded/contextual, run 2 in recorded/contextual-run2) give A, B and B-run-2 per
occurrence (raw/predictions_*.jsonl). Development cases replay their existing recordings in tests/fixtures
(raw/dev_predictions_*.jsonl). Each replay is computed twice and must be byte-identical (6.3 determinism).

Run: cd backend && .venv/bin/python -I scripts/eurovis/replay.py
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BACKEND, PROTOCOL, RAW, RECORDED, SUMMARY, dump, occurrence_rows  # noqa: E402

from app.reference_planner import contextual  # noqa: E402
from app.reference_planner.cases import load_case  # noqa: E402
from app.reference_planner.compilation import evaluate  # noqa: E402
from app.reference_planner.contextual import ReplayProvider  # noqa: E402
from app.reference_planner.interpretation import InterpretationBody  # noqa: E402
from app.reference_planner.interpretations import contextual_stage, convention_text  # noqa: E402
from app.reference_planner.kg import ReplayKG  # noqa: E402

FIXTURES = BACKEND / "tests" / "fixtures"


def replay_case(case_id: str, convention: dict, body: InterpretationBody, kg_path: Path, answers: list[tuple[str, Path]]) -> dict[str, list[dict]]:
    case = load_case(case_id)
    text = convention_text(convention)
    snapshot = json.loads(kg_path.read_text())
    facts = snapshot.get("facts", {})
    out: dict[str, list[dict]] = {}
    timings: dict[str, float] = {}
    t = time.perf_counter()
    plain = evaluate(case, "eurovis", text, body, ReplayKG.from_file(kg_path), [])
    timings["A"] = time.perf_counter() - t
    assert not plain.kg_gaps, f"{case_id}: A has KG gaps under replay: {plain.kg_gaps[:5]}"
    out["A"] = occurrence_rows(case, plain, "A", facts)
    for name, path in answers:
        contextual._CACHE.clear()
        kg = ReplayKG.from_file(kg_path)
        t = time.perf_counter()
        results, run = contextual_stage(case_id, convention, body, kg, ReplayProvider(path), "", requested=True)
        result = evaluate(case, "eurovis", text, body, kg, [], contextual=results, contextual_run=run)
        timings[name] = time.perf_counter() - t
        rows = occurrence_rows(case, result, name, facts)
        for r in rows:
            r["stage_status"] = run.status
            r["stage_unanswered"] = run.unanswered
            r["stage_kg_gaps"] = len(run.kg_gaps) + len(result.kg_gaps)
        out[name] = rows
    out["_timings"] = [{"case": case_id, **{k: round(v, 4) for k, v in timings.items()}}]  # type: ignore[list-item]
    return out


def digest(rows: list[dict]) -> str:
    return hashlib.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def held_out() -> tuple[dict[str, list[dict]], dict]:
    tables: dict[str, list[dict]] = {"A": [], "B": [], "B_run2": []}
    checks: dict = {}
    timings = []
    for case_id in PROTOCOL["splits"]["held_out_contextual"]["cases"]:
        reading = RECORDED / "readings" / f"{case_id}.json"
        if not reading.is_file():
            checks[case_id] = {"missing": "no recorded reading (inference failed or not run)"}
            continue
        spec = json.loads(reading.read_text())
        body = InterpretationBody.model_validate(spec["interpretation"])
        answers = [("B", RECORDED / "contextual" / f"{case_id}.json"), ("B_run2", RECORDED / "contextual-run2" / f"{case_id}.json")]
        first = replay_case(case_id, spec["convention"], body, RECORDED / "kg" / f"{case_id}.json", answers)
        second = replay_case(case_id, spec["convention"], body, RECORDED / "kg" / f"{case_id}.json", answers)
        checks[case_id] = {k: {"rows": len(first[k]), "sha256": digest(first[k]), "identical_on_second_replay": digest(first[k]) == digest(second[k])}
                           for k in ("A", "B", "B_run2")}
        timings += first["_timings"]
        for k in ("A", "B", "B_run2"):
            tables[k] += first[k]
    tables["_timings"] = timings
    return tables, checks


def development() -> tuple[dict[str, list[dict]], dict]:
    """The development cases' existing recordings (decisions 281-290), replayed the same way."""
    tables: dict[str, list[dict]] = {"A": [], "B": []}
    checks: dict = {}
    for case_id in ("reddit-el-he", "reddit-el-money", "reddit-el-people", "biodivtab-actinobacteria"):
        path = FIXTURES / "conventions" / "contextual" / f"{case_id}.json"
        if not path.is_file():
            path = FIXTURES / "conventions" / f"{case_id}.json"
        spec = json.loads(path.read_text())
        body = InterpretationBody.model_validate(spec["interpretation"])
        first = replay_case(case_id, spec["convention"], body, FIXTURES / "kg" / f"{case_id}.json", [("B", FIXTURES / "contextual" / f"{case_id}.json")])
        second = replay_case(case_id, spec["convention"], body, FIXTURES / "kg" / f"{case_id}.json", [("B", FIXTURES / "contextual" / f"{case_id}.json")])
        checks[case_id] = {k: {"rows": len(first[k]), "identical_on_second_replay": digest(first[k]) == digest(second[k])} for k in ("A", "B")}
        for k in ("A", "B"):
            tables[k] += first[k]
    return tables, checks


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True, default=str) + "\n" for r in rows), encoding="utf-8")


def main() -> None:
    tables, checks = held_out()
    for k in ("A", "B", "B_run2"):
        write_jsonl(RAW / f"predictions_{k}.jsonl", tables[k])
    dev, dev_checks = development()
    for k in ("A", "B"):
        write_jsonl(RAW / f"dev_predictions_{k}.jsonl", dev[k])
    dump(SUMMARY / "replay_determinism.json", {"held_out": checks, "development": dev_checks, "replay_seconds": tables["_timings"],
                                               "note": "each replay computed twice in one process from the recordings only; identical = byte-identical per-occurrence rows"})
    assert "app.evaluation.reference_gold" not in sys.modules
    bad = [(c, k) for c, v in {**checks, **dev_checks}.items() for k, x in v.items() if isinstance(x, dict) and not x.get("identical_on_second_replay")]
    print("replayed:", {k: len(v) for k, v in tables.items() if not k.startswith("_")}, "| non-identical:", bad or "none")


if __name__ == "__main__":
    main()
