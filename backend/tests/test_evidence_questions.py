from types import SimpleNamespace

import pytest

from app.evidence_questions import (
    CandidateClue,
    CandidateEffect,
    CandidateFact,
    Challenge,
    DetectiveDraft,
    DraftCheck,
    EvidenceCheckSummary,
    EvidenceQuestionRequest,
    EvidenceRef,
    Finding,
    Inspection,
    Investigation,
    LinkedCellContext,
    LinkedCellCount,
    LookupContext,
    ProposedRelationship,
    RelationEnd,
    RelationMember,
    Relationship,
    SourceFact,
    _lens_assessment,
    _validated_check,
    evidence_questions,
    validated_questions,
)
from app.wikidata_facts import EntityFacts


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setattr("app.wikidata_facts.candidate_facts", lambda ids: {})
    monkeypatch.setattr("app.wikidata_facts.search", lambda query, limit=5: [])


def case(name: str, headers: list[str], values: list[str], target: int, candidates: list[tuple[str, str, str]]) -> EvidenceQuestionRequest:
    return EvidenceQuestionRequest(
        annotation_id=f"test:{name}", table_id="recorded-case", row_index=0, column_index=target, surface_value=name,
        headers=headers, values=values,
        candidates=[CandidateFact(id=identifier, label=label, description=description) for identifier, label, description in candidates],
    )


ABC = case("ABC", ["Year", "Actor", "Role", "Program", "Network"], ["1976 (34th)", "Ed Asner", "Axel Jordache", "Rich Man, Poor Man", "ABC"], 4,
           [("us", "American Broadcasting Company", "American television network"), ("au", "Australian Broadcasting Corporation", "Australian public broadcaster")])
SAINT_MAURICE = case("Saint-Maurice", ["", "Name", "Party"], ["Georges-Isidore Delisle", "Liberal", "Saint-Maurice"], 2,
                     [("district", "Saint-Maurice", "electoral district in Quebec"), ("commune", "Saint-Maurice", "commune in France")])


def check(**overrides) -> DraftCheck:
    values = dict(
        headline="Which network aired it?", kind="external_relationship",
        source_facts=[SourceFact(column=3, relevance="the program in this award row")],
        compared_candidate_ids=["us", "au"], candidate_metadata=[],
        relationship=ProposedRelationship(subject_column=3, relation="aired on"), missing_information=None,
        inspection=Inspection(kind="external_record", target="broadcast history of the program"),
        why="The program's broadcaster separates the networks.",
        findings=[], investigation=Investigation(kind="none", column=None, queries=[], why=""), found_candidate_ids=[],
        challengeable_claim="The Network column names the broadcaster that aired the program.",
        boundary_hypothesis=None,
    )
    values.update(overrides)
    return DraftCheck(**values)


def ai_settings(**overrides):
    values = dict(enable_evidence_detective=True, openai_api_key="test-key", evidence_detective_model="gpt-6-luna", openai_reasoning_effort="low")
    values.update(overrides)
    return SimpleNamespace(**values)


def test_valid_check_keeps_facts_metadata_and_relationship_apart():
    draft = check(candidate_metadata=[CandidateClue(candidate_id="au", field="description", quote="Australian public broadcaster")])
    [question], reasons = validated_questions(DetectiveDraft(primary=draft, alternatives=[]), ABC)
    assert reasons == []
    assert question.verification == "needs_lookup"
    assert [fact.column for fact in question.source_facts] == question.source_indices == [3]
    assert question.relation == "aired on" and question.relation_subject == 3
    assert question.candidate_ids == ["us", "au"]
    assert [clue.candidate_id for clue in question.candidate_clues] == ["au"]
    assert question.inspection.kind == "external_record"


def test_candidate_metadata_is_optional():
    [question], _ = validated_questions(DetectiveDraft(primary=check(), alternatives=[]), ABC)
    assert question.candidate_clues == []


@pytest.mark.parametrize(("bad", "reason"), [
    (check(source_facts=[SourceFact(column=9, relevance="nothing")]), "column 9"),           # column outside the row
    (check(source_facts=[]), "at least one source_facts"),                                  # not anchored, not missing_context
    (check(compared_candidate_ids=["us"]), "at least two"),                                 # distinguishes nothing
    (check(compared_candidate_ids=["us", "nbc"]), "not candidate ids"),                     # invented candidate
    (check(relationship=ProposedRelationship(subject_column=1, relation="aired on")), "subject_column"),
    (check(headline="Did it air on “NBC”?"), "'NBC'"),                                     # quoted value not recorded anywhere
    (check(inspection=Inspection(kind="table_column", target="")), "inspection.target"),
    (check(headline="Which network aired it in 1976?"), "Year = '1976 (34th)' without citing it"),  # an uncited awards year
    (check(headline="What does this column record?"), "generic"),
])
def test_checks_with_unresolved_references_are_dropped_with_a_reason(bad, reason):
    questions, reasons = validated_questions(DetectiveDraft(primary=bad, alternatives=[]), ABC)
    assert questions == [] and len(reasons) == 1 and reason in reasons[0]


def test_unverifiable_quotes_are_removed_but_the_question_stands():
    draft = check(candidate_metadata=[CandidateClue(candidate_id="us", field="description", quote="aired Rich Man, Poor Man"),
                                      CandidateClue(candidate_id="au", field="description", quote="Australian")])
    [question], _ = validated_questions(DetectiveDraft(primary=draft, alternatives=[]), ABC)
    assert [clue.quote for clue in question.candidate_clues] == ["Australian"]


def test_questions_about_missing_or_unverified_information_are_allowed():
    draft = check(headline="Which jurisdiction held this election", kind="missing_context", source_facts=[], missing_information="province or country",
                  relationship=ProposedRelationship(subject_column=2, relation="located in"), compared_candidate_ids=["district", "commune"],
                  inspection=Inspection(kind="source_provenance", target="the election's jurisdiction"))
    [question], _ = validated_questions(DetectiveDraft(primary=draft, alternatives=[]), SAINT_MAURICE)
    assert question.headline.endswith("?") and question.missing_information == "province or country" and question.verification == "needs_lookup"


def test_a_challenged_check_must_change():
    challenged = ABC.model_copy(update={"challenge": Challenge(reason="irrelevant_relationship", previous_headline="Which network aired it?", previous_relation="aired on", previous_columns=[3])})
    assert validated_questions(DetectiveDraft(primary=check(), alternatives=[]), challenged)[0] == []
    other = check(headline="Which country's broadcaster?", relationship=ProposedRelationship(subject_column=4, relation="based in"), source_facts=[SourceFact(column=4, relevance="the network named in the row")])
    assert len(validated_questions(DetectiveDraft(primary=other, alternatives=[]), challenged)[0]) == 1


def test_invalid_primary_yields_to_a_valid_alternative_and_alternatives_are_capped():
    draft = DetectiveDraft(primary=check(source_facts=[SourceFact(column=42, relevance="x")]),
                           alternatives=[check(headline="Which network aired it?"), check(headline="Which country produced it?"), check(headline="Third one?")])
    questions, reasons = validated_questions(draft, ABC)
    assert [question.headline for question in questions] == ["Which network aired it?", "Which country produced it?"]
    assert len(reasons) == 1 and reasons[0].startswith("primary:")


def test_abstains_without_a_provider_call_when_there_is_nothing_to_distinguish(monkeypatch):
    monkeypatch.setattr("app.evidence_questions.get_settings", lambda: ai_settings())
    monkeypatch.setattr("app.evidence_questions._draft_with_ai", lambda _request, _context, _feedback=None, previous=None: pytest.fail("no call expected"))
    single = ABC.model_copy(update={"annotation_id": "test:single", "candidates": ABC.candidates[:1]})
    assert evidence_questions(single).mode == "abstained"


def test_unavailable_without_a_key_and_no_rule_based_substitute(monkeypatch):
    monkeypatch.setattr("app.evidence_questions.get_settings", lambda: ai_settings(openai_api_key=None))
    result = evidence_questions(ABC)
    assert result.mode == "unavailable" and result.questions == []


def test_answers_are_cached_by_evidence_version_and_challenge(monkeypatch):
    monkeypatch.setattr("app.evidence_questions.get_settings", lambda: ai_settings())
    calls = []
    def draft(request, _context, _feedback=None, previous=None):
        calls.append(request.challenge)
        return DetectiveDraft(primary=None, alternatives=[]) if request.challenge else DetectiveDraft(primary=check(), alternatives=[])
    monkeypatch.setattr("app.evidence_questions._draft_with_ai", draft)
    request = ABC.model_copy(update={"annotation_id": "test:cache"})
    first = evidence_questions(request)
    assert first.mode == "ai" and evidence_questions(request) is first
    challenged = request.model_copy(update={"challenge": Challenge(reason="different_evidence", previous_headline="Which network aired it?", previous_relation="aired on", previous_columns=[3])})
    assert evidence_questions(challenged).mode == "abstained"
    assert evidence_questions(request) is first
    assert len(calls) == 2


def test_provider_failure_is_unavailable_and_retried(monkeypatch):
    monkeypatch.setattr("app.evidence_questions.get_settings", lambda: ai_settings())
    calls = []
    def fail(_request, _context, _feedback=None, previous=None):
        calls.append(1)
        raise ConnectionError("test provider unavailable")
    monkeypatch.setattr("app.evidence_questions._draft_with_ai", fail)
    request = ABC.model_copy(update={"annotation_id": "test:provider-failure"})
    assert evidence_questions(request).mode == "unavailable"
    assert evidence_questions(request).mode == "unavailable"
    assert calls == [1, 1]


def test_a_rejected_draft_is_regenerated_once_with_the_reasons(monkeypatch):
    monkeypatch.setattr("app.evidence_questions.get_settings", lambda: ai_settings())
    feedbacks = []
    def draft(_request, _context, feedback=None, previous=None):
        feedbacks.append(feedback)
        return DetectiveDraft(primary=check() if feedback else check(source_facts=[SourceFact(column=9, relevance="x")]), alternatives=[])
    monkeypatch.setattr("app.evidence_questions._draft_with_ai", draft)
    result = evidence_questions(ABC.model_copy(update={"annotation_id": "test:retry"}))
    assert result.mode == "ai" and result.regenerated
    assert feedbacks[0] is None and "column 9" in feedbacks[1][0]
    assert len(feedbacks) == 2


def test_an_abstention_is_not_retried(monkeypatch):
    monkeypatch.setattr("app.evidence_questions.get_settings", lambda: ai_settings())
    calls = []
    def draft(_request, _context, feedback=None, previous=None):
        calls.append(feedback)
        return DetectiveDraft(primary=None, alternatives=[])
    monkeypatch.setattr("app.evidence_questions._draft_with_ai", draft)
    result = evidence_questions(ABC.model_copy(update={"annotation_id": "test:abstain"}))
    assert result.mode == "abstained" and not result.regenerated and calls == [None]


J2 = EvidenceQuestionRequest(
    annotation_id="test:J2", table_id="t", row_index=3, column_index=2, surface_value="J2 League",
    headers=["Season", "Club", "League"], values=["2001", "Ventforet Kofu", "J2 League"],
    candidates=[CandidateFact(id="Q1140581", label="J2 League", description="second level of association football in Japan"),
                CandidateFact(id="Q105316354", label="2021 J2 League", description="23rd season of the J2 League")],
    evidence_checks=[EvidenceCheckSummary(label="Season", source_field="Season", source_value="2001", outcomes={"Q1140581": "unknown", "Q105316354": "conflict"})],
)
SEASON_2021 = Finding(candidate_id="Q105316354", status="contradicted", reason="2021 season, row season is 2001",
                      evidence=[EvidenceRef(source="row_cell", column=0, candidate_id=None, property=None, value="2001"),
                                EvidenceRef(source="candidate_record", column=None, candidate_id="Q105316354", property="label", value="2021 J2 League")])
ROW_SEASON = EvidenceRef(source="row_cell", column=0, candidate_id=None, property=None, value="2001")


def league_check(**overrides) -> DraftCheck:
    values = dict(headline="League or its 2001 season?", kind="existing_evidence", source_facts=[SourceFact(column=0, relevance="the season of this club record")],
                  compared_candidate_ids=["Q1140581", "Q105316354"], relationship=ProposedRelationship(subject_column=2, relation="denotes"),
                  inspection=Inspection(kind="remaining_candidates", target="league versus 2001 season"), findings=[SEASON_2021])
    values.update(overrides)
    return check(**values)


def test_a_finding_needs_both_sides_or_it_is_downgraded_to_unresolved():
    [question], _ = validated_questions(DetectiveDraft(primary=league_check(), alternatives=[]), J2)
    assert [(f.candidate_id, f.status) for f in question.findings] == [("Q105316354", "contradicted")]
    assert question.remaining_candidate_ids == ["Q1140581"] and question.sufficiency == "distinguishes"
    # A one-sided dating year is completed from the cited Season cell (see the year-comparison test);
    # any other one-sided claim stays unresolved.
    dated = SEASON_2021.model_copy(update={"evidence": SEASON_2021.evidence[1:]})
    [question], _ = validated_questions(DetectiveDraft(primary=league_check(findings=[dated]), alternatives=[]), J2)
    assert [f.status for f in question.findings] == ["contradicted"]
    one_sided = SEASON_2021.model_copy(update={"evidence": [EvidenceRef(source="candidate_record", column=None, candidate_id="Q105316354", property="label", value="J2 League")]})
    [question], _ = validated_questions(DetectiveDraft(primary=league_check(findings=[one_sided]), alternatives=[]), J2)
    assert [(f.status, f.reason) for f in question.findings] == [("unresolved", "the AI claimed more than its citations show")]
    assert question.remaining_candidate_ids == ["Q1140581", "Q105316354"] and question.sufficiency == "not_distinguished"


def test_citations_must_resolve_to_the_row_the_records_the_checks_or_retrieved_facts():
    status = lambda finding, context=None: validated_questions(DetectiveDraft(primary=league_check(findings=[finding]), alternatives=[]), J2, context)[0][0].findings[0].status  # noqa: E731
    assert status(SEASON_2021.model_copy(update={"evidence": [EvidenceRef(source="row_cell", column=0, candidate_id=None, property=None, value="1999"), SEASON_2021.evidence[1]]})) == "unresolved"
    assert status(SEASON_2021.model_copy(update={"evidence": [EvidenceRef(source="existing_check", column=None, candidate_id="Q105316354", property="Season", value="conflict")]})) == "contradicted"
    retrieved = SEASON_2021.model_copy(update={"evidence": [ROW_SEASON, EvidenceRef(source="wikidata", column=None, candidate_id="Q105316354", property="point in time", value="2021")]})
    facts = LookupContext(status="done", facts={"Q105316354": EntityFacts(id="Q105316354", label="2021 J2 League", properties={"point in time": ["2021"]})})
    assert status(retrieved) == "unresolved" and status(retrieved, facts) == "contradicted"


def test_sufficiency_is_a_categorical_rule_over_validated_findings():
    league_too = Finding(candidate_id="Q1140581", status="contradicted", reason="not a season",
                         evidence=[ROW_SEASON, EvidenceRef(source="candidate_record", column=None, candidate_id="Q1140581", property="description", value="second level")])
    [question], _ = validated_questions(DetectiveDraft(primary=league_check(findings=[SEASON_2021, league_too]), alternatives=[]), J2)
    assert question.remaining_candidate_ids == [] and question.sufficiency == "none_fits"


def test_a_matching_season_year_does_not_by_itself_favor_the_edition():
    request = J2.model_copy(update={"candidates": [J2.candidates[0], CandidateFact(id="Q2001", label="2001 J. League Division 2", description="2001 football season")]})
    season = Finding(candidate_id="Q2001", status="supported", reason="season dated 2001",
                     evidence=[ROW_SEASON, EvidenceRef(source="wikidata", column=None, candidate_id="Q2001", property="point in time", value="2001")])
    facts = LookupContext(status="done", facts={"Q2001": EntityFacts(id="Q2001", label="2001 J. League Division 2", properties={"point in time": ["2001"]})})
    [question], _ = validated_questions(DetectiveDraft(primary=league_check(findings=[season], compared_candidate_ids=["Q1140581", "Q2001"]), alternatives=[]), request, facts)
    from app.evidence_questions import _workspace
    result = _workspace(question, request, facts)
    assert any(relation.comparator == "equal" for relation in result.relationships)
    assert result.assessment.outcome == "competing" and result.assessment.favored_candidate_id is None


def test_existing_link_majority_can_block_a_conflicting_evidence_lead_but_never_create_one():
    [question], _ = validated_questions(DetectiveDraft(primary=check(), alternatives=[]), ABC)
    effects = [CandidateEffect(candidate_id="us", label="American ABC", group="plausible", status="supported", chip="", reason=""),
               CandidateEffect(candidate_id="au", label="Australian ABC", group="plausible", status="unresolved", chip="", reason="")]
    relation = Relationship(id="r0", comparator="names_this",
                            left=RelationEnd(source="row_cell", label="Program", value="Rich Man, Poor Man", column=3),
                            right=RelationEnd(source="related_entity", label="original broadcaster"),
                            members=[RelationMember(candidate_id="us", label="American ABC", value="American ABC", status="supported")])
    majority = LinkedCellContext(total_count=10, observed_count=10, current_links=[LinkedCellCount(id="au", label="Australian ABC", count=8),
                                                                                     LinkedCellCount(id="us", label="American ABC", count=2)])
    assert _lens_assessment(question, effects, [relation], None).favored_candidate_id == "us"
    assert _lens_assessment(question, effects, [relation], majority).outcome == "competing"
    majority.linked_total = 20  # More assignments exist beyond the transmitted top links.
    assert _lens_assessment(question, effects, [relation], majority).favored_candidate_id == "us"
    majority.linked_total = 0
    majority.current_links = [LinkedCellCount(id="us", label="American ABC", count=8), LinkedCellCount(id="au", label="Australian ABC", count=2)]
    assert _lens_assessment(question, effects, [], majority).outcome == "insufficient"


def test_the_one_investigation_runs_once_and_the_reassessment_reports_what_changed(monkeypatch):
    monkeypatch.setattr("app.evidence_questions.get_settings", lambda: ai_settings())
    found = EntityFacts(id="Q999", label="2001 J. League Division 2", description="season", properties={"point in time": ["2001"]})
    searches = []
    monkeypatch.setattr("app.wikidata_facts.search", lambda query, limit=5: searches.append(query) or ([found] if "Division 2" in query else []))
    previous_seen = []
    def draft(_request, context, _feedback=None, previous=None):
        previous_seen.append(previous)
        if previous is None:
            return DetectiveDraft(primary=league_check(findings=[], investigation=Investigation(kind="missing_entity", column=None, queries=["2001 J2 League", "2001 J. League Division 2"], why="no listed season matches 2001")), alternatives=[])
        supported = Finding(candidate_id="Q999", status="supported", reason="season dated 2001",
                            evidence=[ROW_SEASON, EvidenceRef(source="wikidata", column=None, candidate_id="Q999", property="point in time", value="2001")])
        return DetectiveDraft(primary=league_check(compared_candidate_ids=["Q1140581", "Q999"], found_candidate_ids=["Q999"], findings=[SEASON_2021, supported]), alternatives=[])
    monkeypatch.setattr("app.evidence_questions._draft_with_ai", draft)
    result = evidence_questions(J2.model_copy(update={"annotation_id": "test:investigate"}))
    [question] = result.questions
    assert searches == ["2001 J2 League", "2001 J. League Division 2"] and len(previous_seen) == 2 and previous_seen[1] is not None
    assert question.investigation.status == "found" and question.investigation.retrieved == ["Q999"]
    assert {(c.candidate_id, c.before, c.after) for c in question.changes} == {("Q105316354", "unresolved", "contradicted"), ("Q999", "unresolved", "supported")}
    assert question.remaining_candidate_ids == ["Q1140581", "Q999"] and question.sufficiency == "narrows"
    groups = {effect.candidate_id: effect.group for effect in question.workspace.candidate_effect}
    assert groups == {"Q1140581": "plausible", "Q105316354": "ruled_out", "Q999": "search_suggested"}
    relations = {relation.comparator: relation for relation in question.workspace.relationships}
    assert relations["differs"].left.label == "Season" and relations["differs"].left.value == "2001"
    assert [member.candidate_id for member in relations["differs"].members] == ["Q105316354"]
    assert relations["equal"].right.label == "point in time" and [member.value for member in relations["equal"].members] == ["2001"]
    effect_of = {effect.candidate_id: effect for effect in question.workspace.candidate_effect}
    assert effect_of["Q105316354"].relation_ids == [relations["differs"].id]
    basis = {effect.candidate_id: (effect.basis, effect.rule) for effect in question.workspace.candidate_effect}
    assert basis["Q999"] == ("fact", "row 2001 = point in time 2001")
    assert basis["Q105316354"] == ("fact", "row 2001 ≠ label 2021")


def test_a_failed_search_is_reported_and_the_first_assessment_stands(monkeypatch):
    monkeypatch.setattr("app.evidence_questions.get_settings", lambda: ai_settings())
    calls = []
    def draft(_request, _context, _feedback=None, previous=None):
        calls.append(previous)
        return DetectiveDraft(primary=league_check(investigation=Investigation(kind="missing_entity", column=None, queries=["2001 J2 League"], why="missing season")), alternatives=[])
    monkeypatch.setattr("app.evidence_questions._draft_with_ai", draft)
    [question] = evidence_questions(J2.model_copy(update={"annotation_id": "test:no-results"})).questions
    assert question.investigation.status == "no_results" and question.changes == [] and calls == [None]


def test_an_unreachable_wikidata_degrades_to_stored_records(monkeypatch):
    monkeypatch.setattr("app.evidence_questions.get_settings", lambda: ai_settings())
    def down(ids):
        raise ConnectionError("offline")
    monkeypatch.setattr("app.wikidata_facts.candidate_facts", down)
    monkeypatch.setattr("app.evidence_questions._draft_with_ai", lambda _request, context, _feedback=None, previous=None: DetectiveDraft(primary=league_check(investigation=Investigation(kind="missing_entity", column=None, queries=["2001 J2 League"], why="x")), alternatives=[]))
    result = evidence_questions(J2.model_copy(update={"annotation_id": "test:offline"}))
    assert result.mode == "ai" and result.lookup == "unavailable" and result.questions[0].investigation is None


def test_a_fact_about_a_row_entity_can_settle_a_relationship(monkeypatch):
    monkeypatch.setattr("app.evidence_questions.get_settings", lambda: ai_settings())
    program = EntityFacts(id="Q1248656", label="Rich Man, Poor Man", properties={"original broadcaster": ["American Broadcasting Company [Q169889]"]})
    monkeypatch.setattr("app.wikidata_facts.search", lambda query, limit=5: [program] if query == "Rich Man, Poor Man" else [])
    aired = Finding(candidate_id="au", status="contradicted", reason="the program's original broadcaster is American",
                    evidence=[EvidenceRef(source="row_cell", column=3, candidate_id=None, property=None, value="Rich Man, Poor Man"),
                              EvidenceRef(source="related_entity", column=None, candidate_id="Q1248656", property="original broadcaster", value="American Broadcasting Company")])
    def draft(_request, context, _feedback=None, previous=None):
        if not context.related:
            return DetectiveDraft(primary=check(investigation=Investigation(kind="related_entity", column=3, queries=["Rich Man, Poor Man"], why="its broadcaster decides")), alternatives=[])
        return DetectiveDraft(primary=check(findings=[aired], inspection=Inspection(kind="remaining_candidates", target="the remaining network")), alternatives=[])
    monkeypatch.setattr("app.evidence_questions._draft_with_ai", draft)
    [question] = evidence_questions(ABC.model_copy(update={"annotation_id": "test:related"})).questions
    assert question.remaining_candidate_ids == ["us"] and question.sufficiency == "distinguishes"
    assert [(related.column, related.facts.id) for related in question.related_facts] == [(3, "Q1248656")]
    assert [(c.candidate_id, c.before, c.after) for c in question.changes] == [("au", "unresolved", "contradicted")]
    workspace = question.workspace
    assert workspace.summary_status.sufficiency == "distinguishes" and workspace.summary_status.readiness == "narrowed_to_one"
    assert workspace.assessment.outcome == "favors" and workspace.assessment.favored_candidate_id == "us"
    assert workspace.assessment.relation_ids == [next(r.id for r in workspace.relationships if r.comparator == "names_other")]
    assert workspace.assessment.assumption == "The Network column names the broadcaster that aired the program."
    assert workspace.summary_status.excluded_by_fact == 1 and workspace.summary_status.excluded_by_interpretation == 0
    assert workspace.summary_status.lookups == 1 and workspace.next_step.kind == "compare_remaining"
    kinds = {capsule.kind for capsule in workspace.evidence_used}
    assert {"row_fact", "retrieved_fact"} <= kinds and "gap" not in kinds
    au = next(effect for effect in workspace.candidate_effect if effect.candidate_id == "au")
    assert au.group == "ruled_out" and au.before == "unresolved" and au.chip.startswith("original broadcaster")
    assert au.basis == "fact" and "original broadcaster" in au.rule  # the fact names another entity
    retrieved = next(capsule for capsule in workspace.evidence_used if capsule.kind == "retrieved_fact")
    assert retrieved.id in au.evidence_ids and retrieved.columns == [3]
    [relation] = [relation for relation in workspace.relationships if relation.comparator == "names_other"]
    assert relation.left.label == "Program" and relation.right.entity_id == "Q1248656" and relation.members[0].candidate_id == "au"


def test_a_type_reading_is_an_interpretation_not_a_checked_fact():
    reading = Finding(candidate_id="Q105316354", status="contradicted", reason="a season page, not a league",
                      evidence=[EvidenceRef(source="row_cell", column=2, candidate_id=None, property=None, value="J2 League"),
                                EvidenceRef(source="candidate_record", column=None, candidate_id="Q105316354", property="description", value="23rd season")])
    [question], _ = validated_questions(DetectiveDraft(primary=league_check(findings=[reading]), alternatives=[]), J2)
    from app.evidence_questions import _workspace
    effect = next(e for e in _workspace(question, J2, LookupContext()).candidate_effect if e.candidate_id == "Q105316354")
    assert effect.group == "ruled_out" and effect.basis == "interpretation" and effect.rule == ""
    assert _workspace(question, J2, LookupContext()).assessment.outcome == "competing"


def test_years_are_compared_only_when_the_property_dates_the_entity():
    inception = Finding(candidate_id="Q1140581", status="contradicted", reason="founded 1999, row is 2001",
                        evidence=[ROW_SEASON, EvidenceRef(source="wikidata", column=None, candidate_id="Q1140581", property="inception", value="1999")])
    facts = LookupContext(status="done", facts={"Q1140581": EntityFacts(id="Q1140581", label="J2 League", properties={"inception": ["1999"]})})
    [question], _ = validated_questions(DetectiveDraft(primary=league_check(findings=[inception]), alternatives=[]), J2, facts)
    from app.evidence_questions import _workspace
    workspace = _workspace(question, J2, facts)
    effect = next(e for e in workspace.candidate_effect if e.candidate_id == "Q1140581")
    assert effect.basis == "interpretation"  # a league's inception is not the row's season
    assert all(relation.comparator not in {"equal", "differs"} for relation in workspace.relationships)


BIO = EvidenceQuestionRequest(
    annotation_id="test:bio", table_id="t", row_index=2, column_index=1, surface_value="Actinobacteria",
    headers=["kingdom", "phylum", "class"], values=["Bacteria", "Actinobacteria", "Actinobacteria"],
    candidates=[CandidateFact(id="Q130914", label="Actinomycetota", description="phylum of bacteria")],
)


def test_a_single_stored_candidate_is_compared_with_entities_found_by_searching_the_cell(monkeypatch):
    monkeypatch.setattr("app.evidence_questions.get_settings", lambda: ai_settings())
    found = EntityFacts(id="Q26262282", label="Actinomycetia", description="class of bacteria", properties={"taxon rank": ["class [Q37517]"]})
    searches = []
    monkeypatch.setattr("app.wikidata_facts.search", lambda query, limit=5: searches.append(query) or [found])
    monkeypatch.setattr("app.wikidata_facts.candidate_facts", lambda ids: {"Q130914": EntityFacts(id="Q130914", label="Actinomycetota", properties={"taxon rank": ["phylum [Q38348]"]})})
    payloads = []
    def draft(request, context, _feedback=None, previous=None):
        payloads.append(context.discovery)
        rank_fits = Finding(candidate_id="Q130914", status="supported", reason="a phylum in a phylum column",
                            evidence=[EvidenceRef(source="row_cell", column=1, candidate_id=None, property=None, value="Actinobacteria"),
                                      EvidenceRef(source="wikidata", column=None, candidate_id="Q130914", property="taxon rank", value="phylum")])
        rank_differs = Finding(candidate_id="Q26262282", status="contradicted", reason="a class, not a phylum",
                               evidence=[EvidenceRef(source="row_cell", column=1, candidate_id=None, property=None, value="Actinobacteria"),
                                         EvidenceRef(source="wikidata", column=None, candidate_id="Q26262282", property="taxon rank", value="class")])
        return DetectiveDraft(primary=check(headline="Phylum or class?", kind="existing_evidence", source_facts=[SourceFact(column=1, relevance="the phylum cell")],
                                            relationship=ProposedRelationship(subject_column=1, relation="has rank"), compared_candidate_ids=["Q130914", "Q26262282"],
                                            found_candidate_ids=["Q26262282"], findings=[rank_fits, rank_differs],
                                            inspection=Inspection(kind="remaining_candidates", target="the phylum")), alternatives=[])
    monkeypatch.setattr("app.evidence_questions._draft_with_ai", draft)
    [question] = evidence_questions(BIO).questions
    assert searches == ["Actinobacteria"] and payloads == [True]
    assert [facts.id for facts in question.found_candidates] == ["Q26262282"]
    effects = {effect.candidate_id: effect for effect in question.workspace.candidate_effect}
    # A found entity that a fact contradicts is ruled out, not left for the reviewer.
    assert effects["Q26262282"].group == "ruled_out" and effects["Q26262282"].basis == "fact"
    assert question.remaining_candidate_ids == ["Q130914"]
    assert effects["Q130914"].rule == "column header phylum = taxon rank phylum"
    comparators = {relation.comparator for relation in question.workspace.relationships}
    assert {"rank_match", "rank_differs"} <= comparators
    assert next(r for r in question.workspace.relationships if r.comparator == "rank_match").left.label == "column header"


def test_without_any_competitor_a_single_candidate_abstains(monkeypatch):
    monkeypatch.setattr("app.evidence_questions.get_settings", lambda: ai_settings())
    monkeypatch.setattr("app.evidence_questions._draft_with_ai", lambda *_args, **_kwargs: pytest.fail("no model call expected"))
    assert evidence_questions(BIO.model_copy(update={"annotation_id": "test:bio-none"})).mode == "abstained"


def test_a_value_repeated_in_a_cited_cell_counts_as_cited():
    draft = check(headline="Phylum or class for Actinobacteria?", kind="existing_evidence", source_facts=[SourceFact(column=1, relevance="the phylum cell")],
                  relationship=ProposedRelationship(subject_column=1, relation="has rank"), compared_candidate_ids=["Q130914"],
                  inspection=Inspection(kind="remaining_candidates", target="the phylum"))
    _question, reason = _validated_check(draft, BIO, 0, LookupContext())
    assert "without citing it" not in (reason or "")


def test_a_year_comparison_is_completed_from_the_cited_row_cell_only_when_the_years_bear_it_out():
    request = EvidenceQuestionRequest(
        annotation_id="test:season", table_id="t", row_index=3, column_index=2, surface_value="J2 League",
        headers=["Season", "Club", "League"], values=["2001", "Ventforet Kofu", "J2 League"],
        candidates=[CandidateFact(id="Q2021", label="2021 J2 League"), CandidateFact(id="Q2018", label="2018 J2 League")],
    )
    context = LookupContext(facts={"Q2021": EntityFacts(id="Q2021", label="2021 J2 League", properties={"point in time": ["2021"]}),
                                   "Q2018": EntityFacts(id="Q2018", label="2018 J2 League", properties={"point in time": ["2001"]})})
    def year_only(candidate_id, year):
        return Finding(candidate_id=candidate_id, status="contradicted", reason="a different season",
                       evidence=[EvidenceRef(source="wikidata", column=None, candidate_id=candidate_id, property="point in time", value=year)])
    draft = check(headline="Which season of the league?", kind="existing_evidence", source_facts=[SourceFact(column=0, relevance="the season")],
                  relationship=ProposedRelationship(subject_column=0, relation="season of"), compared_candidate_ids=["Q2021", "Q2018"],
                  findings=[year_only("Q2021", "2021"), year_only("Q2018", "2001")], inspection=Inspection(kind="remaining_candidates", target="the season"))
    question, reason = _validated_check(draft, request, 0, context)
    assert reason is None
    status = {finding.candidate_id: finding.status for finding in question.findings}
    # 2021 ≠ 2001 bears out the contradiction; a claimed contradiction on a matching year does not.
    assert status == {"Q2021": "contradicted", "Q2018": "unresolved"}
    assert question.findings[0].evidence[0].source == "row_cell" and question.findings[0].evidence[0].column == 0
    # A row citation that fails only on wording ("2001 season") still lets the year comparison complete it.
    worded = year_only("Q2021", "2021").model_copy(update={"evidence": [EvidenceRef(source="row_cell", column=0, candidate_id=None, property=None, value="2001 season"),
                                                                          *year_only("Q2021", "2021").evidence]})
    question, _ = _validated_check(draft.model_copy(update={"findings": [worded]}), request, 0, context)
    assert question.findings[0].status == "contradicted"


def test_concurrent_identical_requests_share_one_model_call(monkeypatch):
    # View 3 starts the lens on selection, so the same snapshot can arrive twice at once.
    import threading
    import time
    monkeypatch.setattr("app.evidence_questions.get_settings", lambda: ai_settings())
    calls = []
    def draft(_request, _context, feedback=None, previous=None):
        calls.append(feedback)
        time.sleep(0.05)
        return DetectiveDraft(primary=None, alternatives=[])
    monkeypatch.setattr("app.evidence_questions._draft_with_ai", draft)
    request = ABC.model_copy(update={"annotation_id": "test:concurrent"})
    results = []
    threads = [threading.Thread(target=lambda: results.append(evidence_questions(request))) for _ in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(calls) == 1 and [result.mode for result in results] == ["abstained"] * 3


def test_a_boundary_hypothesis_is_kept_only_when_a_validated_finding_cites_its_cell():
    from app.evidence_questions import DraftBoundaryHypothesis
    def hypothesis(**overrides):
        values = dict(column=0, distinguishes="season year", candidate_ids=["Q105316354"], why="This row's Season dates the edition.")
        values.update(overrides)
        return DraftBoundaryHypothesis(**values)
    def kept(draft_hypothesis):
        [question], _ = validated_questions(DetectiveDraft(primary=league_check(findings=[SEASON_2021], boundary_hypothesis=draft_hypothesis), alternatives=[]), J2)
        return question.boundary_hypothesis
    season = kept(hypothesis())
    assert season is not None and (season.header, season.value, season.candidate_ids) == ("Season", "2001", ["Q105316354"])
    assert kept(None) is None
    assert kept(hypothesis(column=2)) is None  # the mention's own cell
    assert kept(hypothesis(column=1)) is None  # no validated finding cites the Club cell
    assert kept(hypothesis(why="Every J2 League row should link to its season.")) is None  # a general rule
    assert kept(hypothesis(candidate_ids=["Qinvented"])) is None


def test_without_a_named_hypothesis_the_cell_that_separates_validated_findings_is_used():
    supported = Finding(candidate_id="Q1140581", status="supported", reason="names the league",
                        evidence=[ROW_SEASON, EvidenceRef(source="candidate_record", column=None, candidate_id="Q1140581", property="label", value="J2 League")])
    [question], _ = validated_questions(DetectiveDraft(primary=league_check(findings=[SEASON_2021, supported]), alternatives=[]), J2)
    assert question.boundary_hypothesis is not None
    assert (question.boundary_hypothesis.header, question.boundary_hypothesis.value) == ("Season", "2001")
    # One-sided findings separate nothing, so no hypothesis is derived.
    [question], _ = validated_questions(DetectiveDraft(primary=league_check(findings=[SEASON_2021]), alternatives=[]), J2)
    assert question.boundary_hypothesis is None
