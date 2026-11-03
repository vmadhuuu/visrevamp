"""Stage 3 of the text-dataset pipeline: a bundle + AI links -> reference-planner cases and a manifest.

Generic: it reads only the bundle contract (text_dataset_bundle.py) and stage 2's outputs
(link_text_dataset.py); nothing here names a dataset, a surface or an entity.

- Working annotation: the AI run (`refined`), on every mention. Human references are evidence,
  present only where the dataset has them; an annotator panel is copied as published.
- Labels carry Wikidata ids from titles.json. A title nobody could resolve keeps the dataset's
  title under an `enwiki:` id and says so, rather than guessing an entity.
- Repair opportunities: mentions grouped by normalised surface, at least MIN_MENTIONS each, ranked
  by (disputed + entity/boundary annotator splits) x log2(1 + documents); the top LIMIT become
  cases. A mention is disputed when a reference disagrees with the working label; nothing is
  counted as disputed when a dataset has no other source. Detection-only splits (some annotators
  marked no mention) are kept as evidence but do not rank: mostly they are about whether common
  words are linked at all, which is not assumed to be a policy difference.

Run (backend venv; downloaded data, isolated mode):
    backend/.venv/bin/python -I backend/scripts/build_text_dataset_fixtures.py <bundle dir> [--limit N]
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.annotations.grouping import normalize_surface  # noqa: E402
from app.reference_planner.schemas import Case  # noqa: E402

OUT = BACKEND / "app" / "reference_planner" / "fixtures"
WORKING = "refined"
MIN_MENTIONS = 3
LIMIT = 15
WINDOW = 220


def sha16(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", normalize_surface(text)).strip("-")[:40] or "mention"


def label_of(raw: dict, titles: dict) -> dict:
    if raw["kind"] != "entity":
        return {"kind": "nil"}
    found = titles.get(raw["title"], {})
    section = raw["title"].split("#", 1)[1] if "#" in raw["title"] else ""
    if found.get("qid"):
        return {"kind": "entity", "id": found["qid"], "title": found["title"] + (f" § {section}" if section else "")}
    return {"kind": "entity", "id": f"enwiki:{raw['title']}", "title": raw["title"],
            "description": "Wikipedia title as the dataset gives it; no Wikidata id was found"}


def window(text: str, start: int, end: int) -> dict[str, str]:
    left, right = text[max(0, start - WINDOW):start], text[end:end + WINDOW]
    if start > WINDOW:
        left = left.split(" ", 1)[-1]
    if end + WINDOW < len(text):
        right = right.rsplit(" ", 1)[0]
    return {"left": re.sub(r"\s+", " ", left), "right": re.sub(r"\s+", " ", right)}


def occurrences(bundle: dict, predictions: dict, titles: dict) -> list[dict]:
    documents = {d["id"]: d for d in bundle["documents"]}
    out = []
    for m in bundle["mentions"]:
        document, link = documents[m["document_id"]], predictions.get(m["id"])
        if link is None:
            continue  # not linked: no working annotation to review
        working = {"kind": "entity", "id": link["qid"], "title": link["title"] or link["qid"]} if link["qid"] else {"kind": "nil"}
        candidates = [{"label": {"kind": "entity", "id": qid, "title": title or qid}, "score": score}
                      for qid, title, score in link["top_k"] if qid]
        item = {
            "id": m["id"], "document_id": m["document_id"], "document_title": document["title"], "surface": m["surface"],
            "context": window(document["text"], m["start"], m["end"]), "features": dict(document["features"]),
            "references": {source: label_of(label, titles) for source, label in m["references"].items()},
            "predictions": [{"source": WORKING, "label": working, "score": link["score"], "margin": None, "candidates": candidates,
                             "provenance": {"model": "ReFinED aida_model, wikipedia entity set", "inference": "local"}}],
        }
        if m.get("panel"):
            item["panel"] = {**m["panel"], "votes": [{**vote, "label": label_of(vote["label"], titles)} for vote in m["panel"]["votes"]]}
        out.append(item)
    return out


def key(label: dict) -> str:
    return f"entity:{label['id']}" if label["kind"] == "entity" else label["kind"]


def disputed(item: dict) -> bool:
    current = key(item["predictions"][0]["label"])
    return any(key(label) != current for label in item["references"].values())


def split(item: dict) -> bool:
    return bool(item.get("panel")) and item["panel"]["disagreement"] != "none"


def identity_split(item: dict) -> bool:
    return bool(item.get("panel")) and item["panel"]["disagreement"] in ("entity", "boundary", "mixed")


def main(folder: Path, limit: int) -> None:
    bundle = json.loads((folder / "bundle.json").read_text(encoding="utf-8"))
    meta = bundle["dataset"]
    predictions = {json.loads(line)["mention_id"]: json.loads(line) for line in (folder / "predictions.jsonl").read_text(encoding="utf-8").splitlines()}
    titles = json.loads((folder / "titles.json").read_text(encoding="utf-8"))
    items = occurrences(bundle, predictions, titles)
    groups: dict[str, list[dict]] = {}
    for item in items:
        groups.setdefault(normalize_surface(item["surface"]), []).append(item)

    def priority(members: list[dict]) -> float:
        return (sum(map(disputed, members)) + sum(map(identity_split, members))) * math.log2(1 + len({m["document_id"] for m in members}))

    eligible = [(key, members) for key, members in groups.items() if len(members) >= MIN_MENTIONS and priority(members) > 0]
    chosen = sorted(eligible, key=lambda kv: (-priority(kv[1]), kv[0]))[:limit]
    refs = meta["references"]
    provenance = {
        "generator": "backend/scripts/build_text_dataset_fixtures.py",
        "dataset_source": meta["source"],
        "inputs": {name: sha16(folder / name) for name in ("bundle.json", "predictions.jsonl", "titles.json")},
        "working_annotation": "ReFinED (aida_model, wikipedia entity set) linking the dataset's mention spans, local inference",
        "title_resolution": dict(Counter(item["method"] for item in titles.values())),
        "selection": f"surfaces with >= {MIN_MENTIONS} mentions, ranked by (disputed + entity/boundary annotator splits) x log2(1 + documents); top {limit}",
        "license_note": meta["license_note"],
    }
    case_ids = []
    for key, members in chosen:
        surface = Counter(m["surface"] for m in members).most_common(1)[0][0]
        documents = len({m["document_id"] for m in members})
        n_disputed, n_split = sum(map(disputed, members)), sum(map(split, members))
        against = f"against {', '.join(r['label'] for r in refs.values())}" if refs else "with no human reference"
        detail = [f"{n_disputed} disputed"] + ([f"{n_split} where the annotators split"] if n_split else [])
        case = {
            "id": f"{meta['id']}-{slug(key)}",
            "title": f"“{surface}”",
            "description": f"ReFinED's links for “{surface}” in {documents} {'document' if documents == 1 else 'documents'} under review "
                           f"{against}: {', '.join(detail)}.",
            "working_reference": WORKING,
            "references": {source: r["description"] for source, r in refs.items()},
            "occurrences": sorted(members, key=lambda m: m["id"]),
            "reference_usage": [],
            "provenance": provenance,
        }
        Case.model_validate(case)  # the planner's own contract
        (OUT / f"{case['id']}.json").write_text(json.dumps(case, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        case_ids.append(case["id"])
    manifest_path = OUT / "datasets" / f"{meta['id']}.json"
    stale = sorted(set(json.loads(manifest_path.read_text())["cases"]) - set(case_ids)) if manifest_path.exists() else []
    manifest = {
        "id": meta["id"], "name": meta["name"], "modality": meta["modality"], "task": meta["task"], "split": meta["split"],
        "status": meta["status"], "status_note": meta["status_note"],
        "annotation_versions": [{"source": source, "kind": "reference", "label": r["label"], "description": r["description"]}
                                for source, r in refs.items()]
        + [{"source": WORKING, "kind": "prediction", "label": "ReFinED",
            "description": "AI entity linker (ReFinED aida_model, local inference): the annotation under repair"}],
        "annotator_panel": meta.get("annotator_panel"),
        "document_source": meta["document_source"],
        "license_note": meta["license_note"],
        "cases": sorted(case_ids),
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print({"mentions": len(items), "surfaces": len(groups), "eligible": len(eligible), "cases": len(case_ids),
           "disputed_mentions": sum(map(disputed, items)), "split_mentions": sum(map(split, items))})
    if stale:
        print("cases no longer selected (left in place; remove them deliberately):", stale)


if __name__ == "__main__":
    args = sys.argv[1:]
    main(Path(args[0]).resolve(), int(args[args.index("--limit") + 1]) if "--limit" in args else LIMIT)
