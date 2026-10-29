# WikidataTables 2024 R2 use and redistribution record

Status: operational research-use decision, not legal advice  
Checked: 2026-08-16

The [Zenodo record](https://zenodo.org/records/14207232) marks the dataset as open and says that it includes Wikidata data, directs users to the source for license details, and supplies an as-is/no-warranty notice. Its structured Rights/License field is blank. Wikidata states that structured data in its main, property, and lexeme namespaces are [CC0](https://www.wikidata.org/wiki/Wikidata:Licensing). The SemTab organizers describe the challenge datasets as openly available and explicitly direct offline systems to the [March 20, 2024 Wikidata dump](https://zenodo.org/records/12588085).

The resulting operational policy is:

| Use | Decision | Conditions |
|---|---|---|
| Internal non-commercial academic analysis of the downloaded benchmark | Permitted | Cite DOI `10.5281/zenodo.14207232`, retain creator/source notices and disclaimer, and use only within the research group/institutional environment |
| Internal preprocessing, hashing, component analysis and model-request preparation | Permitted | Same conditions; keep gold evaluator-only and retain provenance |
| Redistribution of the original R1/R2 archives or extracted tables | Not cleared | The record lacks an explicit package-wide license grant; link to Zenodo instead |
| Redistribution of artifacts containing raw cells, rows, table context or reconstructable benchmark subsets | Not cleared | Treat as benchmark-content derivatives and keep internal pending written organizer clarification |
| Redistribution of hashes, counts, aggregate overlap statistics, non-reconstructive component summaries and analysis code | Permitted | Do not include raw table text or gold QIDs; cite the dataset and clearly mark generated statistics |
| Redistribution of the future candidate index derived solely from the March 20 Wikidata dump | Permitted under CC0 | Preserve dump DOI/date/hash and CC0 notice; do not mix benchmark table text or R2 gold into the index |

Consequently, the internal pilot-context readiness file remains in `/private/tmp` and is represented in the repository only by its hash and validation counts. No benchmark archive, table, gold row, or raw request payload is added to the repository.

This resolves the internal-use question conservatively. Public redistribution of benchmark-content derivatives still requires an explicit organizer license statement or institutional legal approval.
