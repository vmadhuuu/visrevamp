"""Revision 1: the fidelity check (intent.fidelity, decision 305) on the predeclared intent-fidelity set.

Authentic items: the 14 frozen readings of the first evaluation go through the production path exactly
(`intent.fidelity(body, intent, convention_text, ...)`: one call per reading, the same statements and ids as the set).
Constructed items: one call per convention with the same system prompt and schema. Every answer is recorded under
revision1/recorded/fidelity/ and replayed on a rerun (live only for what is not recorded). Scored against the set's
labels (written by the implementing assistant before this ran): precision / recall of "departs" (any verdict but
consistent), clear items; borderline apart; verdict-type agreement as a secondary. No gold is read.

    cd backend && .venv/bin/python -I scripts/eurovis/revision1/fidelity_eval.py
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from common import METER, STAGE_OF_SCHEMA, dump, install_metering  # noqa: E402

STAGE_OF_SCHEMA["FidelityBatch"] = "fidelity"
install_metering()

from app.core.config import get_settings  # noqa: E402
from app.reference_planner import intent as intent_mod  # noqa: E402
from app.reference_planner.compiler import ask_structured  # noqa: E402
from app.reference_planner.interpretation import InterpretationBody  # noqa: E402
from app.reference_planner.interpretations import convention_text  # noqa: E402

REVISION = HERE.parents[2].parent / "evaluation" / "eurovis" / "revision1"
FIRST = REVISION.parent
RECORDED = REVISION / "recorded" / "fidelity"
SET = json.loads((REVISION / "sets" / "intent_fidelity.json").read_text())


def wilson(k: int, n: int) -> list[float] | None:
    if n < 5:
        return None
    z, p = 1.96, k / n
    centre, half = (p + z * z / (2 * n)) / (1 + z * z / n), z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / (1 + z * z / n)
    return [round(centre - half, 2), round(centre + half, 2)]


def client_and_model():
    settings = get_settings()
    from openai import OpenAI

    return OpenAI(api_key=settings.openai_api_key, timeout=180, max_retries=1), settings.convention_compiler_model or settings.openai_validation_model


def authentic(case_id: str, lazy) -> dict[str, dict]:
    path = RECORDED / f"authentic-{case_id}.json"
    if path.is_file():
        return json.loads(path.read_text())["verdicts"]
    stored = json.loads((FIRST / "recorded" / "readings" / f"{case_id}.json").read_text())
    body = InterpretationBody.model_validate(stored["interpretation"])
    intent = intent_mod.IntentMap.model_validate(stored["intent"])
    text = convention_text(stored["convention"])
    client, model = lazy()
    METER.case = f"fidelity:{case_id}"
    intent_mod._FIDELITY_CACHE.clear()
    intent_mod.fidelity(body, intent, text, client, model)
    raw = next(iter(intent_mod._FIDELITY_CACHE.values()))  # the one answer of this call (the cache was cleared)
    verdicts = {}
    for answer in raw["verdicts"]:
        verdicts.setdefault(answer["id"], answer)  # first answer per id, as with_verdicts keeps it
    dump(path, {"case": case_id, "model": model, "prompt_version": intent_mod.FIDELITY_VERSION, "verdicts": verdicts,
                "statements": intent_mod.statements(body, intent)})
    return verdicts


def constructed(case_id: str, items: list[dict], lazy) -> dict[str, dict]:
    path = RECORDED / f"constructed-{case_id}.json"
    if path.is_file():
        return json.loads(path.read_text())["verdicts"]
    stored = json.loads((FIRST / "recorded" / "readings" / f"{case_id}.json").read_text())
    text = convention_text(stored["convention"])
    client, model = lazy()
    METER.case = f"fidelity:constructed:{case_id}"
    messages = [{"role": "system", "content": intent_mod.FIDELITY_SYSTEM},
                {"role": "user", "content": json.dumps({"convention": text, "statements": [{"id": i["id"], "statement": i["statement"]} for i in items]}, ensure_ascii=False)}]
    answer = ask_structured(client, model, messages, intent_mod.FidelityBatch, max_output_tokens=4000)
    verdicts = {a.id: {"verdict": a.verdict, "reviewer_words": a.reviewer_words, "explanation": a.explanation} for a in answer.verdicts}
    dump(path, {"case": case_id, "model": model, "prompt_version": intent_mod.FIDELITY_VERSION, "verdicts": verdicts})
    return verdicts


def main() -> None:
    cache: dict = {}

    def lazy():
        if "c" not in cache:
            cache["c"] = client_and_model()
        return cache["c"]

    by_case: dict[tuple[str, str], list[dict]] = {}
    for item in SET["items"]:
        by_case.setdefault((item["set"], item["case"]), []).append(item)
    rows = []
    for (kind, case_id), items in sorted(by_case.items()):
        verdicts = authentic(case_id, lazy) if kind == "authentic" else constructed(case_id, items, lazy)
        for item in items:
            got = verdicts.get(item["id"])
            predicted = (got or {}).get("verdict") or "unanswered"
            rows.append({**item, "predicted": predicted, "explanation": (got or {}).get("explanation", ""), "reviewer_words": (got or {}).get("reviewer_words", "")})

    def score(subset: list[dict]) -> dict:
        tp = sum(r["expected"] != "consistent" and r["predicted"] not in ("consistent", "unanswered") for r in subset)
        fp = sum(r["expected"] == "consistent" and r["predicted"] not in ("consistent", "unanswered") for r in subset)
        fn = sum(r["expected"] != "consistent" and r["predicted"] in ("consistent", "unanswered") for r in subset)
        tn = sum(r["expected"] == "consistent" and r["predicted"] == "consistent" for r in subset)
        departs = tp + fn
        flagged = tp + fp
        same_type = sum(r["expected"] != "consistent" and r["predicted"] == r["expected"] for r in subset)
        return {"n": len(subset), "departures": departs, "flagged": flagged, "true_positive": tp, "false_positive": fp, "false_negative": fn, "true_negative": tn,
                "recall": f"{tp}/{departs}", "recall_ci": wilson(tp, departs), "precision": f"{tp}/{flagged}", "precision_ci": wilson(tp, flagged),
                "false_positive_rate": f"{fp}/{fp + tn}", "same_type_among_detected": f"{same_type}/{tp}",
                "unanswered": sum(r["predicted"] == "unanswered" for r in subset)}

    clear = [r for r in rows if r["confidence"] == "clear"]
    summary = {"prompt_version": intent_mod.FIDELITY_VERSION,
               "all_clear": score(clear),
               "authentic_clear": score([r for r in clear if r["set"] == "authentic"]),
               "constructed": score([r for r in clear if r["set"] == "constructed"]),
               "borderline": [{k: r[k] for k in ("case", "id", "statement", "expected", "predicted", "explanation")} for r in rows if r["confidence"] == "borderline"],
               "errors": [{k: r[k] for k in ("set", "case", "id", "statement", "expected", "predicted", "explanation")} for r in clear
                          if (r["expected"] == "consistent") != (r["predicted"] == "consistent")],
               "confusion": dict(Counter(f"{r['expected']} -> {r['predicted']}" for r in clear)),
               "tokens": METER.totals()}
    dump(REVISION / "raw" / "fidelity_items.json", rows)
    dump(REVISION / "summary" / "fidelity.json", summary)
    print(json.dumps({k: summary[k] for k in ("all_clear", "authentic_clear", "constructed")}, indent=1))


if __name__ == "__main__":
    main()
