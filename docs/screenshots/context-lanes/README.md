# Context Lanes and Source-Row Substitution capture

Viewport: 1366 × 768. Captured from the normal local runtime against the isolated visual-check database; no repair was saved or applied.

BioDivTab region `biodivtab:region:2e3d0a937b9a:da19ea412737c9` contains 52 actual Actinobacteria cells in two source tables: 26 under genuine `phylum` and 26 under genuine `class` headers. The first selected `phylum` cell is currently linked to Wikidata Q25326 (Mollusca, “phylum of animals”). The local KG search returns Wikidata Q130914 (Actinobacteria, “phylum of bacteria”). These names and descriptions come from stored URI-resolved records.

Screenshots show discovery, entity inspection, initial correction, a second supporting example, linked inspection of the `class` lane, an explicit `phylum` scope, and projected source-level consequences. The machine proposes 21 changes after the seed, 44 after the second support (+23), and 26 after the scope (-18). The remaining 26 cells are outside this proposal. No cell is authorized in these captures. These counts are runtime proposals for this exact state, not accuracy measurements.

The MAmmoTab capture demonstrates mixed provenance: genuine source-backed headers appear where row-index, width, and cell-value alignment verifies them; the selected target header in table `MO9L1ZN7` is explicitly unavailable. Another case in the same task, table `0AFIQG32`, has 11 original headers verified against the original DuckDB source with equal-cell fraction 1.0. This is UI enrichment only; the published headerless SemTab evaluation condition remains unchanged.

Reproduce with `node scripts/capture-context-lanes.mjs` and `node scripts/capture-mammo-headers.mjs` while the local API runs at port 8002 and Vite at port 5177.
