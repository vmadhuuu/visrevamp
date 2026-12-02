**References: AI-generated under the stated reference policies (blind Claude annotators, a different model family from \sys's), not validated by a human; results are agreement with these references.**

## Table 6.2: outcomes (per population and joint)

| Population | Condition | Counterexamples | Generalizing changes accepted | Verification judgments | Beneficial | Harmful | Lateral | Preserved | Applicability-only | Unresolved | Unchanged (wrong) | Failed previews | Rejected (clause) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Governor (news) | S1 Instance-only | 725 | -- | -- | 0 | 0 | 0 | 1.0 | 0 | 0 | 25.0 | -- | -- |
| Governor (news) | S2 Fixed scope | 575 | 284 | -- | 15.6 | 0 | 1.4 | 1.0 | 0 | 0 | 8.0 | -- | -- |
| Governor (news) | S3 Fixed scope + verification | 575 | 284 | 150 | 15.6 | 0 | 1.4 | 1.0 | 0 | 0 | 8.0 | -- | -- |
| Governor (news) | S4 Unguarded LLM refinement | 90 | 71 | -- | 5.0 | 1.0 | 18.0 | 0 | 0.2 | 0 | 1.8 | 42 | 0 |
| Governor (news) | S5 ConVera verified refinement | 650 | 40 | 65 | 4.8 | 0.7 | 10.9 | 0.3 | 0.0 | 0 | 9.3 | 173 | a:192 / c:10 |
| Liberal (tables) | S1 Instance-only | 25 | -- | -- | 0 | 0 | 0 | 51.0 | 0 | 0 | 0 | -- | -- |
| Liberal (tables) | S2 Fixed scope | 105 | 120 | -- | 0 | 3.4 | 0 | 47.6 | 0 | 0 | 0 | -- | -- |
| Liberal (tables) | S3 Fixed scope + verification | 15 | 7 | 52 | 0 | 0 | 0 | 51.0 | 0 | 0 | 0 | -- | -- |
| Liberal (tables) | S4 Unguarded LLM refinement | 25 | 43 | -- | 0 | 0 | 0 | 35.5 | 15.5 | 0 | 0 | 0 | 0 |
| Liberal (tables) | S5 ConVera verified refinement | 25 | 0 | 0 | 0 | 0 | 0 | 51.0 | 0 | 0 | 0 | 0 | 0 |
| Joint (both) | S1 Instance-only | 750 | -- | -- | 0 | 0 | 0 | 52.0 | 0 | 0 | 25.0 | -- | -- |
| Joint (both) | S2 Fixed scope | 680 | 404 | -- | 15.6 | 3.4 | 1.4 | 48.6 | 0 | 0 | 8.0 | -- | -- |
| Joint (both) | S3 Fixed scope + verification | 590 | 291 | 202 | 15.6 | 0 | 1.4 | 52.0 | 0 | 0 | 8.0 | -- | -- |
| Joint (both) | S4 Unguarded LLM refinement | 115 | 114 | -- | 5.0 | 1.0 | 18.0 | 35.5 | 15.6 | 0 | 1.8 | 42 | 0 |
| Joint (both) | S5 ConVera verified refinement | 675 | 40 | 65 | 4.8 | 0.7 | 10.9 | 51.3 | 0.0 | 0 | 9.3 | 173 | a:192 / c:10 |

## Table 6.2b: annotation outcome vs semantic decision agreement (%, test)

| Population | Condition | Test n | B2 outcome | B2 decision | B2 outcome w/o decision | Final outcome | Final decision | Final both | Final outcome w/o decision |
|---|---|---|---|---|---|---|---|---|---|
| Governor (news) | S1 Instance-only | 26 | 3.8 | 92.3 | 0.0 | 3.8 | 92.3 | 3.8 | 0.0 |
| Governor (news) | S2 Fixed scope | 26 | 3.8 | 92.3 | 0.0 | 64.0 | 96.2 | 64.0 | 0.0 |
| Governor (news) | S3 Fixed scope + verification | 26 | 3.8 | 92.3 | 0.0 | 64.0 | 96.2 | 64.0 | 0.0 |
| Governor (news) | S4 Unguarded LLM refinement | 26 | 3.8 | 92.3 | 0.0 | 19.2 | 0.0 | 0.0 | 19.2 |
| Governor (news) | S5 ConVera verified refinement | 26 | 3.8 | 92.3 | 0.0 | 19.4 | 37.7 | 7.8 | 11.5 |
| Liberal (tables) | S1 Instance-only | 51 | 100.0 | 35.3 | 64.7 | 100.0 | 35.3 | 35.3 | 64.7 |
| Liberal (tables) | S2 Fixed scope | 51 | 100.0 | 35.3 | 64.7 | 93.4 | 57.9 | 51.3 | 42.1 |
| Liberal (tables) | S3 Fixed scope + verification | 51 | 100.0 | 35.3 | 64.7 | 100.0 | 35.3 | 35.3 | 64.7 |
| Liberal (tables) | S4 Unguarded LLM refinement | 51 | 100.0 | 35.3 | 64.7 | 100.0 | 17.8 | 17.8 | 82.2 |
| Liberal (tables) | S5 ConVera verified refinement | 51 | 100.0 | 35.3 | 64.7 | 100.0 | 35.3 | 35.3 | 64.7 |
| Joint (both) | S1 Instance-only | 77 | 67.5 | 54.5 | 42.9 | 67.5 | 54.5 | 24.7 | 42.9 |
| Joint (both) | S2 Fixed scope | 77 | 67.5 | 54.5 | 42.9 | 83.5 | 70.8 | 55.6 | 27.9 |
| Joint (both) | S3 Fixed scope + verification | 77 | 67.5 | 54.5 | 42.9 | 87.8 | 55.8 | 45.0 | 42.9 |
| Joint (both) | S4 Unguarded LLM refinement | 77 | 67.5 | 54.5 | 42.9 | 72.7 | 11.8 | 11.8 | 60.9 |
| Joint (both) | S5 ConVera verified refinement | 77 | 67.5 | 54.5 | 42.9 | 72.8 | 36.1 | 26.0 | 46.8 |

Seeds are review orders over one fixed derivation/test split: seed-bootstrap intervals describe variability across review orders, not population-level generalizability.
