"""A convention's structured interpretation: the checkable form of what the human's text means.

An interpretation is proposed by an agent (compiler.py) or written by a reviewer, and needs its
own approval (interpretations.py): it must not silently widen what the convention authorized. It
says, for one planner case:

- applies_when: label-free predicates that must all hold for the convention to apply;
- outside_scope: predicates any of which excludes an occurrence;
- target: the intended entity, either named (one fixed Wikidata entity, checked against its own
  statements) or resolved from knowledge-graph relations (instance_of and property constraints whose
  values come from the occurrence's own context, a literal entity or the current link), so that a
  target can be retrieved even when no linker offered it;
- abstain_when and assumptions, in words.

Every element quotes the convention clause it implements (`clause`); grounding() checks that the
quote is really in the authorized text, so an element the agent inferred is visible as such.

Predicates and value sources read the occurrence the same way for text and tables (sources.py):
text has before/after (the passage), a table cell has its row (by column header) and the cells
before/after it in that row. Nothing here reads a label, a reference, a plan or evaluation gold.

Predicates are DECLARATIVE: a closed set of operators (membership, substring, word-aligned prefix /
suffix / phrase, a year, an ISO-date prefix, presence) over a closed set of fields. No operand is
ever executed or compiled as a pattern: an agent or reviewer cannot supply a regular expression.
Matching is linear in a field that is truncated to FIELD_LIMIT characters, and the number and size of
predicates and operands are bounded, so evaluation cost is bounded per occurrence.
validate_for_case() rejects a predicate whose field cannot exist in the case (a row predicate on
text, an unknown feature key or column header) before the interpretation is stored.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import Field, field_validator, model_validator

from .schemas import NAME, TEXT, Case, Occurrence, Strict
from .sources import condition_text

QID = re.compile(r"^Q[1-9]\d*$")
PID = re.compile(r"^P[1-9]\d*$")
# Fixed internal patterns only (linear); never built from an operand.
YEAR = re.compile(r"(?<!\d)(1[5-9]\d{2}|20\d{2})(?!\d)")
WHOLE_YEAR = re.compile(r"^(1[5-9]\d{2}|20\d{2})$")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}(?!\d)")
WORD = re.compile(r"\w+")
OPERAND = 120  # characters per operand
FIELD_LIMIT = 4000  # characters of a field a predicate reads
CONTROL = re.compile(r"[\x00-\x1f\x7f]")


class EntityRef(Strict):
    """A KG entity the interpretation names, with the label it believes the entity has (checked)."""

    id: str = Field(max_length=NAME)
    label: str = Field(min_length=1, max_length=NAME)

    @field_validator("id")
    @classmethod
    def _qid(cls, value: str) -> str:
        if not QID.match(value):
            raise ValueError(f"{value!r} is not a Wikidata item id")
        return value


Field_ = Literal["surface", "document_title", "feature", "context", "before", "after", "row"]


# Operators taking operands (any operand may hold), and those that take none.
VALUE_OPS = ("in", "not_in", "contains", "not_contains", "starts_with", "ends_with", "has_word", "not_has_word")
UNARY_OPS = ("is_year", "starts_with_date", "exists", "not_exists")
Op = Literal["in", "not_in", "contains", "not_contains", "starts_with", "ends_with", "has_word", "not_has_word",
             "is_year", "starts_with_date", "exists", "not_exists"]


class Predicate(Strict):
    """One declarative test of an occurrence's context. `row` reads the cell's row under column
    header `key` (tables only); `feature` reads Occurrence.features[key].

    in / not_in: the whole field equals an operand (case-insensitive). contains / not_contains: a
    substring. starts_with / ends_with / has_word / not_has_word: WORD-ALIGNED (the operand's words
    begin / end the field, or occur in it as a phrase). is_year: the whole field is a year.
    starts_with_date: the field begins with an ISO date (a dateline). exists / not_exists: present
    and not empty. Positive operators hold when any operand does; negated ones when none does."""

    field: Field_
    key: str | None = Field(default=None, max_length=NAME)
    op: Op
    values: list[str] = Field(default_factory=list, max_length=40)
    clause: str = Field(default="", max_length=TEXT)
    # Where the element came from when not from the convention text, e.g. "challenge chl_…" (a
    # reviewer's challenge in View 4). Provenance only; shown beside the element.
    origin: str = Field(default="", max_length=NAME)

    @model_validator(mode="after")
    def _shape(self) -> Predicate:
        if (self.field in ("feature", "row")) != bool(self.key):
            raise ValueError("feature and row predicates need a key, and only they take one")
        if self.op in VALUE_OPS and not self.values:
            raise ValueError(f"a {self.op} predicate needs at least one operand")
        if self.op in UNARY_OPS and self.values:
            raise ValueError(f"a {self.op} predicate takes no operands")
        for value in self.values:
            if not value.strip() or len(value) > OPERAND or CONTROL.search(value):
                raise ValueError(f"operands are 1-{OPERAND} printable characters")
            if self.op in ("starts_with", "ends_with", "has_word", "not_has_word") and not WORD.search(value):
                raise ValueError(f"a {self.op} operand needs at least one word")
        return self


class MapEntry(Strict):
    when: str = Field(min_length=1, max_length=NAME)
    entity: EntityRef


class ValueSource(Strict):
    """Where a constraint's value comes from, per occurrence: a literal entity, the current link, or
    a field of the context, parsed as a year or mapped (by exact, case-insensitive value) to an entity."""

    source: Literal["literal", "current", "field"]
    entity: EntityRef | None = None
    field: Field_ | None = None
    key: str | None = Field(default=None, max_length=NAME)
    parse: Literal["entity", "year", "text"] = "entity"
    map: list[MapEntry] = Field(default_factory=list, max_length=60)

    @model_validator(mode="after")
    def _shape(self) -> ValueSource:
        if self.source == "literal" and self.entity is None:
            raise ValueError("a literal value names its entity")
        if self.source == "field":
            if self.field is None:
                raise ValueError("a field value names the field it reads")
            if (self.field in ("feature", "row")) != bool(self.key):
                raise ValueError("feature and row fields need a key")
            if self.parse == "entity" and not self.map:
                raise ValueError("a field read as an entity maps its values to entities")
        return self


class TargetConstraint(Strict):
    """The target's `property` (any of `properties`) must have the value: an entity, or a time in the year."""

    properties: list[str] = Field(min_length=1, max_length=4)
    value: ValueSource
    compare: Literal["entity", "year", "text"]
    clause: str = Field(default="", max_length=TEXT)

    @field_validator("properties")
    @classmethod
    def _pids(cls, values: list[str]) -> list[str]:
        for value in values:
            if not PID.match(value):
                raise ValueError(f"{value!r} is not a Wikidata property id")
        return values

    @model_validator(mode="after")
    def _shape(self) -> TargetConstraint:
        if (self.compare == "year") != (self.value.parse == "year" and self.value.source == "field"):
            raise ValueError("a year constraint reads its year from a field (parse: year)")
        if (self.compare == "text") != (self.value.parse == "text" and self.value.source == "field"):
            raise ValueError("a text constraint reads its text from a field (parse: text), e.g. a taxon name from the cell")
        return self


class TargetRule(Strict):
    """The intended entity. Either NAMED (`entity`: the convention says which entity it is, e.g. “people
    (Q2472587)”), DESCRIBED by constraints that single it out per occurrence (a year, a field, the
    current link), or CONTEXTUAL (`contextual`: the referent depends on the occurrence's own context, e.g.
    the person a pronoun refers to; no predicate can state it). A named entity is not searched for: it is
    proposed as named, and its own Wikidata statements must still carry the label it is named by, and any
    instance_of / constraints given. A contextual target is chosen by contextual inference (contextual.py)
    among verified knowledge-graph candidates only, and verified on its own statements like any proposal;
    with no contextual inference it abstains, never guesses."""

    description: str = Field(min_length=1, max_length=TEXT)
    entity: EntityRef | None = None
    instance_of: list[EntityRef] = Field(default_factory=list, max_length=12)
    constraints: list[TargetConstraint] = Field(default_factory=list, max_length=8)
    # Left out of serialisation when false, so earlier stored readings and their digests are unchanged.
    contextual: bool = Field(default=False, exclude_if=lambda value: not value)
    clause: str = Field(default="", max_length=TEXT)

    @model_validator(mode="after")
    def _identified(self) -> TargetRule:
        if self.entity is None and not self.constraints and not self.contextual:
            raise ValueError("the target names its entity (entity), gives at least one constraint that singles it out, or is contextual")
        return self


class Assumption(Strict):
    text: str = Field(min_length=1, max_length=TEXT)
    clause: str = Field(default="", max_length=TEXT)


Authority = Literal["human", "agent", "approved", "refinement"]


class SemanticRequirement(Strict):
    """A requirement of the convention that no deterministic predicate can express (e.g. "the generic
    plural, not a specific people"): kept as stated, for contextual inference to check per occurrence,
    rather than silently weakened or dropped. `kind` says what it governs: `unlink` is the convention's own
    rule that an occurrence must carry no link (NIL), distinct from `abstention` (leave it undecided).

    `authority` says whose requirement it is (decision 305): `human` (it implements a clause of the reviewer's
    convention), `agent` (an interpretation the agent inferred: a usage, a principle, a paraphrase), `approved`
    (an agent interpretation the reviewer explicitly approved) or `refinement` (an authorized challenge
    revision). Only human, approved and refinement requirements bind contextual inference; an agent
    interpretation is guidance that may never redefine which entity counts as the target. Empty on readings
    stored before this distinction (resolved by `authority_of`)."""

    text: str = Field(min_length=1, max_length=TEXT)
    kind: Literal["applicability", "target", "exclusion", "abstention", "unlink"] = "applicability"
    clause: str = Field(default="", max_length=TEXT)
    origin: str = Field(default="", max_length=NAME)
    # Left out of serialisation when empty, so earlier stored readings and their digests are unchanged.
    authority: Authority | Literal[""] = Field(default="", exclude_if=lambda value: not value)


class OccurrenceException(Strict):
    """One occurrence the convention must not govern, named by its stable occurrence id (never a
    position or a group label), with the reviewer's reason and where it came from."""

    occurrence_id: str = Field(min_length=1, max_length=NAME)
    reason: str = Field(min_length=1, max_length=TEXT)
    origin: str = Field(default="", max_length=NAME)


class InterpretationBody(Strict):
    """The structured interpretation itself (what an agent proposes or a reviewer writes)."""

    summary: str = Field(min_length=1, max_length=TEXT)
    applies_when: list[Predicate] = Field(min_length=1, max_length=12)
    outside_scope: list[Predicate] = Field(default_factory=list, max_length=12)
    exceptions: list[OccurrenceException] = Field(default_factory=list, max_length=200)
    target: TargetRule
    abstain_when: str = Field(default="", max_length=TEXT)
    assumptions: list[Assumption] = Field(default_factory=list, max_length=12)
    # Requirements the predicates cannot express, kept for contextual inference (left out when empty).
    semantic_requirements: list[SemanticRequirement] = Field(default_factory=list, max_length=12, exclude_if=lambda value: not value)


# ---- reading an occurrence ---------------------------------------------------------------------

def read_field(occurrence: Occurrence, field: str, key: str | None = None) -> str | None:
    """A field of the occurrence's context, or None when its medium has no such field."""
    cell = occurrence.cell
    if field == "surface":
        return occurrence.surface
    if field == "document_title":
        return occurrence.document_title
    if field == "feature":
        return occurrence.features.get(key or "")
    if field == "context":
        return condition_text(occurrence)
    if field == "row":
        if cell is None:
            return None
        row = cell.rows[cell.target_row_offset]
        wanted = (key or "").strip().casefold()
        return next((row[i] for i, header in enumerate(cell.headers) if header.strip().casefold() == wanted and i != cell.column_index), None)
    if field in ("before", "after"):
        if cell is None:
            return occurrence.context.get("left" if field == "before" else "right", "")
        row = cell.rows[cell.target_row_offset]
        part = row[:cell.column_index] if field == "before" else row[cell.column_index + 1:]
        return " · ".join(part)
    return None


def _words(text: str) -> list[str]:
    return WORD.findall(text.casefold())


def _phrase(words: list[str], phrase: list[str]) -> bool:
    n = len(phrase)
    return any(words[i:i + n] == phrase for i in range(len(words) - n + 1))


def holds(predicate: Predicate, occurrence: Occurrence) -> bool | None:
    """True / False, or None when the occurrence's medium lacks the field (undecidable here)."""
    value = read_field(occurrence, predicate.field, predicate.key)
    if value is None:
        return None
    text = value[:FIELD_LIMIT].strip().casefold()
    op = predicate.op
    if op in ("exists", "not_exists"):
        return bool(text) == (op == "exists")
    if op == "is_year":
        return bool(WHOLE_YEAR.match(text))
    if op == "starts_with_date":
        return bool(ISO_DATE.match(text))
    operands = [item.strip().casefold() for item in predicate.values]
    if op in ("in", "not_in"):
        return (text in operands) == (op == "in")
    if op in ("contains", "not_contains"):
        return any(item in text for item in operands) == (op == "contains")
    words = _words(text)
    phrases = [_words(item) for item in operands]
    if op == "starts_with":
        return any(words[:len(p)] == p for p in phrases)
    if op == "ends_with":
        return any(words[-len(p):] == p for p in phrases)
    return any(_phrase(words, p) for p in phrases) == (op == "has_word")


def describe(predicate: Predicate) -> str:
    where = {"feature": f"{predicate.key}", "row": f"the row's {predicate.key}"}.get(predicate.field, predicate.field.replace("_", " "))
    ops = {"in": "is one of", "not_in": "is none of", "contains": "contains", "not_contains": "does not contain",
           "starts_with": "starts with the words", "ends_with": "ends with the words", "has_word": "has the words",
           "not_has_word": "does not have the words", "is_year": "is a year", "starts_with_date": "starts with a date",
           "exists": "is present", "not_exists": "is absent"}
    values = "" if predicate.op in UNARY_OPS else " " + ", ".join(f"“{value}”" for value in predicate.values)
    return f"{where} {ops[predicate.op]}{values}"


def scope_of(body: InterpretationBody, occurrence: Occurrence) -> tuple[Literal["in", "out", "unknown"], list[str]]:
    """Whether the interpretation applies to an occurrence, with the reasons."""
    for exception in body.exceptions:
        if exception.occurrence_id == occurrence.id:
            return "out", [f"exception: {exception.reason}" + (f" ({exception.origin})" if exception.origin else "")]
    reasons: list[str] = []
    unknown = False
    for predicate in body.applies_when:
        result = holds(predicate, occurrence)
        if result is False:
            return "out", [f"not: {describe(predicate)}"]
        if result is None:
            unknown = True
            reasons.append(f"cannot read: {describe(predicate)}")
        else:
            reasons.append(describe(predicate))
    for predicate in body.outside_scope:
        if holds(predicate, occurrence):
            return "out", [f"outside scope: {describe(predicate)}"]
    return ("unknown" if unknown else "in"), reasons


Resolved = str | int  # an entity id or a year


def resolve(value: ValueSource, occurrence: Occurrence, current: str | None) -> tuple[Resolved | None, str]:
    """A constraint's value for one occurrence, with where it came from (or why it is missing)."""
    if value.source == "literal":
        return value.entity.id, f"{value.entity.label} ({value.entity.id}), stated"  # type: ignore[union-attr]
    if value.source == "current":
        return (current, f"the current link ({current})") if current else (None, "the occurrence has no current link")
    text = read_field(occurrence, value.field or "", value.key)
    where = value.key or value.field
    if text is None or not text.strip():
        return None, f"no {where} in this {('table row' if occurrence.cell else 'context')}"
    if value.parse == "text":
        # A name compared with a string statement (e.g. P225 taxon name); bounded and stripped.
        name = " ".join(text.split())[:OPERAND]
        return name, f"{where} “{name}”"
    if value.parse == "year":
        years = {int(found) for found in YEAR.findall(text)}
        if len(years) != 1:
            return None, f"{where} “{text[:40]}” does not give one year"
        year = years.pop()
        return year, f"{where} = {year}"
    wanted = text.strip().casefold()
    entry = next((item for item in value.map if item.when.strip().casefold() == wanted), None)
    if entry is None:
        return None, f"{where} “{text[:40]}” has no mapped entity"
    return entry.entity.id, f"{where} “{text.strip()}” → {entry.entity.label} ({entry.entity.id})"


# ---- grounding in the authorized text ----------------------------------------------------------

def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("“", '"').replace("”", '"').replace("’", "'")).strip().casefold()


def elements(body: InterpretationBody) -> list[tuple[str, str, str]]:
    """(element path, quoted clause, origin) for every element that should quote the convention."""
    out = [(f"applies_when[{i}]", p.clause, p.origin) for i, p in enumerate(body.applies_when)]
    out += [(f"outside_scope[{i}]", p.clause, p.origin) for i, p in enumerate(body.outside_scope)]
    out += [(f"exceptions[{i}]", "", e.origin) for i, e in enumerate(body.exceptions)]
    out.append(("target", body.target.clause, ""))
    out += [(f"target.constraints[{i}]", c.clause, "") for i, c in enumerate(body.target.constraints)]
    out += [(f"assumptions[{i}]", a.clause, "") for i, a in enumerate(body.assumptions)]
    out += [(f"semantic_requirements[{i}]", r.clause, r.origin) for i, r in enumerate(body.semantic_requirements)]
    return out


def semantic_key(body: InterpretationBody) -> dict[str, object]:
    """The parts of a reading that contextual inference depends on: what the target means and the
    requirements it must check, never the scope predicates (they choose WHICH occurrences are assessed,
    not how). Two readings with the same key ask the same contextual questions."""
    target = body.target
    return {"summary": body.summary, "target": {"description": target.description, "entity": target.entity.model_dump() if target.entity else None,
                                                "instance_of": [t.model_dump() for t in target.instance_of], "contextual": target.contextual,
                                                "constraints": [c.model_dump(mode="json") for c in target.constraints]},
            "abstain_when": body.abstain_when, "assumptions": [a.text for a in body.assumptions],
            # (kind, text), plus the authority when one is recorded: approving an agent interpretation changes what
            # binds contextual inference, so it re-asks; readings stored before decision 305 keep their keys.
            "semantic_requirements": [(r.kind, r.text, r.authority) if r.authority else (r.kind, r.text) for r in body.semantic_requirements]}


def authority_of(requirement: SemanticRequirement, convention_text: str) -> str:
    """Whose requirement this is. An explicit authority stands; otherwise (readings stored before decision 305)
    an intent requirement is the agent's, a challenge's is a refinement, and a requirement is the human's only
    when it quotes the convention verbatim."""
    grounded = bool(requirement.clause.strip()) and _norm(requirement.clause) in _norm(convention_text)
    if requirement.authority:
        # "human" is a claim about the words: it holds only for a clause quoted verbatim from the convention.
        return requirement.authority if requirement.authority != "human" or grounded else "agent"
    if requirement.origin.startswith("intent:"):
        return "agent"
    if requirement.origin.startswith("challenge"):
        return "refinement"
    return "human" if grounded else "agent"


BINDING = ("human", "approved", "refinement")


def binding(requirement: SemanticRequirement, convention_text: str) -> bool:
    return authority_of(requirement, convention_text) in BINDING


def unlink_rule(body: InterpretationBody, convention_text: str) -> SemanticRequirement | None:
    """The convention's own rule that an occurrence must carry no link, when the reading holds one with human
    authority (or the reviewer's approval) and a clause quoted verbatim from the convention: the only basis on
    which a NIL proposal may be made (decision 306). An agent-inferred unlink rule never removes a link."""
    source = _norm(convention_text)
    for requirement in body.semantic_requirements:
        if requirement.kind != "unlink":
            continue
        authority = authority_of(requirement, convention_text)
        if authority in ("approved", "refinement") or (authority == "human" and requirement.clause.strip() and _norm(requirement.clause) in source):
            return requirement
    return None


def grounding(body: InterpretationBody, convention_text: str) -> list[dict[str, object]]:
    """Each element's clause, whether it is verbatim in the authorized convention, and its origin.
    An element with no quote (or a quote not in the text) is an inference, or a reviewer's
    challenge when it has an origin: shown, never hidden."""
    source = _norm(convention_text)
    return [{"element": path, "clause": clause, "grounded": bool(clause.strip()) and _norm(clause) in source, "origin": origin}
            for path, clause, origin in elements(body)]


def entity_refs(body: InterpretationBody) -> list[EntityRef]:
    """Every entity the interpretation names, once (their labels are checked against the KG)."""
    refs: list[EntityRef] = ([body.target.entity] if body.target.entity else []) + list(body.target.instance_of)
    for constraint in body.target.constraints:
        if constraint.value.entity:
            refs.append(constraint.value.entity)
        refs += [entry.entity for entry in constraint.value.map]
    seen: dict[str, EntityRef] = {}
    for ref in refs:
        seen.setdefault(ref.id, ref)
    return list(seen.values())


def _predicates(body: InterpretationBody) -> list[tuple[str, str, str | None]]:
    """(element, field, key) for every field the interpretation reads."""
    out = [(f"applies_when[{i}]", p.field, p.key) for i, p in enumerate(body.applies_when)]
    out += [(f"outside_scope[{i}]", p.field, p.key) for i, p in enumerate(body.outside_scope)]
    out += [(f"target.constraints[{i}].value", c.value.field, c.value.key) for i, c in enumerate(body.target.constraints)
            if c.value.source == "field" and c.value.field]
    return out


def validate_for_case(body: InterpretationBody, case: Case) -> list[str]:
    """Why the interpretation cannot be evaluated on this case (empty when it can): a field the case's
    medium does not have, a feature key no occurrence carries, a column header no row has."""
    features = {key for o in case.occurrences for key in o.features}
    headers = {h.strip().casefold() for o in case.occurrences if o.cell for h in o.cell.headers if h.strip()}
    errors: list[str] = []
    known = {o.id for o in case.occurrences}
    errors += [f"exceptions[{i}]: no occurrence {e.occurrence_id!r} in this case" for i, e in enumerate(body.exceptions) if e.occurrence_id not in known]
    for element, field, key in _predicates(body):
        if field == "row" and case.medium != "table":
            errors.append(f"{element}: a row field exists only for table cells; this case is {case.medium}")
        elif field == "row" and (key or "").strip().casefold() not in headers:
            errors.append(f"{element}: no column header “{key}” in this case")
        elif field == "feature" and key not in features:
            errors.append(f"{element}: no feature “{key}” in this case (available: {', '.join(sorted(features)) or 'none'})")
    return errors
