# Simulated comparison (PRELIMINARY: oracle reviewers, not humans)

## table: 24 held-out populations, 471 gold-labelled mentions, AI correct 321

### gold_intent · net (sum over populations; B = questions or mentions after the draft)

| method | B=0 | B=1 | B=2 | B=3 | B=5 | B=8 |
|---|---|---|---|---|---|---|
| dsv | 50.0 | 64.0 | 72.0 | 77.0 | 81.0 | 81.0 |
| largest_reach | 50.0 | 75.0 | 77.0 | 79.0 | 81.0 | 81.0 |
| uncertainty | 50.0 | 55.0 | 68.0 | 74.0 | 77.0 | 81.0 |
| diversity | 50.0 | 75.0 | 78.0 | 81.0 | 81.0 | 81.0 |
| random | 50.0 | 62.2 | 70.8 | 75.4 | 79.7 | 80.9 |
| dsv_noisy15 | 50.0 | 64.0 | 68.2 | 58.4 | 67.5 | 68.7 |
| oracle_best | 50.0 | 81.0 | 81.0 | 81.0 | 81.0 | 81.0 |
| mention_uncertainty | 50.0 | 60.0 | 71.0 | 81.0 | 97.0 | 117.0 |
| mention_random | 50.0 | 58.4 | 65.8 | 72.8 | 87.8 | 106.5 |
| mention_uncertainty_nodraft (B+1 mentions) | 0.0 | 36.0 | 51.0 | 64.0 | 75.0 | 93.0 |

### gold_intent · repairs (sum over populations; B = questions or mentions after the draft)

| method | B=0 | B=1 | B=2 | B=3 | B=5 | B=8 |
|---|---|---|---|---|---|---|
| dsv | 81.0 | 81.0 | 81.0 | 81.0 | 81.0 | 81.0 |
| largest_reach | 81.0 | 79.0 | 79.0 | 81.0 | 81.0 | 81.0 |
| uncertainty | 81.0 | 81.0 | 79.0 | 81.0 | 81.0 | 81.0 |
| diversity | 81.0 | 79.0 | 81.0 | 81.0 | 81.0 | 81.0 |
| random | 81.0 | 80.4 | 80.8 | 81.0 | 81.0 | 81.0 |
| dsv_noisy15 | 81.0 | 81.0 | 78.3 | 65.8 | 69.7 | 70.4 |
| oracle_best | 81.0 | 81.0 | 81.0 | 81.0 | 81.0 | 81.0 |
| mention_uncertainty | 81.0 | 88.0 | 95.0 | 102.0 | 111.0 | 121.0 |
| mention_random | 81.0 | 86.6 | 91.3 | 94.7 | 102.8 | 116.1 |
| mention_uncertainty_nodraft (B+1 mentions) | 0.0 | 36.0 | 51.0 | 64.0 | 75.0 | 93.0 |

### gold_intent · damage (sum over populations; B = questions or mentions after the draft)

| method | B=0 | B=1 | B=2 | B=3 | B=5 | B=8 |
|---|---|---|---|---|---|---|
| dsv | 31.0 | 17.0 | 9.0 | 4.0 | 0.0 | 0.0 |
| largest_reach | 31.0 | 4.0 | 2.0 | 2.0 | 0.0 | 0.0 |
| uncertainty | 31.0 | 26.0 | 11.0 | 7.0 | 4.0 | 0.0 |
| diversity | 31.0 | 4.0 | 3.0 | 0.0 | 0.0 | 0.0 |
| random | 31.0 | 18.2 | 10.0 | 5.6 | 1.3 | 0.1 |
| dsv_noisy15 | 31.0 | 17.0 | 10.1 | 7.4 | 2.2 | 1.7 |
| oracle_best | 31.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| mention_uncertainty | 31.0 | 28.0 | 24.0 | 21.0 | 14.0 | 4.0 |
| mention_random | 31.0 | 28.2 | 25.5 | 21.9 | 15.0 | 9.6 |
| mention_uncertainty_nodraft (B+1 mentions) | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |

### gold_intent · abstained (sum over populations; B = questions or mentions after the draft)

| method | B=0 | B=1 | B=2 | B=3 | B=5 | B=8 |
|---|---|---|---|---|---|---|
| dsv | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| largest_reach | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| uncertainty | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| diversity | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| random | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| dsv_noisy15 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| oracle_best | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| mention_uncertainty | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| mention_random | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| mention_uncertainty_nodraft (B+1 mentions) | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |

### gold_intent · inspected (sum over populations; B = questions or mentions after the draft)

| method | B=0 | B=1 | B=2 | B=3 | B=5 | B=8 |
|---|---|---|---|---|---|---|
| dsv | 0.0 | 114.0 | 219.0 | 322.0 | 456.0 | 537.0 |
| largest_reach | 0.0 | 206.0 | 368.0 | 456.0 | 518.0 | 536.0 |
| uncertainty | 0.0 | 79.0 | 241.0 | 344.0 | 488.0 | 567.0 |
| diversity | 0.0 | 200.0 | 327.0 | 416.0 | 520.0 | 539.0 |
| random | 0.0 | 120.8 | 232.6 | 338.0 | 461.2 | 549.2 |
| dsv_noisy15 | 0.0 | 114.0 | 219.0 | 317.0 | 488.3 | 589.2 |
| oracle_best | 0.0 | 123.0 | 246.0 | 333.0 | 445.0 | 517.0 |
| mention_uncertainty | 0.0 | 24.0 | 48.0 | 72.0 | 120.0 | 185.0 |
| mention_random | 0.0 | 24.0 | 48.0 | 72.0 | 120.0 | 185.0 |
| mention_uncertainty_nodraft (B+1 mentions) | 0.0 | 48.0 | 72.0 | 96.0 | 144.0 | 204.0 |

Paired differences in net repairs (gold_intent, table):

- B=1: dsv − largest_reach: mean -0.46 per population [95% CI -0.88, -0.08], wins/losses 1/8 of 24
- B=1: dsv − uncertainty: mean +0.38 per population [95% CI +0.00, +0.88], wins/losses 3/0 of 24
- B=1: dsv − diversity: mean -0.46 per population [95% CI -0.88, -0.08], wins/losses 1/8 of 24
- B=1: dsv − random: mean +0.08 per population [95% CI -0.17, +0.41], wins/losses 4/8 of 24
- B=1: dsv − mention_uncertainty: mean +0.17 per population [95% CI -0.33, +0.79], wins/losses 4/8 of 24
- B=3: dsv − largest_reach: mean -0.08 per population [95% CI -0.29, +0.17], wins/losses 1/4 of 24
- B=3: dsv − uncertainty: mean +0.12 per population [95% CI -0.08, +0.33], wins/losses 3/1 of 24
- B=3: dsv − diversity: mean -0.17 per population [95% CI -0.33, -0.04], wins/losses 0/4 of 24
- B=3: dsv − random: mean +0.07 per population [95% CI -0.06, +0.20], wins/losses 8/2 of 24
- B=3: dsv − mention_uncertainty: mean -0.17 per population [95% CI -0.92, +0.62], wins/losses 6/9 of 24
- B=8: dsv − largest_reach: mean +0.00 per population [95% CI +0.00, +0.00], wins/losses 0/0 of 24
- B=8: dsv − uncertainty: mean +0.00 per population [95% CI +0.00, +0.00], wins/losses 0/0 of 24
- B=8: dsv − diversity: mean +0.00 per population [95% CI +0.00, +0.00], wins/losses 0/0 of 24
- B=8: dsv − random: mean +0.00 per population [95% CI +0.00, +0.01], wins/losses 1/0 of 24
- B=8: dsv − mention_uncertainty: mean -1.50 per population [95% CI -2.46, -0.62], wins/losses 1/12 of 24

### ai_majority · net (sum over populations; B = questions or mentions after the draft)

| method | B=0 | B=1 | B=2 | B=3 | B=5 | B=8 |
|---|---|---|---|---|---|---|
| dsv | -20.0 | 0.0 | 4.0 | 9.0 | 14.0 | 14.0 |
| largest_reach | -20.0 | 12.0 | 12.0 | 14.0 | 14.0 | 14.0 |
| uncertainty | -20.0 | -12.0 | 6.0 | 9.0 | 12.0 | 14.0 |
| diversity | -20.0 | 12.0 | 13.0 | 14.0 | 14.0 | 14.0 |
| random | -20.0 | -3.0 | 6.2 | 9.7 | 13.2 | 14.0 |
| dsv_noisy15 | -20.0 | 0.0 | 2.5 | 3.3 | 9.3 | 10.0 |
| oracle_best | -20.0 | 14.0 | 14.0 | 14.0 | 14.0 | 14.0 |
| mention_uncertainty | -20.0 | -3.0 | 15.0 | 31.0 | 56.0 | 83.0 |
| mention_random | -20.0 | -8.1 | 3.8 | 14.0 | 36.0 | 66.5 |

### ai_majority · repairs (sum over populations; B = questions or mentions after the draft)

| method | B=0 | B=1 | B=2 | B=3 | B=5 | B=8 |
|---|---|---|---|---|---|---|
| dsv | 14.0 | 14.0 | 14.0 | 14.0 | 14.0 | 14.0 |
| largest_reach | 14.0 | 13.0 | 13.0 | 14.0 | 14.0 | 14.0 |
| uncertainty | 14.0 | 14.0 | 14.0 | 14.0 | 14.0 | 14.0 |
| diversity | 14.0 | 13.0 | 14.0 | 14.0 | 14.0 | 14.0 |
| random | 14.0 | 14.0 | 13.8 | 14.0 | 14.0 | 14.0 |
| dsv_noisy15 | 14.0 | 14.0 | 13.7 | 12.8 | 12.0 | 12.4 |
| oracle_best | 14.0 | 14.0 | 14.0 | 14.0 | 14.0 | 14.0 |
| mention_uncertainty | 14.0 | 26.0 | 39.0 | 52.0 | 69.0 | 87.0 |
| mention_random | 14.0 | 23.2 | 32.0 | 39.5 | 55.9 | 79.8 |

### ai_majority · damage (sum over populations; B = questions or mentions after the draft)

| method | B=0 | B=1 | B=2 | B=3 | B=5 | B=8 |
|---|---|---|---|---|---|---|
| dsv | 34.0 | 14.0 | 10.0 | 5.0 | 0.0 | 0.0 |
| largest_reach | 34.0 | 1.0 | 1.0 | 0.0 | 0.0 | 0.0 |
| uncertainty | 34.0 | 26.0 | 8.0 | 5.0 | 2.0 | 0.0 |
| diversity | 34.0 | 1.0 | 1.0 | 0.0 | 0.0 | 0.0 |
| random | 34.0 | 17.0 | 7.6 | 4.3 | 0.8 | 0.0 |
| dsv_noisy15 | 34.0 | 14.0 | 11.2 | 9.5 | 2.7 | 2.4 |
| oracle_best | 34.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| mention_uncertainty | 34.0 | 29.0 | 24.0 | 21.0 | 13.0 | 4.0 |
| mention_random | 34.0 | 31.3 | 28.2 | 25.5 | 19.9 | 13.3 |

### ai_majority · abstained (sum over populations; B = questions or mentions after the draft)

| method | B=0 | B=1 | B=2 | B=3 | B=5 | B=8 |
|---|---|---|---|---|---|---|
| dsv | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| largest_reach | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| uncertainty | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| diversity | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| random | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| dsv_noisy15 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| oracle_best | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| mention_uncertainty | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| mention_random | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |

### ai_majority · inspected (sum over populations; B = questions or mentions after the draft)

| method | B=0 | B=1 | B=2 | B=3 | B=5 | B=8 |
|---|---|---|---|---|---|---|
| dsv | 0.0 | 60.0 | 121.0 | 169.0 | 224.0 | 244.0 |
| largest_reach | 0.0 | 119.0 | 215.0 | 239.0 | 251.0 | 252.0 |
| uncertainty | 0.0 | 50.0 | 118.0 | 182.0 | 243.0 | 266.0 |
| diversity | 0.0 | 113.0 | 179.0 | 217.0 | 248.0 | 251.0 |
| random | 0.0 | 65.3 | 135.9 | 188.2 | 248.8 | 264.3 |
| dsv_noisy15 | 0.0 | 60.0 | 121.0 | 167.3 | 241.6 | 274.3 |
| oracle_best | 0.0 | 70.0 | 136.0 | 180.0 | 229.0 | 237.0 |
| mention_uncertainty | 0.0 | 24.0 | 48.0 | 72.0 | 120.0 | 185.0 |
| mention_random | 0.0 | 24.0 | 48.0 | 72.0 | 120.0 | 185.0 |

Paired differences in net repairs (ai_majority, table):

- B=1: dsv − largest_reach: mean -0.50 per population [95% CI -0.83, -0.21], wins/losses 0/8 of 24
- B=1: dsv − uncertainty: mean +0.50 per population [95% CI +0.04, +1.08], wins/losses 4/0 of 24
- B=1: dsv − diversity: mean -0.50 per population [95% CI -0.83, -0.21], wins/losses 0/8 of 24
- B=1: dsv − random: mean +0.13 per population [95% CI -0.12, +0.43], wins/losses 5/6 of 24
- B=1: dsv − mention_uncertainty: mean +0.12 per population [95% CI -0.42, +0.79], wins/losses 5/11 of 24
- B=3: dsv − largest_reach: mean -0.21 per population [95% CI -0.38, -0.04], wins/losses 0/5 of 24
- B=3: dsv − uncertainty: mean +0.00 per population [95% CI -0.12, +0.12], wins/losses 1/1 of 24
- B=3: dsv − diversity: mean -0.21 per population [95% CI -0.38, -0.04], wins/losses 0/5 of 24
- B=3: dsv − random: mean -0.03 per population [95% CI -0.16, +0.10], wins/losses 4/3 of 24
- B=3: dsv − mention_uncertainty: mean -0.92 per population [95% CI -1.67, -0.08], wins/losses 3/13 of 24
- B=8: dsv − largest_reach: mean +0.00 per population [95% CI +0.00, +0.00], wins/losses 0/0 of 24
- B=8: dsv − uncertainty: mean +0.00 per population [95% CI +0.00, +0.00], wins/losses 0/0 of 24
- B=8: dsv − diversity: mean +0.00 per population [95% CI +0.00, +0.00], wins/losses 0/0 of 24
- B=8: dsv − random: mean +0.00 per population [95% CI +0.00, +0.00], wins/losses 0/0 of 24
- B=8: dsv − mention_uncertainty: mean -2.88 per population [95% CI -4.17, -1.62], wins/losses 1/16 of 24

## text: 8 held-out populations, 44 gold-labelled mentions, AI correct 32

### gold_intent · net (sum over populations; B = questions or mentions after the draft)

| method | B=0 | B=1 | B=2 | B=3 | B=5 | B=8 |
|---|---|---|---|---|---|---|
| dsv | 7.0 | 8.0 | 10.0 | 11.0 | 11.0 | 11.0 |
| largest_reach | 7.0 | 9.0 | 10.0 | 10.0 | 11.0 | 11.0 |
| uncertainty | 7.0 | 7.0 | 7.0 | 8.0 | 10.0 | 11.0 |
| diversity | 7.0 | 9.0 | 9.0 | 11.0 | 11.0 | 11.0 |
| random | 7.0 | 8.2 | 9.4 | 10.4 | 11.0 | 11.0 |
| dsv_noisy15 | 7.0 | 8.0 | 9.5 | 8.8 | 8.9 | 8.9 |
| oracle_best | 7.0 | 11.0 | 11.0 | 11.0 | 11.0 | 11.0 |
| mention_uncertainty | 7.0 | 7.0 | 8.0 | 10.0 | 12.0 | 12.0 |
| mention_random | 7.0 | 8.0 | 8.8 | 10.4 | 11.8 | 12.0 |
| mention_uncertainty_nodraft (B+1 mentions) | 0.0 | 9.0 | 10.0 | 12.0 | 12.0 | 12.0 |

### gold_intent · repairs (sum over populations; B = questions or mentions after the draft)

| method | B=0 | B=1 | B=2 | B=3 | B=5 | B=8 |
|---|---|---|---|---|---|---|
| dsv | 11.0 | 11.0 | 11.0 | 11.0 | 11.0 | 11.0 |
| largest_reach | 11.0 | 11.0 | 11.0 | 11.0 | 11.0 | 11.0 |
| uncertainty | 11.0 | 11.0 | 11.0 | 11.0 | 11.0 | 11.0 |
| diversity | 11.0 | 11.0 | 11.0 | 11.0 | 11.0 | 11.0 |
| random | 11.0 | 11.0 | 11.0 | 11.0 | 11.0 | 11.0 |
| dsv_noisy15 | 11.0 | 11.0 | 10.7 | 9.9 | 9.5 | 9.5 |
| oracle_best | 11.0 | 11.0 | 11.0 | 11.0 | 11.0 | 11.0 |
| mention_uncertainty | 11.0 | 11.0 | 11.0 | 11.0 | 12.0 | 12.0 |
| mention_random | 11.0 | 11.0 | 11.2 | 11.4 | 11.8 | 12.0 |
| mention_uncertainty_nodraft (B+1 mentions) | 0.0 | 9.0 | 10.0 | 12.0 | 12.0 | 12.0 |

### gold_intent · damage (sum over populations; B = questions or mentions after the draft)

| method | B=0 | B=1 | B=2 | B=3 | B=5 | B=8 |
|---|---|---|---|---|---|---|
| dsv | 4.0 | 3.0 | 1.0 | 0.0 | 0.0 | 0.0 |
| largest_reach | 4.0 | 2.0 | 1.0 | 1.0 | 0.0 | 0.0 |
| uncertainty | 4.0 | 4.0 | 4.0 | 3.0 | 1.0 | 0.0 |
| diversity | 4.0 | 2.0 | 2.0 | 0.0 | 0.0 | 0.0 |
| random | 4.0 | 2.8 | 1.6 | 0.6 | 0.0 | 0.0 |
| dsv_noisy15 | 4.0 | 3.0 | 1.2 | 1.1 | 0.6 | 0.6 |
| oracle_best | 4.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| mention_uncertainty | 4.0 | 4.0 | 3.0 | 1.0 | 0.0 | 0.0 |
| mention_random | 4.0 | 3.0 | 2.4 | 1.0 | 0.0 | 0.0 |
| mention_uncertainty_nodraft (B+1 mentions) | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |

### gold_intent · abstained (sum over populations; B = questions or mentions after the draft)

| method | B=0 | B=1 | B=2 | B=3 | B=5 | B=8 |
|---|---|---|---|---|---|---|
| dsv | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| largest_reach | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| uncertainty | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| diversity | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| random | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| dsv_noisy15 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| oracle_best | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| mention_uncertainty | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| mention_random | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| mention_uncertainty_nodraft (B+1 mentions) | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |

### gold_intent · inspected (sum over populations; B = questions or mentions after the draft)

| method | B=0 | B=1 | B=2 | B=3 | B=5 | B=8 |
|---|---|---|---|---|---|---|
| dsv | 0.0 | 9.0 | 20.0 | 29.0 | 39.0 | 41.0 |
| largest_reach | 0.0 | 14.0 | 26.0 | 34.0 | 42.0 | 45.0 |
| uncertainty | 0.0 | 8.0 | 20.0 | 30.0 | 43.0 | 51.0 |
| diversity | 0.0 | 14.0 | 24.0 | 31.0 | 40.0 | 45.0 |
| random | 0.0 | 10.9 | 20.9 | 28.5 | 40.2 | 46.2 |
| dsv_noisy15 | 0.0 | 9.0 | 20.0 | 29.0 | 41.9 | 47.4 |
| oracle_best | 0.0 | 10.0 | 20.0 | 28.0 | 38.0 | 38.0 |
| mention_uncertainty | 0.0 | 8.0 | 16.0 | 24.0 | 37.0 | 42.0 |
| mention_random | 0.0 | 8.0 | 16.0 | 24.0 | 37.0 | 42.0 |
| mention_uncertainty_nodraft (B+1 mentions) | 0.0 | 16.0 | 24.0 | 32.0 | 40.0 | 43.0 |

Paired differences in net repairs (gold_intent, text):

- B=1: dsv − largest_reach: mean -0.12 per population [95% CI -0.75, +0.38], wins/losses 1/1 of 8
- B=1: dsv − uncertainty: mean +0.12 per population [95% CI +0.00, +0.38], wins/losses 1/0 of 8
- B=1: dsv − diversity: mean -0.12 per population [95% CI -0.75, +0.38], wins/losses 1/1 of 8
- B=1: dsv − random: mean -0.03 per population [95% CI -0.43, +0.36], wins/losses 1/2 of 8
- B=1: dsv − mention_uncertainty: mean +0.12 per population [95% CI +0.00, +0.38], wins/losses 1/0 of 8
- B=3: dsv − largest_reach: mean +0.12 per population [95% CI +0.00, +0.38], wins/losses 1/0 of 8
- B=3: dsv − uncertainty: mean +0.38 per population [95% CI +0.12, +0.75], wins/losses 3/0 of 8
- B=3: dsv − diversity: mean +0.00 per population [95% CI +0.00, +0.00], wins/losses 0/0 of 8
- B=3: dsv − random: mean +0.07 per population [95% CI +0.01, +0.15], wins/losses 3/0 of 8
- B=3: dsv − mention_uncertainty: mean +0.12 per population [95% CI +0.00, +0.38], wins/losses 1/0 of 8
- B=8: dsv − largest_reach: mean +0.00 per population [95% CI +0.00, +0.00], wins/losses 0/0 of 8
- B=8: dsv − uncertainty: mean +0.00 per population [95% CI +0.00, +0.00], wins/losses 0/0 of 8
- B=8: dsv − diversity: mean +0.00 per population [95% CI +0.00, +0.00], wins/losses 0/0 of 8
- B=8: dsv − random: mean +0.00 per population [95% CI +0.00, +0.00], wins/losses 0/0 of 8
- B=8: dsv − mention_uncertainty: mean -0.12 per population [95% CI -0.38, +0.00], wins/losses 0/1 of 8

### ai_majority · net (sum over populations; B = questions or mentions after the draft)

| method | B=0 | B=1 | B=2 | B=3 | B=5 | B=8 |
|---|---|---|---|---|---|---|
| dsv | 0.0 | 1.0 | 5.0 | 5.0 | 6.0 | 6.0 |
| largest_reach | 0.0 | 4.0 | 4.0 | 4.0 | 5.0 | 6.0 |
| uncertainty | 0.0 | 1.0 | 3.0 | 4.0 | 5.0 | 6.0 |
| diversity | 0.0 | 4.0 | 4.0 | 5.0 | 5.0 | 6.0 |
| random | 0.0 | 3.3 | 4.9 | 5.2 | 5.7 | 6.0 |
| dsv_noisy15 | 0.0 | 1.0 | 4.5 | 3.3 | 4.3 | 4.0 |
| oracle_best | 0.0 | 6.0 | 6.0 | 6.0 | 6.0 | 6.0 |
| mention_uncertainty | 0.0 | 2.0 | 3.0 | 7.0 | 12.0 | 12.0 |
| mention_random | 0.0 | 2.6 | 5.2 | 8.0 | 11.8 | 12.0 |

### ai_majority · repairs (sum over populations; B = questions or mentions after the draft)

| method | B=0 | B=1 | B=2 | B=3 | B=5 | B=8 |
|---|---|---|---|---|---|---|
| dsv | 6.0 | 6.0 | 6.0 | 6.0 | 6.0 | 6.0 |
| largest_reach | 6.0 | 5.0 | 5.0 | 5.0 | 6.0 | 6.0 |
| uncertainty | 6.0 | 6.0 | 6.0 | 5.0 | 6.0 | 6.0 |
| diversity | 6.0 | 5.0 | 5.0 | 6.0 | 6.0 | 6.0 |
| random | 6.0 | 5.8 | 5.9 | 5.9 | 6.0 | 6.0 |
| dsv_noisy15 | 6.0 | 6.0 | 5.9 | 5.0 | 5.1 | 4.7 |
| oracle_best | 6.0 | 6.0 | 6.0 | 6.0 | 6.0 | 6.0 |
| mention_uncertainty | 6.0 | 8.0 | 9.0 | 10.0 | 12.0 | 12.0 |
| mention_random | 6.0 | 7.2 | 8.6 | 9.8 | 11.8 | 12.0 |

### ai_majority · damage (sum over populations; B = questions or mentions after the draft)

| method | B=0 | B=1 | B=2 | B=3 | B=5 | B=8 |
|---|---|---|---|---|---|---|
| dsv | 6.0 | 5.0 | 1.0 | 1.0 | 0.0 | 0.0 |
| largest_reach | 6.0 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |
| uncertainty | 6.0 | 5.0 | 3.0 | 1.0 | 1.0 | 0.0 |
| diversity | 6.0 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |
| random | 6.0 | 2.5 | 1.0 | 0.7 | 0.3 | 0.0 |
| dsv_noisy15 | 6.0 | 5.0 | 1.4 | 1.7 | 0.8 | 0.7 |
| oracle_best | 6.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| mention_uncertainty | 6.0 | 6.0 | 6.0 | 3.0 | 0.0 | 0.0 |
| mention_random | 6.0 | 4.6 | 3.4 | 1.8 | 0.0 | 0.0 |

### ai_majority · abstained (sum over populations; B = questions or mentions after the draft)

| method | B=0 | B=1 | B=2 | B=3 | B=5 | B=8 |
|---|---|---|---|---|---|---|
| dsv | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| largest_reach | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| uncertainty | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| diversity | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| random | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| dsv_noisy15 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| oracle_best | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| mention_uncertainty | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| mention_random | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |

### ai_majority · inspected (sum over populations; B = questions or mentions after the draft)

| method | B=0 | B=1 | B=2 | B=3 | B=5 | B=8 |
|---|---|---|---|---|---|---|
| dsv | 0.0 | 10.0 | 20.0 | 34.0 | 42.0 | 47.0 |
| largest_reach | 0.0 | 19.0 | 32.0 | 39.0 | 44.0 | 46.0 |
| uncertainty | 0.0 | 10.0 | 24.0 | 35.0 | 47.0 | 51.0 |
| diversity | 0.0 | 19.0 | 30.0 | 37.0 | 43.0 | 45.0 |
| random | 0.0 | 10.9 | 22.6 | 34.1 | 42.8 | 45.3 |
| dsv_noisy15 | 0.0 | 10.0 | 20.0 | 33.8 | 46.2 | 52.6 |
| oracle_best | 0.0 | 10.0 | 20.0 | 31.0 | 39.0 | 43.0 |
| mention_uncertainty | 0.0 | 8.0 | 16.0 | 24.0 | 37.0 | 42.0 |
| mention_random | 0.0 | 8.0 | 16.0 | 24.0 | 37.0 | 42.0 |

Paired differences in net repairs (ai_majority, text):

- B=1: dsv − largest_reach: mean -0.38 per population [95% CI -0.75, +0.00], wins/losses 0/3 of 8
- B=1: dsv − uncertainty: mean +0.00 per population [95% CI +0.00, +0.00], wins/losses 0/0 of 8
- B=1: dsv − diversity: mean -0.38 per population [95% CI -0.75, +0.00], wins/losses 0/3 of 8
- B=1: dsv − random: mean -0.29 per population [95% CI -0.61, -0.05], wins/losses 0/4 of 8
- B=1: dsv − mention_uncertainty: mean -0.12 per population [95% CI -0.38, +0.00], wins/losses 0/1 of 8
- B=3: dsv − largest_reach: mean +0.12 per population [95% CI +0.00, +0.38], wins/losses 1/0 of 8
- B=3: dsv − uncertainty: mean +0.12 per population [95% CI +0.00, +0.38], wins/losses 1/0 of 8
- B=3: dsv − diversity: mean +0.00 per population [95% CI +0.00, +0.00], wins/losses 0/0 of 8
- B=3: dsv − random: mean -0.03 per population [95% CI -0.11, +0.04], wins/losses 1/1 of 8
- B=3: dsv − mention_uncertainty: mean -0.25 per population [95% CI -0.75, +0.25], wins/losses 1/3 of 8
- B=8: dsv − largest_reach: mean +0.00 per population [95% CI +0.00, +0.00], wins/losses 0/0 of 8
- B=8: dsv − uncertainty: mean +0.00 per population [95% CI +0.00, +0.00], wins/losses 0/0 of 8
- B=8: dsv − diversity: mean +0.00 per population [95% CI +0.00, +0.00], wins/losses 0/0 of 8
- B=8: dsv − random: mean +0.00 per population [95% CI +0.00, +0.00], wins/losses 0/0 of 8
- B=8: dsv − mention_uncertainty: mean -0.75 per population [95% CI -1.50, -0.12], wins/losses 0/3 of 8

## Ranking audit (first question pool, gold-intent draft)

- pools: 24; median pool size 5.0
- Spearman(score, |affected|): median -0.38
- Spearman(score, balance): median nan
- top question is also the largest-reach question: 0/24
- top question is the most balanced split: 24/24

## Questions asked by dsv (gold_intent)

- asked 123: {'exception': 79, 'scope': 44}; answered with an amendment 23
- amendments that restore the AI's current links (exceptions): 17, of which the AI's links in the group were coherent (≥80% one link): 17
- questions whose simulated answer kept the draft unchanged (no information gained for the plan): 100

## Questions asked by dsv (ai_majority)

- asked 115: {'exception': 70, 'scope': 45}; answered with an amendment 25
- amendments that restore the AI's current links (exceptions): 19, of which the AI's links in the group were coherent (≥80% one link): 19
- questions whose simulated answer kept the draft unchanged (no information gained for the plan): 90

