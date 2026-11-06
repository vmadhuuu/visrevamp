"""Record real Wikidata entity-search answers for tests and e2e (REFERENCE_KG_REPLAY): View 3's
"Search Wikidata" replays them offline. Run (network): .venv/bin/python -I scripts/record_entity_search.py "query" ...
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core.config import get_settings  # noqa: E402
from app.reference_planner.kg import _search_key, search_entities  # noqa: E402

OUT = BACKEND / "tests" / "fixtures" / "kg" / "search.json"


def main(queries: list[str]) -> None:
    get_settings().reference_kg_replay = None  # live
    recorded = json.loads(OUT.read_text(encoding="utf-8")) if OUT.is_file() else {}
    for query in queries:
        recorded[_search_key(query)] = search_entities(query)["results"]
        print(query, [(r["id"], r["label"]) for r in recorded[_search_key(query)]])
    OUT.write_text(json.dumps(recorded, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])
