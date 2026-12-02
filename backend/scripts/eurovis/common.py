"""Shared helpers of the EuroVis evaluation package (evaluation/eurovis). No gold is read here."""

from __future__ import annotations

import json
import sys
import threading
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

BACKEND = Path(__file__).resolve().parents[2]
ROOT = BACKEND.parent
EVAL = ROOT / "evaluation" / "eurovis"
RECORDED = EVAL / "recorded"
RAW = EVAL / "raw"
SUMMARY = EVAL / "summary"
PROTOCOL = json.loads((EVAL / "protocol.json").read_text())
sys.path.insert(0, str(BACKEND))

# Which pipeline stage a structured-output call belongs to, from the schema it asks for.
STAGE_OF_SCHEMA = {"IntentAnswer": "intent", "InterpretationBody": "P1", "ReadingBatch": "P2a", "ChoiceBatch": "P2b",
                   "CheckBatch": "P2_check", "RefinementProposal": "P3"}


def convention_for(case_id: str) -> dict[str, str]:
    """The frozen convention of a held-out case, from the protocol's template (no per-occurrence input)."""
    inputs = PROTOCOL["case_inputs"][case_id]
    template = PROTOCOL["convention_templates"][inputs["template"]]
    return {k: template[k].format(**inputs) for k in ("statement", "applies_when", "granularity", "authority", "exceptions")}


class Meter:
    """Tokens and wall-clock per provider call, attributed to a stage by the call's output schema."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.calls: list[dict[str, Any]] = []
        self.case: str | None = None

    def record(self, schema: str, seconds: float, usage: Any, error: str | None = None) -> None:
        u = {}
        if usage is not None:
            u = {"input_tokens": getattr(usage, "input_tokens", 0), "output_tokens": getattr(usage, "output_tokens", 0),
                 "reasoning_tokens": getattr(getattr(usage, "output_tokens_details", None), "reasoning_tokens", 0) or 0,
                 "cached_input_tokens": getattr(getattr(usage, "input_tokens_details", None), "cached_tokens", 0) or 0}
        with self.lock:
            self.calls.append({"case": self.case, "stage": STAGE_OF_SCHEMA.get(schema, schema), "seconds": round(seconds, 3), **u,
                               **({"error": error} if error else {})})

    def totals(self, case: str | None = None) -> dict[str, dict[str, float]]:
        out: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        for c in self.calls:
            if case is None or c["case"] == case:
                t = out[c["stage"]]
                t["calls"] += 1
                for k in ("seconds", "input_tokens", "output_tokens", "reasoning_tokens", "cached_input_tokens"):
                    t[k] += c.get(k, 0)
        return {s: dict(v) for s, v in out.items()}


METER = Meter()


class _Responses:
    def __init__(self, inner: Any) -> None:
        self.inner = inner

    def parse(self, **kwargs: Any) -> Any:
        schema = getattr(kwargs.get("text_format"), "__name__", "unknown")
        start = time.perf_counter()
        try:
            response = self.inner.parse(**kwargs)
        except Exception as exc:
            METER.record(schema, time.perf_counter() - start, None, f"{type(exc).__name__}: {str(exc)[:200]}")
            raise
        METER.record(schema, time.perf_counter() - start, getattr(response, "usage", None))
        return response


class MeteredClient:
    """An OpenAI client whose structured-output calls are metered; everything else passes through."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self.responses = _Responses(inner.responses)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


def install_metering() -> None:
    """Every OpenAI client the app creates from here on is metered (P3 builds its own client)."""
    import openai

    real = openai.OpenAI

    def factory(*args: Any, **kwargs: Any) -> MeteredClient:
        return MeteredClient(real(*args, **kwargs))

    openai.OpenAI = factory  # type: ignore[assignment,misc]


def dump(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=1, ensure_ascii=False, sort_keys=False, default=str) + "\n", encoding="utf-8")


def classify(a: Any) -> str:
    """One outcome class per occurrence (same order as scripts/contextual_audit.py)."""
    status, reasons = a.eligibility.status, " ".join(a.eligibility.reasons)
    if a.applicability.status == "out_of_scope":
        return "out_of_scope"
    if a.applicability.status == "indeterminate":
        return "scope_indeterminate"
    if status == "eligible":
        return "proposed_repair"
    if status == "no_change":
        return "retained_already_target"
    if status == "not_applicable":
        return "does_not_apply_in_context"
    if status == "needs_review":
        return "needs_review"
    if "human decision" in reasons or "exception to" in reasons:
        return "human_governed"
    if "uncertain in context" in reasons:
        return "abstain_context_uncertain"
    if "abstains in context" in reasons:
        return "abstain_no_candidate_selected"
    if "no target established" in reasons or "entities satisfy" in reasons:
        return "abstain_no_target_resolved"
    if "obligation" in reasons:
        return "abstain_obligation"
    return "abstain_other"


def label_key(label: Any) -> str | None:
    return label.key() if label is not None else None


def occurrence_rows(case: Any, result: Any, condition: str, kg_facts: dict[str, Any]) -> list[dict[str, Any]]:
    """Per-occurrence predictions and planner decisions (no references)."""
    by_id = {o.id: o for o in case.occurrences}
    rows = []
    for a in result.assessments:
        o = by_id[a.occurrence_id]
        cx = a.contextual
        proposal = label_key(a.proposal) if a.eligibility.status == "eligible" else None
        target_id = a.proposal.id if (a.proposal is not None and a.eligibility.status == "eligible") else None
        grounded = None
        if proposal is not None:
            kg_ok = target_id is None or bool((kg_facts.get(target_id) or {}).get("label"))
            quotes_ok = True if cx is None else (cx.status == "applies" and len(cx.evidence) > 0)
            grounded = bool(kg_ok and quotes_ok)
        rows.append({
            "case": case.id, "condition": condition, "occurrence_id": a.occurrence_id, "surface": o.surface,
            "baseline": label_key(a.current), "baseline_title": a.current.title,
            "outcome": classify(a), "eligibility": a.eligibility.status, "eligibility_reasons": a.eligibility.reasons[:3],
            "applicability": a.applicability.status, "proposal": proposal,
            "proposal_title": a.proposal.title if a.proposal is not None and a.eligibility.status == "eligible" else None,
            "obligations": a.obligations_status, "grounded": grounded,
            "contextual": None if cx is None else {
                "status": cx.status, "meaning": cx.meaning, "evidence": cx.evidence, "unverified_evidence": cx.unverified_evidence,
                "selection": cx.selection, "selected": cx.selected, "selection_reason": cx.selection_reason,
                "candidates": [c.id for c in cx.candidates], "uncertainty_reason": cx.uncertainty_reason, "key": cx.key,
                "selection_key": cx.selection_key, "retrieval": cx.retrieval[:6]},
        })
    return rows
