# Table 1: Semantic repair quality

| Method | Repair precision | Error-correction recall | Final accuracy | Harmful changes | Coverage |
|---|---|---|---|---|---|
| **Text, all conventions** (n = 136) | | | | | |
| Existing annotations (B0) | — | — | BLOCKED | — | n/a |
| Convera automatic (B2) | BLOCKED | BLOCKED | BLOCKED | BLOCKED | 0.58 (79/136) |
| **Text, noun conventions (matched)** (n = 129) | | | | | |
| Existing annotations (B0) | — | — | BLOCKED | — | n/a |
| Fixed-target convention (B1) | BLOCKED | BLOCKED | BLOCKED | BLOCKED | 1.00 (129/129) |
| Convera automatic (B2) | BLOCKED | BLOCKED | BLOCKED | BLOCKED | 0.59 (76/129) |
| **Tables, stratified sample (weighted)** (sample n = 91 of 257 cells) | | | | | |
| Existing annotations (B0) | — | — | BLOCKED | — | n/a |
| Convera automatic (B2) | BLOCKED | BLOCKED | BLOCKED | BLOCKED | 0.93 (240/257) |

Semantic repair quality against author-adjudicated references (one adjudicator, the first author, assisted by preliminary AI suggestions); not independent ground truth. Reference status: R1 text not started, R2 tables not started. Values: estimate (numerator/denominator) [95% convention-cluster bootstrap]. Undecidable references excluded. Tables weighted by inverse inclusion probability. Coverage counts affirmative decisions (keep, set entity, set NIL); for tables it is measured on all 257 cells.
