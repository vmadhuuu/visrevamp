# Generalizing VisRevamp beyond tables

## Sources

- **Code audit.** A read-only audit of `backend/app` and `frontend/src`. Citations were
  spot-checked: `schemas.py:141-152`, `db/models.py:192-201`, and `BoundaryEditorPage.tsx:714`.
- **Proof of concept.** The container adapters in [src/adapters.py](src/adapters.py), exercised
  on real AIDA and table occurrences in every experiment here.

No production code was changed.

## 1. Container adapter: the abstraction

| Adapter part | Table (2T, BioDivTab) | Text (AIDA) | Used in this study by |
|---|---|---|---|
| **Context renderer** | Header source (real / recovered / anonymized), row as header→value, neighbouring rows, column values, title | Headline, desk topic, NER tag, marked sentence, previous and next sentence, document excerpt, other mentions | Agent payloads for B1, B2 and B3 (`render(occ, "full" or "compact")`) |
| **Context groups** | Same real header, else same table and column | Same desk topic and NER tag | B5 filter (`context_group`) |
| **Context attributes** | header, header_source, table, column, is_header_cell | topic_desk, ner_tag, document | Grouping, evidence |
| **Proposal-graph features** | Header TF-IDF, row values, schema (current HarmonyGNN) | Sentence/headline text, topic, co-mentions, NER: *new*, needs recalibration | Not built |

**Proof of concept.** `text_occurrence_as_visrevamp_case()` maps a real AIDA mention onto the
production `AnnotationCase` contract, and a test validates it with the backend's own pydantic
schema ([tests/test_pipeline.py](tests/test_pipeline.py), 11 tests pass). It works, but only by
shoehorning:
- `row_index` becomes the sentence index;
- `column_index` is fixed at 0;
- `row_context.values` / `table_context.headers` become named text fields.

Header-equality features would then compare field *names*, which carry no meaning. The schema
fits; the semantics don't.

## 2. Component mapping

| VisRevamp component | Current file(s) | Verdict for text | What changes |
|---|---|---|---|
| **View 1** Repair Opportunities / mention-population browser | `OpportunityExplorer.tsx`, `MentionHexMap.tsx`; `real_data/discovery.py`, `opportunities.py` | **Adapter** | Population = normalized mention is already container-neutral (`discovery.py:1191`). Readiness rules require row values and headers (`opportunities.py:101-134`), and "conflicting recurring link" requires ≥2 *tables* (`:148`). Relabel tables → containers. |
| **View 2** Table Context | `TableContextView.tsx`, `sourceContext.ts`, `recordComparison.ts`, `source_headers.py` | **Table-only → replace** | Needs a text renderer: marked sentence, paragraph, headline, neighbouring mentions. |
| **View 3** Entity Diagnosis / Enquiry Lens | `EntityEvidenceCanvas`, `AiEvidenceDetective`, `evidence_questions.py`, `wikidata_facts.py` | **Adapter** (KG side reusable as-is) | Evidence refs are `row_cell` / `neighbor_rows` / `table_column`, and validation indexes `values[column]` (`evidence_questions.py:30-46, 532-678`). It needs `sentence_span` / `document` / `co_mention` refs. `wikidata_facts.py` is neutral. |
| **View 4** Repair Boundary / teaching | `BoundaryInspectionView`, `EvidenceField.tsx`, `boundaryClue.ts`; `boundary_graph/*`, `real_data/proposals.py` | **Adapter + model change** | Graph and inference maths take matrices (reusable). Features whitelist header, row and schema (`features.py:13-33`, `representation.py:243-257`), so HarmonyGNN must be retrained or recalibrated. Conditions are `row_value + header` (`proposals.py:20-60`). Teaching disqualifies cases without `table_id` or row values (`teaching.py:125`). |
| **Repair Impact / consequence preview** | `RepairImpactBar.tsx`, `ConsequenceDiffView.tsx`; `consequences.py` → `sim/scope.py` | **Mostly reusable** | Output is ID-based. Inputs flatten to `POLICY_COLUMNS` with `row_index`, `column_index` and `normalized_header` (`consequences.py:302-345`). The diff view shows ±2 columns. |
| **Repair authorization / apply / undo / provenance** | `repair_boundaries/service.py`, `RepairBoundaryProvenance` | **Reusable unchanged** | Boundary versions, transitions and provenance are keyed by opaque case IDs. The live editor never applies a repair ("No repair was executed", `BoundaryEditorPage.tsx:714`). Real apply/undo exists only on legacy table-keyed routes. |

## 3. Hidden table assumptions that matter

1. **Coordinates in the schema.** `AnnotationCase` requires `table_id`, `row_index ≥ 0` and
   `column_index ≥ 0` (`schemas.py:141-152`); `AnnotationCaseRecord` indexes on them. Text needs
   a `container_type` plus offsets.
2. **The column as the unit of context.** Grouping (`annotations/grouping.py`, propagation
   `same_column`), CTA-based types and "dominant header" pattern labels all assume column
   semantics. Text has no column. The nearest equivalents found here were *desk topic* (strong on
   AIDA) and NER tag.
3. **Single-target boundaries.** One `proposed_correction` with include/exclude/defer sets
   (`models.py:192-201`). In the AIDA `Pakistan` and `England` populations, the correct repair is
   a **multi-target partition** (team / country / U21 team). **The autonomous agent produced such
   partitions unprompted; the current interface cannot represent them.** This holds for tables
   too (2T `Corning` and `Paul Davis` had three targets each).
4. **Evidence provenance strings** ("table · row N") and source-anchored evidence checks.
5. **Repeated mentions across documents** work as they do across tables. The population
   abstraction transfers cleanly; only rendering and grouping cues differ.

## 4. Verdict

- **The concept transfers.** The population, a seed correction, scope decisions, consequence
  preview, and authorization with provenance carry over. The study ran identical agent, scoring
  and boundary code over tables and text through one adapter interface.
- **The implementation does not, yet.** View 2 must be replaced. Views 3–4 need a context-
  reference abstraction and recalibrated graph features. The data model needs container-neutral
  coordinates.
- **Most important design implication, from data rather than from the code audit:** support
  multi-target partitions and explicit *convention* statements, since that is where the observed
  failures are. Rendering text is not the bottleneck.
- **Estimated scope** (not implemented):
  - a `ContextRef` type plus a text renderer: small;
  - schema migration to container-neutral coordinates: moderate;
  - re-featurizing and recalibrating the boundary graph for text: moderate, and needs labelled
    text populations.
