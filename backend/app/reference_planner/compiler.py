"""The convention compiler agent: an authorized convention -> a PROPOSED structured interpretation.

An explicit View 3 action, never part of rendering or preview. The agent sees the authorized text
and a label-free profile of the population (its medium, the context fields and their values, the
current links and a few contexts), never references, panels, plans or evaluation gold. It returns
an InterpretationBody (structured output). The draft is grounding-checked: every element must
quote the convention verbatim; if any quote is not in the text the agent gets that feedback once.
Whatever remains ungrounded is kept and shown as inference. The result is only a proposal: it is
stored as `proposed` and does nothing until the reviewer approves it.
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

from pydantic import ValidationError

from app.core.config import get_settings

from .interpretation import InterpretationBody, grounding, validate_for_case
from .schemas import Case
from .sources import condition_text

PROMPT_VERSION = "convention-compiler-v2"

SYSTEM = """You translate a human-authorized entity-annotation convention into a structured interpretation that a
deterministic planner and an independent verifier can execute and check. You do not decide links yourself.

Rules:
- Stay within what the convention says. Do not widen its scope, add targets, or drop its exceptions. If something
  must be inferred (e.g. which knowledge-graph property expresses a relation), record it under `assumptions`.
- Every predicate, constraint, the target and every assumption has a `clause`: copy, verbatim, the words of the
  convention it implements. Leave `clause` empty only for a pure inference, which must then be an assumption.
- Predicates read label-free context only. Fields: surface, document_title, feature (key = a feature name from
  the profile), context (the whole context), before / after (text before/after the mention; for a table cell, the
  cells before/after it in its row), row (tables only; key = a column header; reads that column of the cell's row).
  Ops (declarative; no regular expressions): in / not_in (the whole field is one of the values), contains /
  not_contains (a substring), starts_with / ends_with / has_word / not_has_word (word-aligned phrases), is_year (the
  whole field is a year), starts_with_date (the field begins with an ISO date, e.g. a dateline), exists / not_exists.
  Only use feature keys and column headers listed in the population profile.
- applies_when: all must hold. outside_scope: any excludes the occurrence.
- target: the intended entity, described by Wikidata constraints the verifier can check on the entity's own
  statements: instance_of (optional types) and constraints (property ids, any of which may hold) whose value comes
  from `literal` (a named entity), `current` (the current link), or `field` (read from the context: parse "year"
  for a year, or parse "entity" with a `map` from exact field values to entities).
- Name Wikidata entities and properties only when you are confident of their ids; the verifier checks every
  entity's label against Wikidata and reports mismatches.
- abstain_when: when the occurrence must be left unresolved (missing year, unknown club, no matching entity).
"""


def available() -> tuple[bool, str, str | None]:
    """Whether the compiler agent can run here, and which model it uses."""
    settings = get_settings()
    model = settings.convention_compiler_model or settings.openai_validation_model
    if not settings.openai_api_key:
        return False, "No compiler model is configured (OPENAI_API_KEY is not set). A reviewer can still write the interpretation.", model
    return True, "", model


def profile(case: Case) -> dict[str, Any]:
    """A label-free description of the population: what predicates and value sources can read."""
    features: dict[str, Counter[str]] = {}
    headers: Counter[str] = Counter()
    row_headers: Counter[str] = Counter()
    for occurrence in case.occurrences:
        for key, value in occurrence.features.items():
            features.setdefault(key, Counter())[value] += 1
        if occurrence.cell:
            headers[occurrence.cell.headers[occurrence.cell.column_index]] += 1
            row_headers.update(h for i, h in enumerate(occurrence.cell.headers) if h and i != occurrence.cell.column_index)
    current = Counter((case.current(o).id or case.current(o).kind, case.current(o).title or "") for o in case.occurrences)
    return {
        "medium": case.medium, "surface": case.occurrences[0].surface if case.occurrences else "", "occurrences": len(case.occurrences),
        "features": {key: dict(values.most_common(20)) for key, values in features.items()},
        "column_headers": dict(headers.most_common(20)), "row_headers": dict(row_headers.most_common(20)),
        "current_links": [{"id": i, "title": t, "count": n} for (i, t), n in current.most_common(10)],
        "sample_contexts": [condition_text(o)[:300] for o in case.occurrences[:: max(1, len(case.occurrences) // 6)][:6]],
    }


def _ask(client: Any, model: str, messages: list[dict[str, str]]) -> InterpretationBody:
    settings = get_settings()
    response = client.responses.parse(model=model, reasoning={"effort": settings.openai_reasoning_effort},
                                      max_output_tokens=4000, input=messages, text_format=InterpretationBody)
    if response.output_parsed is None:
        raise ValueError("The compiler returned no interpretation")
    return response.output_parsed


EXAMPLES_VERSION = "examples-v1"
EXAMPLES = """
The reviewer also marked example occurrences (`examples`): "applies" ones the convention must cover and "does not
apply" ones it must leave out. They show the intended scope; they are not convention text, so never quote them as a
clause. Prefer conditions over context fields that separate the two kinds. Leave `exceptions` empty (you cannot name
occurrences; the reviewer does); if some examples cannot be separated by a condition, say so under `assumptions`.
"""


REVISION_VERSION = "revision-v1"
REVISION = """
This is a REVISION. `revision.current_interpretation` is the approved interpretation; the reviewer challenged
its compiled outcome for the occurrences in `revision.challenge` (their context, the current link, what was
proposed) and said why (`feedback`). Return the whole interpretation, changed as little as possible to answer
the challenge: for "outside_scope", a declarative condition over context fields (outside_scope or a narrower
applies_when) that excludes such occurrences; for "wrong_target", a corrected target rule. Keep every other
element unchanged, do not widen the scope, do not name occurrences, and quote the convention as before. If the
challenge cannot be answered within the convention's text, say so under `assumptions` and change nothing else.
"""


def _attempt(client: Any, model: str, messages: list[dict[str, str]]) -> tuple[InterpretationBody | None, str]:
    """One call. The JSON schema cannot express the body's cross-field rules (e.g. a field read as an
    entity needs a map), so a structurally parsed answer can still fail validation: that is fed back."""
    try:
        return _ask(client, model, messages), ""
    except ValidationError as exc:
        errors = "; ".join(f"{'.'.join(str(part) for part in e['loc'])}: {e['msg']}" for e in exc.errors()[:8])
        return None, f"Your interpretation was rejected by the validator: {errors}. Return a corrected, complete interpretation."


def _feedback(body: InterpretationBody, text: str, case: Case) -> list[str]:
    feedback = []
    missing = [g for g in grounding(body, text) if g["clause"] and not g["grounded"]]
    invalid = validate_for_case(body, case)
    if missing:
        feedback.append("These clauses are not verbatim in the convention: " + "; ".join(f"{g['element']}: “{g['clause']}”" for g in missing)
                        + ". Quote the convention exactly, or move the element to assumptions with an empty clause.")
    if invalid:
        feedback.append("These predicates read fields this population does not have: " + "; ".join(invalid) + ".")
    return feedback


def propose(case: Case, convention: dict[str, Any], text: str, client: Any = None,
            examples: list[dict[str, Any]] | None = None,
            revision: dict[str, Any] | None = None) -> tuple[InterpretationBody, dict[str, Any]]:
    """Ask the agent for an interpretation; one retry (validator rejection, ungrounded clause or an
    unreadable field). Returns the body and its provenance.
    `examples` are the reviewer's marked occurrences (label-free: judgment, surface, features, context);
    `revision` is a View 4 challenge to answer: the current interpretation and the challenged outcomes."""
    ok, reason, model = available()
    if client is None:
        if not ok:
            raise RuntimeError(reason)
        from openai import OpenAI

        client = OpenAI(api_key=get_settings().openai_api_key, timeout=60, max_retries=1)
    convention_fields = {key: convention.get(key, "") for key in ("statement", "applies_when", "granularity", "authority", "exceptions")}
    request: dict[str, Any] = {"convention": convention_fields, "population": profile(case)}
    if examples:
        request["examples"] = examples
    if revision:
        request["revision"] = revision
    messages = [{"role": "system", "content": SYSTEM + (EXAMPLES if examples else "") + (REVISION if revision else "")},
                {"role": "user", "content": json.dumps(request, ensure_ascii=False)}]
    body, rejected = _attempt(client, model or "", messages)
    feedback = [rejected] if rejected else _feedback(body, text, case)  # type: ignore[arg-type]
    if feedback:  # ONE retry, whatever the reason; a second invalid answer is reported, never repaired
        messages.append({"role": "user", "content": " ".join(feedback)})
        body = _ask(client, model or "", messages)
    if examples:  # the agent never names occurrences; exceptions come from the reviewer only
        body = body.model_copy(update={"exceptions": []})
    version = PROMPT_VERSION + (f"+{EXAMPLES_VERSION}" if examples else "") + (f"+{REVISION_VERSION}" if revision else "")
    return body, {"kind": "agent", "model": model, "prompt_version": version}
