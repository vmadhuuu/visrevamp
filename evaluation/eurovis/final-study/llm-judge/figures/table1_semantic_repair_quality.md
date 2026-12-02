# Table 1: Semantic repair quality

| Method | Repair precision | Error-correction recall | Final accuracy | Harmful changes | Coverage |
|---|---|---|---|---|---|
| **Text, all conventions** (n = 136) | | | | | |
| Existing annotations (B0) | — | — | 0.50 (60/121) [0.33, 0.65] | — | n/a |
| Convera automatic (B2) | 0.85 (35/41) [0.72, 1.00] | 0.57 (35/61) [0.41, 0.72] | 0.75 (91/121) [0.61, 0.86] | 4 | 0.58 (79/136) |
| **Text, noun conventions (matched)** (n = 129) | | | | | |
| Existing annotations (B0) | — | — | 0.51 (58/114) [0.33, 0.66] | — | n/a |
| Fixed-target convention (B1) | 0.61 (36/59) [0.42, 0.79] | 0.64 (36/56) [0.44, 0.82] | 0.74 (84/114) [0.58, 0.88] | 10 | 1.00 (129/129) |
| Convera automatic (B2) | 0.84 (32/38) [0.70, 1.00] | 0.57 (32/56) [0.40, 0.73] | 0.75 (86/114) [0.61, 0.87] | 4 | 0.59 (76/129) |
| **Tables, stratified sample (weighted)** (sample n = 91 of 257 cells) | | | | | |
| Existing annotations (B0) | — | — | 0.78 (194.7/250) [0.38, 0.94] | — | n/a |
| Convera automatic (B2) | 0.72 (39/54) [0.20, 1.00] | 0.71 (39/55.3) [0.21, 0.96] | 0.87 (218.7/250) [0.66, 0.98] | 15 | 0.93 (240/257) |

Semantic repair quality against LLM-judge references (one LLM annotator, blind to system outputs, baselines and benchmark labels; no human validation); not human or independent ground truth. Reference status: R1 text complete, R2 tables complete. Values: estimate (numerator/denominator) [95% convention-cluster bootstrap]. Undecidable references excluded. Tables weighted by inverse inclusion probability. Coverage counts affirmative decisions (keep, set entity, set NIL); for tables it is measured on all 257 cells.
