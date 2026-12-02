**References: AI-generated under the stated reference policies (blind Claude annotators, a different model family from \sys's), not validated by a human; results are agreement with these references.**

## Table 6.2: outcomes (per population and joint)

| Population | Condition | Counterexamples | Generalizing changes accepted | Verification judgments | Beneficial | Harmful | Lateral | Preserved | Applicability-only | Unresolved | Unchanged (wrong) | Failed previews | Rejected (clause) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Governor (news) | S1 Instance-only | 725 | -- | -- | 0 | 0 | 0 | 1.0 | 0 | 0 | 25.0 | -- | -- |
| Governor (news) | S2 Fixed scope | 575 | 284 | -- | 15.6 | 0 | 1.4 | 1.0 | 0 | 0 | 8.0 | -- | -- |
| Governor (news) | S3 Fixed scope + verification | 575 | 284 | 150 | 15.6 | 0 | 1.4 | 1.0 | 0 | 0 | 8.0 | -- | -- |
| Governor (news) | S4 Unguarded LLM refinement | 93 | 71 | -- | 23.1 | 0.6 | 0.1 | 0.4 | 0 | 0 | 1.8 | 42 | 0 |
| Governor (news) | S5 ConVera verified refinement | 645 | 41 | 70 | 15.0 | 0.6 | 0.1 | 0.4 | 0 | 0 | 9.9 | 175 | a:193 / c:10 |
| Liberal (tables) | S1 Instance-only | 25 | -- | -- | 0 | 0 | 0 | 51.0 | 0 | 0 | 0 | -- | -- |
| Liberal (tables) | S2 Fixed scope | 105 | 120 | -- | 0 | 3.4 | 0 | 47.6 | 0 | 0 | 0 | -- | -- |
| Liberal (tables) | S3 Fixed scope + verification | 15 | 7 | 52 | 0 | 0 | 0 | 51.0 | 0 | 0 | 0 | -- | -- |
| Liberal (tables) | S4 Unguarded LLM refinement | 25 | 44 | -- | 0 | 1.1 | 0 | 34.7 | 15.2 | 0 | 0 | 1 | 0 |
| Liberal (tables) | S5 ConVera verified refinement | 25 | 0 | 0 | 0 | 0 | 0 | 51.0 | 0 | 0 | 0 | 0 | 0 |
| Joint (both) | S1 Instance-only | 750 | -- | -- | 0 | 0 | 0 | 52.0 | 0 | 0 | 25.0 | -- | -- |
| Joint (both) | S2 Fixed scope | 680 | 404 | -- | 15.6 | 3.4 | 1.4 | 48.6 | 0 | 0 | 8.0 | -- | -- |
| Joint (both) | S3 Fixed scope + verification | 590 | 291 | 202 | 15.6 | 0 | 1.4 | 52.0 | 0 | 0 | 8.0 | -- | -- |
| Joint (both) | S4 Unguarded LLM refinement | 118 | 115 | -- | 23.1 | 1.7 | 0.1 | 35.1 | 15.2 | 0 | 1.8 | 43 | 0 |
| Joint (both) | S5 ConVera verified refinement | 670 | 41 | 70 | 15.0 | 0.6 | 0.1 | 51.4 | 0 | 0 | 9.9 | 175 | a:193 / c:10 |

## Table 6.2b: annotation outcome vs semantic decision agreement (%, test)

| Population | Condition | Test n | B2 outcome | B2 decision | B2 outcome w/o decision | Final outcome | Final decision | Final both | Final outcome w/o decision |
|---|---|---|---|---|---|---|---|---|---|
| Governor (news) | S1 Instance-only | 26 | 3.8 | 92.3 | 0.0 | 3.8 | 92.3 | 3.8 | 0.0 |
| Governor (news) | S2 Fixed scope | 26 | 3.8 | 92.3 | 0.0 | 64.0 | 96.2 | 64.0 | 0.0 |
| Governor (news) | S3 Fixed scope + verification | 26 | 3.8 | 92.3 | 0.0 | 64.0 | 96.2 | 64.0 | 0.0 |
| Governor (news) | S4 Unguarded LLM refinement | 26 | 3.8 | 92.3 | 0.0 | 90.5 | 96.8 | 90.3 | 0.2 |
| Governor (news) | S5 ConVera verified refinement | 26 | 3.8 | 92.3 | 0.0 | 59.4 | 94.9 | 59.1 | 0.3 |
| Liberal (tables) | S1 Instance-only | 51 | 100.0 | 35.3 | 64.7 | 100.0 | 35.3 | 35.3 | 64.7 |
| Liberal (tables) | S2 Fixed scope | 51 | 100.0 | 35.3 | 64.7 | 93.4 | 57.9 | 51.3 | 42.1 |
| Liberal (tables) | S3 Fixed scope + verification | 51 | 100.0 | 35.3 | 64.7 | 100.0 | 35.3 | 35.3 | 64.7 |
| Liberal (tables) | S4 Unguarded LLM refinement | 51 | 100.0 | 35.3 | 64.7 | 97.8 | 27.8 | 25.6 | 72.2 |
| Liberal (tables) | S5 ConVera verified refinement | 51 | 100.0 | 35.3 | 64.7 | 100.0 | 35.3 | 35.3 | 64.7 |
| Joint (both) | S1 Instance-only | 77 | 67.5 | 54.5 | 42.9 | 67.5 | 54.5 | 24.7 | 42.9 |
| Joint (both) | S2 Fixed scope | 77 | 67.5 | 54.5 | 42.9 | 83.5 | 70.8 | 55.6 | 27.9 |
| Joint (both) | S3 Fixed scope + verification | 77 | 67.5 | 54.5 | 42.9 | 87.8 | 55.8 | 45.0 | 42.9 |
| Joint (both) | S4 Unguarded LLM refinement | 77 | 67.5 | 54.5 | 42.9 | 95.3 | 51.1 | 47.4 | 47.9 |
| Joint (both) | S5 ConVera verified refinement | 77 | 67.5 | 54.5 | 42.9 | 86.3 | 55.4 | 43.3 | 43.0 |

Seeds are review orders over one fixed derivation/test split: seed-bootstrap intervals describe variability across review orders, not population-level generalizability.
