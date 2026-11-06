# Factual (A) vs intent-governed (B) errors in the held-out populations

162 AI links not in gold, of 515 gold-labelled mentions.

| class | mentions | retrievable by context search |
|---|---|---|
| A:candidates | 34 | 34 |
| A:missing | 34 | 0 |
| A:retrievable | 6 | 6 |
| B:event | 46 | 0 |
| B:metonymy | 6 | 4 |
| B:role | 1 | 1 |
| B:season | 32 | 32 |
| B:subteam | 2 | 0 |
| noise | 1 | 0 |

| population | medium | errors | classes |
|---|---|---|---|
| eval-table-athletics | table | 26 | B:event 26 |
| eval-table-cycling | table | 24 | B:event 20, A:missing 4 |
| eval-table-armagh | table | 16 | A:candidates 15, A:missing 1 |
| eval-table-minnesota | table | 13 | B:season 8, A:missing 3, B:subteam 2 |
| eval-table-chicago | table | 10 | B:season 10 |
| eval-table-texas | table | 9 | B:season 7, B:metonymy 2 |
| eval-table-sinclair | table | 9 | A:missing 9 |
| eval-table-pakistan | table | 4 | A:candidates 4 |
| eval-table-buckingham | table | 4 | A:missing 4 |
| eval-table-cincinnati | table | 4 | B:season 3, A:missing 1 |
| eval-table-bolton | table | 4 | A:missing 3, A:candidates 1 |
| eval-table-lincoln | table | 3 | A:retrievable 2, A:missing 1 |
| eval-table-fargo | table | 3 | B:season 2, A:retrievable 1 |
| eval-table-johnson | table | 3 | A:missing 3 |
| eval-table-j2-league | table | 3 | B:season 2, A:candidates 1 |
| eval-table-richmond | table | 3 | A:missing 3 |
| eval-reddit-el-brazil | text | 3 | B:metonymy 3 |
| eval-table-united-states | table | 2 | A:missing 1, A:candidates 1 |
| eval-table-victoria | table | 2 | A:missing 1, A:retrievable 1 |
| eval-table-george-w-bush | table | 2 | A:candidates 2 |
| eval-table-julianne-moore | table | 2 | A:candidates 2 |
| eval-table-winchester | table | 2 | A:retrievable 2 |
| eval-reddit-el-black-panther | text | 2 | A:candidates 2 |
| eval-reddit-el-spoilers | text | 2 | A:candidates 1, noise 1 |
| eval-reddit-el-pope | text | 2 | B:role 1, A:candidates 1 |
| eval-table-paris | table | 1 | A:candidates 1 |
| eval-table-newark | table | 1 | A:candidates 1 |
| eval-reddit-el-judge | text | 1 | A:candidates 1 |
| eval-reddit-el-house | text | 1 | A:candidates 1 |
| eval-reddit-el-mexico | text | 1 | B:metonymy 1 |

Club-like cells whose gold is a season vs a club, per population (MLB division tables link seasons throughout; the J2 League cells show the reverse, league over season, in another kind of table):

- eval-table-chicago: gold season 10, gold club 0
- eval-table-cincinnati: gold season 3, gold club 0
- eval-table-minnesota: gold season 8, gold club 0
- eval-table-texas: gold season 7, gold club 0
