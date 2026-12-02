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
from .kg import KG, KGUnavailable, connecting_properties, property_info
from .schemas import Case
from .sources import condition_text

PROMPT_VERSION = "convention-compiler-v6"  # v6: unlink requirements (decision 306)

SYSTEM = """You are interpreting a human-authored semantic annotation convention: you translate it into a structured
interpretation that a deterministic planner, an independent verifier and a contextual inference stage can execute and
check. You do not decide links yourself. Return a structured interpretation, not repair decisions.

Preserve the user's intended meaning rather than maximizing annotation changes.
Distinguish explicit human requirements from assumptions requiring confirmation: what the text says goes into the
elements with a verbatim `clause`; what you had to infer goes under `assumptions`.
Do not invent semantic policies, unsupported exclusions, or Wikidata property IDs.
If a requirement cannot be expressed by the available deterministic predicates (for example "the generic plural, not a
specific people", "the person it refers to", "money as currency, not money in general"), retain it under
`semantic_requirements` as a requirement for contextual inference (kind: applicability, target, exclusion or
abstention, quoting the convention) rather than silently weakening or dropping it.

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
- target: the intended entity, in one of two forms.
  NAMED: when the convention says which single entity every covered occurrence links to (by its Wikidata id, or
  unambiguously by name), set target.entity = {id, label} with the label exactly as Wikidata has it, and leave
  instance_of and constraints empty unless the convention itself states a type or relation (they are then checked
  on that entity's own statements, so only add what Wikidata really says about it).
  DESCRIBED: when the target depends on the occurrence (its year, a context field, the current link), leave
  target.entity null and give instance_of (optional types) and constraints (property ids, any of which may hold)
  whose value comes from `literal` (a named entity), `current` (the current link), or `field` (read from the
  context: parse "year" for a year, or parse "entity" with a `map` from exact field values to entities).
  CONTEXTUAL: when the referent can only be read from each occurrence's own context (a pronoun's antecedent, "the
  team mentioned", a sense that depends on the sentence), set target.contextual = true, leave entity and constraints
  empty, give instance_of when the convention states a type (it is verified on the chosen entity), and state what the
  target is under semantic_requirements (kind: target). Contextual inference then chooses among verified
  knowledge-graph candidates per occurrence, or abstains; nothing is guessed.
- Name Wikidata entities and properties only when you are confident of their ids; the verifier checks every
  entity's label against Wikidata and reports mismatches.
- abstain_when: when the occurrence must be left unresolved (missing year, unknown club, no matching entity); also
  state abstention requirements under semantic_requirements (kind: abstention) when the convention gives them.
- When the convention says that some occurrences must carry NO link (they "stay unlinked", "are NIL", "get no link"),
  state that under semantic_requirements with kind: unlink, quoting the convention's words exactly. Keep it apart from
  abstention: unlink removes or withholds a link because the convention says so; abstention leaves the decision open
  (e.g. when the referent cannot be established).
- A DESCRIBED target must resolve to exactly ONE entity per occurrence. instance_of names its type; constraints single it out.
  A constraint "P31 = some class" matches every member of that class, so it never singles an entity out.
- "Except in X, where it means something else" excludes those occurrences: express it under outside_scope (another
  convention can govern them), not as a second target inside this one.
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


def ask_structured(client: Any, model: str, messages: list[dict[str, str]], schema: type[Any], max_output_tokens: int = 4000) -> Any:
    """One structured-output call of the repository's provider (the compiler, and the refinement stage)."""
    settings = get_settings()
    response = client.responses.parse(model=model, reasoning={"effort": settings.openai_reasoning_effort},
                                      max_output_tokens=max_output_tokens, input=messages, text_format=schema)
    if response.output_parsed is None:
        raise ValueError("The provider returned no structured answer")
    return response.output_parsed


def schema_profile(case: Case) -> dict[str, Any]:
    """What a restricted dataset may tell the provider: its medium, size and field names, never a value read
    from its source (no surface, contexts, feature values, current links or row values)."""
    return {"medium": case.medium, "occurrences": len(case.occurrences),
            "feature_keys": sorted({key for o in case.occurrences for key in o.features}),
            "column_headers": sorted({h for o in case.occurrences if o.cell for h in o.cell.headers if h})[:40],
            "note": "This dataset's source text may not be sent to an external provider: only the reviewer's convention and the field names are given."}


def _ask(client: Any, model: str, messages: list[dict[str, str]]) -> InterpretationBody:
    return ask_structured(client, model, messages, InterpretationBody)


def provider_client() -> tuple[Any, str]:
    """The provider client and model an explicit agent action uses, or RuntimeError with the reason."""
    ok, reason, model = available()
    if not ok:
        raise RuntimeError(reason)
    from openai import OpenAI

    return OpenAI(api_key=get_settings().openai_api_key, timeout=60, max_retries=1), model or ""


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


INTENT_VERSION = "intent-v2"
INTENT = """
`reviewer_intent` is the reviewer's intent recovered from their words and this population: the principle behind the
convention and how it applies to each usage found (its treatment, and whether the words state it or it was inferred).
Read the convention through it. The scope (applies_when / outside_scope) must cover every usage listed: they are all
occurrences the reviewer means to govern, including the inferred ones. When the usages need different targets (for
example the general concept for one usage, the entity the context identifies for another), the target is CONTEXTUAL.
Do not restate the usages under semantic_requirements: they are added from the intent automatically. Clauses still
quote the convention verbatim; what the intent adds beyond the words is an inference, never a clause.
reviewer_intent is an AI's reading of the words, not the reviewer's own requirement: it may tell you which usages exist,
but it never changes WHICH entity counts as the target. The target description and every requirement follow the
convention's words; where reviewer_intent describes a different target (the object, possessor or topic of the mention
instead of what the mention itself refers to), follow the words and say so under assumptions.
"""


def _intent_feedback(body: InterpretationBody, intent: Any, case: Case) -> list[str]:
    """Where the reading falls short of the recovered intent: occurrences it leaves out of scope, or a single named
    target when the usages need different ones."""
    from .intent import distinct_treatments
    from .interpretation import scope_of

    of = {o.id: o for o in case.occurrences}
    covered = [oid for kind in intent.kinds for oid in kind.occurrence_ids]
    left_out = [oid for oid in covered if oid in of and scope_of(body, of[oid])[0] == "out"]
    feedback = []
    if left_out:
        examples = "; ".join(f"“{condition_text(of[oid])[:120]}”" for oid in left_out[:3])
        feedback.append(f"Your conditions leave out {len(left_out)} of the {len(covered)} occurrences the reviewer's intent covers (e.g. {examples}). "
                        "Widen applies_when / outside_scope so every usage in reviewer_intent is in scope.")
    if distinct_treatments(intent) > 1 and not body.target.contextual:
        feedback.append("The usages in reviewer_intent need different targets, so the target must be CONTEXTUAL (target.contextual = true, "
                        "no named entity or constraints; state what the target is under semantic_requirements only if the intent does not).")
    return feedback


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


# ---- relation check: does the proposed Wikidata relation exist for the target type? -----------------

DATATYPES = {"entity": {"wikibase-item"}, "year": {"time"}, "text": {"string", "external-id", "monolingualtext"}}
MAP_CHECKS = 6  # mapped values checked per constraint (bounded)


def relation_issues(body: InterpretationBody, kg: KG | None) -> tuple[list[dict[str, Any]], bool]:
    """Each target constraint whose Wikidata relation does not hold: a property of the wrong datatype, or
    no entity of the target type that has the property with the named value. For such a relation, the
    properties that DO link entities of that type to the value are retrieved from Wikidata as grounded
    alternatives. Returns (issues, checked); checked is False when the KG could not answer (nothing is
    claimed either way). Explicit agent actions only; never while rendering."""
    if kg is None or not hasattr(kg, "client"):
        return [], False
    types = [t.id for t in body.target.instance_of]
    type_text = " or ".join(t.label for t in body.target.instance_of) or "entity"
    issues: list[dict[str, Any]] = []
    try:
        if body.target.entity is not None:
            return _named_issues(body, kg), True
        info = property_info(kg, [p for c in body.target.constraints for p in c.properties])  # type: ignore[arg-type]
        for index, c in enumerate(body.target.constraints):
            where = f"target.constraints[{index}]"
            names = " or ".join(f"“{info.get(p, {}).get('label') or p}”" for p in c.properties)
            datatype = [p for p in c.properties if info.get(p, {}).get("datatype") and info[p]["datatype"] not in DATATYPES[c.compare]]
            missing = [p for p in c.properties if info.get(p, {}).get("missing")]
            if missing or len(datatype) == len(c.properties):
                issues.append({"element": where, "properties": c.properties, "message": f"{names} is not a Wikidata relation that can say this.",
                               "detail": f"{', '.join(c.properties)}: " + (f"no such property ({', '.join(missing)})" if missing else f"datatype {info[c.properties[0]]['datatype']}, expected {'/'.join(sorted(DATATYPES[c.compare]))}"),
                               "alternatives": []})
                continue
            if c.compare != "entity":
                continue
            refs = [c.value.entity] if c.value.source == "literal" and c.value.entity else [e.entity for e in c.value.map[:MAP_CHECKS]] if c.value.source == "field" else []
            if not refs or any(kg.select(types, [(c.properties, "entity", ref.id)]) for ref in refs):
                continue
            alternatives = connecting_properties(kg, types, refs[0].id)  # type: ignore[arg-type]
            allowed = sorted({q for p in c.properties for q in info.get(p, {}).get("subject_types", [])})
            issues.append({"element": where, "properties": c.properties, "value": refs[0].id,
                           "message": f"No {type_text} in Wikidata is linked to {refs[0].label} by {names}.",
                           "detail": f"no {type_text} ({', '.join(types) or 'any type'}) has {', '.join(c.properties)} = {refs[0].label} ({refs[0].id})"
                                     + (f"; {', '.join(c.properties)} applies to {', '.join(allowed)}" if allowed else "")
                                     + (f"; in Wikidata, {type_text} items are linked to {refs[0].label} by "
                                        + ", ".join(f"{a['id']} ({a['label']})" for a in alternatives) if alternatives else "; no Wikidata property links them"),
                           "alternatives": alternatives})
        # A target resolves from its constraint values. When those come from literals or a field map, every
        # occurrence resolves through one of a few value combinations: if no combination singles out exactly
        # one entity, every occurrence abstains. Report the matches and their types (grounded) so the target
        # can be narrowed. Values read from the occurrence itself (years, names, the current link) are not
        # simulated here.
        fields = [c for c in body.target.constraints if c.value.source == "field"]
        static = body.target.constraints and all(c.compare == "entity" and c.value.source in ("literal", "field") for c in body.target.constraints) and len(fields) <= 1
        if not issues and static and fields and all(c.value.map for c in fields):
            branches = []
            for entry in fields[0].value.map[:MAP_CHECKS]:
                resolved = [(c.properties, "entity", (c.value.entity.id if c.value.source == "literal" else entry.entity.id)) for c in body.target.constraints]  # type: ignore[union-attr]
                branches.append((entry, kg.select(types, resolved)))
            if branches and all(len(hits) != 1 for _, hits in branches):
                where = fields[0].value.key or fields[0].value.field
                shown = "; ".join(f"{where} “{entry.when}” → {len(hits) if len(hits) < 5 else '5 or more'} entities" for entry, hits in branches[:4])
                issues.append({"element": "target", "properties": [], "alternatives": [],
                               "message": f"For no value of {where} does it single out one Wikidata entity, so none is chosen.",
                               "detail": f"the target{' (' + type_text + ')' if types else ' (no type)'} resolves per {where}: {shown}; a constraint like P31 = a class matches every member;"
                                         " single out the intended entity (a literal or a property it alone has), and express exclusions under outside_scope"})
        literal = body.target.constraints and all(c.compare == "entity" and c.value.source == "literal" and c.value.entity for c in body.target.constraints)
        if not issues and literal:
            resolved = [(c.properties, "entity", c.value.entity.id) for c in body.target.constraints]  # type: ignore[union-attr]
            hits = kg.select(types, resolved)
            if len(hits) > 1:
                facts = kg.facts(hits, ["P31"])
                kinds = sorted({t for h in hits for t in (facts.get(h, {}).get("claims") or {}).get("P31", [])})
                kind_labels = {k: v.get("label", k) for k, v in kg.facts(kinds[:12], []).items()}
                listed = ", ".join(f"{facts.get(h, {}).get('label') or h} ({h}; a {' / '.join(kind_labels.get(t, t) for t in (facts.get(h, {}).get('claims') or {}).get('P31', [])[:2]) or 'thing'})" for h in hits)
                issues.append({"element": "target", "properties": [], "alternatives": [],
                               "message": f"It matches {len(hits)} Wikidata entities ({', '.join(facts.get(h, {}).get('label') or h for h in hits)}), so none is chosen.",
                               "detail": f"the target{' (' + type_text + ')' if types else ' (no type)'} with these constraints matches {listed}; add the type (instance_of) or a constraint that singles out the intended entity"})
    except KGUnavailable:
        return [], False
    return issues, True


def _named_issues(body: InterpretationBody, kg: KG) -> list[dict[str, Any]]:
    """A NAMED target is not searched for, so check it directly on its own Wikidata statements: the entity
    exists with the label it is named by, has a stated type, and has each stated literal relation."""
    ref = body.target.entity
    assert ref is not None
    props = sorted({"P31", *(p for c in body.target.constraints for p in c.properties)})
    own = kg.facts([ref.id], props).get(ref.id) or {}
    actual, claims = own.get("label"), own.get("claims") or {}
    issue = lambda message, detail: {"element": "target.entity", "properties": [], "alternatives": [], "message": message, "detail": detail}  # noqa: E731
    if not actual:
        return [issue(f"There is no Wikidata entity {ref.id}.", f"{ref.id} has no label in Wikidata; name an entity that exists")]
    if actual.casefold() != ref.label.casefold():
        return [issue(f"{ref.id} is “{actual}” in Wikidata, not “{ref.label}”.",
                      f"{ref.id} is “{actual}” ({own.get('description') or 'no description'}); name the intended entity's own id, with its Wikidata label")]
    issues = []
    has = set(claims.get("P31", []))
    if body.target.instance_of and not has & {t.id for t in body.target.instance_of}:
        names = {k: v.get("label", k) for k, v in kg.facts(sorted(has)[:8], []).items()}
        kinds = ", ".join(f"{names.get(t, t)} ({t})" for t in sorted(has)[:8]) or "nothing"
        issues.append(issue(f"{actual} ({ref.id}) is not a {' or '.join(t.label for t in body.target.instance_of)} in Wikidata.",
                            f"{actual} ({ref.id}) is instance of {kinds}; drop instance_of (the entity is named) or use one of its own types"))
    for index, c in enumerate(body.target.constraints):
        if c.compare == "entity" and c.value.source == "literal" and c.value.entity and not any(c.value.entity.id in claims.get(p, []) for p in c.properties):
            issues.append({**issue(f"{actual} ({ref.id}) has no {'/'.join(c.properties)} = {c.value.entity.label} in Wikidata.",
                                   f"{actual} ({ref.id}) has no {'/'.join(c.properties)} = {c.value.entity.label} ({c.value.entity.id}); drop this constraint (the entity is named) or use a relation it has"),
                           "element": f"target.constraints[{index}]"})
    return issues


def _relation_feedback(issues: list[dict[str, Any]]) -> str:
    return ("These target relations do not hold, or do not single out one entity, in Wikidata: " + "; ".join(f"{i['element']}: {i['detail']}" for i in issues)
            + ". Use a property that actually links entities of the target type to the value (the alternatives listed come from"
              " Wikidata itself). If none of them expresses the convention, keep your constraint and add an assumption that says"
              " the relation is unsupported; never invent a property.")


def propose(case: Case, convention: dict[str, Any], text: str, client: Any = None,
            examples: list[dict[str, Any]] | None = None,
            revision: dict[str, Any] | None = None, kg: KG | None = None, intent: Any = None) -> tuple[InterpretationBody, dict[str, Any]]:
    """Ask the agent for an interpretation; one retry (validator rejection, ungrounded clause or an
    unreadable field), then, with a KG, one more if a target relation does not hold in Wikidata (with the
    properties that do link the target type to the value). A relation still unsupported is reported in
    the provenance (`unsupported`), never silently accepted. Returns the body and its provenance.
    `examples` are the reviewer's marked occurrences (label-free: judgment, surface, features, context);
    `revision` is a View 4 challenge to answer: the current interpretation and the challenged outcomes.
    `intent` is the recovered intent map (intent.py): the reading must cover its usages; its requirements are
    added by the caller (intent.apply), not by the agent."""
    ok, reason, model = available()
    if client is None:
        if not ok:
            raise RuntimeError(reason)
        from openai import OpenAI

        client = OpenAI(api_key=get_settings().openai_api_key, timeout=60, max_retries=1)
    from .cases import provider_policy

    # A dataset whose licensing keeps its text local (Reuters via AIDA, MSNBC) sends only the reviewer's own
    # convention text and the field names: no sample context, surface, feature value, current link, example
    # or challenged occurrence. The reviewer can always write the reading by hand instead.
    allowed, policy = provider_policy(case.id)
    convention_fields = {key: convention.get(key, "") for key in ("statement", "applies_when", "granularity", "authority", "exceptions")}
    request: dict[str, Any] = {"convention": convention_fields, "population": profile(case) if allowed else schema_profile(case)}
    if not allowed:
        examples, revision, intent = None, None, None
    if intent is not None:
        from .intent import for_compiler

        request["reviewer_intent"] = for_compiler(intent)
    if examples:
        request["examples"] = examples
    if revision:
        request["revision"] = revision
    messages = [{"role": "system", "content": SYSTEM + (EXAMPLES if examples else "") + (REVISION if revision else "") + (INTENT if intent is not None else "")},
                {"role": "user", "content": json.dumps(request, ensure_ascii=False)}]
    body, rejected = _attempt(client, model or "", messages)
    feedback = [rejected] if rejected else _feedback(body, text, case) + (_intent_feedback(body, intent, case) if intent is not None else [])  # type: ignore[arg-type]
    if feedback:  # ONE retry, whatever the reason; a second invalid answer is reported, never repaired
        messages.append({"role": "user", "content": " ".join(feedback)})
        body = _ask(client, model or "", messages)
    issues, checked = relation_issues(body, kg)
    corrected = [i["element"] for i in issues]  # relations the first answer got wrong (provenance)
    if issues:  # ONE retry with Wikidata's own evidence; what remains unsupported is reported
        messages.append({"role": "user", "content": _relation_feedback(issues)})
        retried, rejected = _attempt(client, model or "", messages)
        if retried is not None:
            body = retried
            issues, checked = relation_issues(body, kg)
    if examples:  # the agent never names occurrences; exceptions come from the reviewer only
        body = body.model_copy(update={"exceptions": []})
    version = PROMPT_VERSION + (f"+{EXAMPLES_VERSION}" if examples else "") + (f"+{REVISION_VERSION}" if revision else "") + (f"+{INTENT_VERSION}" if intent is not None else "")
    out: dict[str, Any] = {"kind": "agent", "model": model, "prompt_version": version, "relations_checked": checked,
                           "unsupported": [{"element": i["element"], "message": i["message"], "detail": i["detail"]} for i in issues]}
    if not allowed:
        out["context_withheld"] = policy
    if corrected:
        out["relations_retried"] = corrected
    return body, out
