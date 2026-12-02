"""Revision 1: new held-out Reddit EL populations, selected label-blind by the repository's own builder.

The 15 existing Reddit cases are the builder's top 15 by its label-blind priority (docs/decisions.md 268). The new
held-out cases are the NEXT ranks (16..15+N) of the same ranking: no gold, reference or model output is read to choose
them. The builder is run into a scratch directory; the 15 existing cases must re-emit byte for byte (a determinism
check), and only the new case files and their withheld gold are copied into the fixtures. Nothing here reads gold:
the gold files are copied as files.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))

import build_text_dataset_fixtures as builder  # noqa: E402

NEW = int(sys.argv[1]) if len(sys.argv) > 1 else 6
FIXTURES, GOLD = builder.OUT, builder.GOLD
manifest_path = FIXTURES / "datasets" / "reddit-el.json"
existing = json.loads(manifest_path.read_text())["cases"]

scratch = Path(tempfile.mkdtemp(prefix="revision1-reddit-"))
(scratch / "fixtures" / "datasets").mkdir(parents=True)
shutil.copy(manifest_path, scratch / "fixtures" / "datasets" / "reddit-el.json")
builder.OUT, builder.GOLD = scratch / "fixtures", scratch / "gold"
meta, items, inputs = builder.load_bundle(BACKEND / "data" / "external" / "reddit_el")
emitted = builder.emit(meta, items, inputs, limit=len(existing) + NEW)
old = [c for c in emitted if c in existing]
new = [c for c in emitted if c not in existing]
assert sorted(old) == sorted(existing), "the existing populations are not the builder's top ranks"
def comparable(path: Path) -> dict:
    """A case without what may legitimately differ on a re-emit: the provenance (its selection sentence names the rank
    limit, "top 15" vs "top 21", and its title-resolution counts follow the label store) and the DISPLAY titles and
    descriptions of linker candidates, which come from the local Wikidata label store (filled offline since the first
    build). Ids, scores, contexts, current links and the occurrence set must be identical."""
    case = json.loads(path.read_text())
    case.pop("provenance", None)
    for occurrence in case["occurrences"]:
        for prediction in occurrence.get("predictions", []):
            for candidate in prediction.get("candidates", []):
                for field in ("title", "description"):
                    (candidate.get("label") or {}).pop(field, None)
    return case


drift = [c for c in old if comparable(scratch / "fixtures" / f"{c}.json") != comparable(FIXTURES / f"{c}.json")]
print({"existing": len(existing), "re_emitted_identical_except_display_titles": len(old) - len(drift), "drift": drift, "new": new})
if drift:
    raise SystemExit("an existing case would change; nothing copied")
for case_id in new:
    shutil.copy(scratch / "fixtures" / f"{case_id}.json", FIXTURES / f"{case_id}.json")
    if (scratch / "gold" / f"{case_id}.json").exists():
        shutil.copy(scratch / "gold" / f"{case_id}.json", GOLD / f"{case_id}.json")
manifest = json.loads(manifest_path.read_text())
manifest["cases"] = sorted(set(manifest["cases"]) | set(new))
manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
out = BACKEND.parent / "evaluation" / "eurovis" / "revision1" / "selection_reddit.json"
out.write_text(json.dumps({"rule": "builder label-blind ranking, ranks after the existing 15", "new_cases": new,
                           "existing_re_emitted_identical_except_display_titles": len(old) - len(drift), "builder_inputs": inputs["inputs"]}, indent=1) + "\n")
print("wrote", out)
