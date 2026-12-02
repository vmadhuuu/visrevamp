"""Final evaluation: the Mewsli-9 Governor population as one review case (evaluation/eurovis/final-eval/protocol.json).

Population (predeclared): every author-linked Mewsli-9 English mention whose normalized surface is "governor" (81 mentions,
61 articles), from the article-only bundle `backend/data/external/mewsli9-governor/` (text_dataset_bundle.py --docids, the
same dump, cleaner and alignment as the 3000-article subset) and its local ReFinED links (link_text_dataset.py --offline).
The text builder (build_text_dataset_fixtures.py, unchanged) emits it into a scratch directory; it is installed as
`mewsli9-en-governor-eval` beside, never over, the development fixture `mewsli9-en-governor`. Gold (Mewsli links) is
withheld exactly as the builder withholds it.

    cd backend && .venv/bin/python -I scripts/eurovis/final_eval/build_governor_case.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(BACKEND), str(BACKEND / "scripts")]

import build_text_dataset_fixtures as text_builder  # noqa: E402

CASE_ID = "mewsli9-en-governor-eval"
BUNDLE = BACKEND / "data" / "external" / "mewsli9-governor"
EVAL = BACKEND.parent / "evaluation" / "eurovis" / "final-eval"


def main() -> None:
    scratch = Path(tempfile.mkdtemp(prefix="final-eval-governor-"))
    (scratch / "fixtures" / "datasets").mkdir(parents=True)
    fixtures, gold = text_builder.OUT, text_builder.GOLD
    text_builder.OUT, text_builder.GOLD = scratch / "fixtures", scratch / "gold"
    meta, items, inputs = text_builder.load_bundle(BUNDLE)
    emitted = text_builder.emit(meta, items, inputs, limit=10_000)
    text_builder.OUT, text_builder.GOLD = fixtures, gold
    if "mewsli9-en-governor" not in emitted:
        raise SystemExit("the builder did not emit the governor population")
    case = json.loads((scratch / "fixtures" / "mewsli9-en-governor.json").read_text())
    if len(case["occurrences"]) != 81 or len({o["document_id"] for o in case["occurrences"]}) != 61:
        raise SystemExit(f"expected 81 mentions in 61 articles, got {len(case['occurrences'])}")
    # Development exposure (population/exposure.json): the 17 articles of the development case mewsli9-en-governor stay
    # there; the workspace keeps one case per occurrence, so this case holds the held-out articles only.
    exposed = {f"mewsli:{d}" for d in json.loads((EVAL / "population" / "exposure.json").read_text())["governor"]["exposed_articles"]}
    case["occurrences"] = [o for o in case["occurrences"] if o["document_id"] not in exposed]
    if len(case["occurrences"]) != 58 or len({o["document_id"] for o in case["occurrences"]}) != 44:
        raise SystemExit(f"expected 58 held-out mentions in 44 articles, got {len(case['occurrences'])}")
    case["id"] = CASE_ID
    case["description"] = (f"ReFinED's links for “governor” in 44 held-out articles: "
                           f"{len({json.dumps(o['predictions'][0]['label'], sort_keys=True) for o in case['occurrences']})} distinct links.")
    case["provenance"]["selection"] = ("predeclared (evaluation/eurovis/final-eval/protocol.json): every author-linked Mewsli-9 English "
                                       "mention whose normalized surface is “governor” (81 in 61 articles), minus the 17 articles of the "
                                       "development case mewsli9-en-governor: 58 mentions in 44 articles")
    case["provenance"]["dataset_source"] = "Mewsli-9 English WikiNews: the 61 articles holding a “governor” link, extracted with --docids"
    (fixtures / f"{CASE_ID}.json").write_text(json.dumps(case, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    withheld = json.loads((scratch / "gold" / "mewsli9-en-governor.json").read_text())
    withheld["case_id"] = CASE_ID
    kept = {o["id"] for o in case["occurrences"]}
    for field in ("occurrences", "labels"):
        if isinstance(withheld.get(field), dict):
            withheld[field] = {k: v for k, v in withheld[field].items() if k in kept}
    (gold / f"{CASE_ID}.json").write_text(json.dumps(withheld, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    # Its own dataset (mewsli9-en-eval): 17 of its articles are also in mewsli9-en's development cases, and occurrence ids
    # are real identifiers, so the two populations must not share a workspace dataset.
    manifest_path = fixtures / "datasets" / "mewsli9-en-eval.json"
    if not manifest_path.is_file():
        raise SystemExit(f"missing {manifest_path}: the evaluation dataset manifest")
    manifest = json.loads(manifest_path.read_text())
    if manifest["cases"] != [CASE_ID]:
        raise SystemExit(f"{manifest_path.name} must list exactly {CASE_ID}")
    print(CASE_ID, {"occurrences": len(case["occurrences"]), "articles": len({o["document_id"] for o in case["occurrences"]})})


if __name__ == "__main__":
    main()
