"""Stage 3 of the text-dataset pipeline: a bundle + AI links -> reference-planner cases and a manifest.

Generic: it reads only the bundle contract (text_dataset_bundle.py) and stage 2's outputs
(link_text_dataset.py); nothing here names a dataset, a surface or an entity. A corpus without a
bundle may call `emit` with occurrences of the same shape (build_aida_text_fixtures.py does).

- Working annotation: the AI run (`refined`), on every mention.
- Evaluation gold stays out of the review case. A dataset's references and its annotator panel are
  the benchmark's gold (or what it is derived from) unless the bundle declares one
  `reviewer_visible`; gold goes to app/evaluation/gold/reference_planner/<case>.json, which only
  offline evaluation reads (app/evaluation/reference_gold.py). A reviewer-visible reference is
  evidence in the case like any other source.
- Labels carry Wikidata ids from titles.json. A title nobody could resolve keeps the dataset's
  title under an `enwiki:` id and says so, rather than guessing an entity.
- ReFinED's top-k entries repeat the top entity's Wikipedia title for every candidate, so each
  candidate is named by its own QID from the local Wikidata label store
  (app/real_data/entity_labels.py, filled offline); a QID the store lacks is shown as the QID.
- Repair opportunities: mentions grouped by normalised surface, at least MIN_MENTIONS each, ranked
  label-blind, by what the AI run itself shows: (mentions off the surface's most frequent link +
  low-confidence links + NIL among links) x log2(1 + documents); the top LIMIT become cases. Gold,
  references and annotator splits never rank (they would select populations by their errors).
  `--selection keep` instead re-emits the populations the manifest already lists. The MSNBC,
  Reddit and AIDA populations in the repository were selected label-blind (docs/decisions.md 268,
  302); the earlier gold-selected populations were removed.

Run (backend venv; downloaded data, isolated mode):
    backend/.venv/bin/python -I backend/scripts/build_text_dataset_fixtures.py <bundle dir> [--limit N] [--selection keep]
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
from app.real_data.entity_labels import label_store  # noqa: E402
from app.reference_planner.schemas import Case  # noqa: E402

OUT = BACKEND / "app" / "reference_planner" / "fixtures"
GOLD = BACKEND / "app" / "evaluation" / "gold" / "reference_planner"
WORKING = "refined"
MIN_MENTIONS = 3
LIMIT = 15
WINDOW = 220
LOW_SCORE = 0.5  # a link scored below this, or within LOW_GAP of its runner-up, is low-confidence
LOW_GAP = 0.2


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


def candidate_label(qid: str, working: dict, store: dict) -> dict:
    """A top-k candidate under its own name: never the title ReFinED copies from the top entity."""
    if working.get("id") == qid:
        return dict(working)
    known = store.get(qid, {})
    label = {"kind": "entity", "id": qid, "title": known.get("label") or qid}
    if known.get("description"):
        label["description"] = known["description"]
    return label


def window(text: str, start: int, end: int) -> dict[str, str]:
    left, right = text[max(0, start - WINDOW):start], text[end:end + WINDOW]
    if start > WINDOW:
        left = left.split(" ", 1)[-1]
    if end + WINDOW < len(text):
        right = right.rsplit(" ", 1)[0]
    return {"left": re.sub(r"\s+", " ", left), "right": re.sub(r"\s+", " ", right)}


def occurrences(bundle: dict, predictions: dict, titles: dict) -> list[dict]:
    documents = {d["id"]: d for d in bundle["documents"]}
    store = label_store()
    out = []
    for m in bundle["mentions"]:
        document, link = documents[m["document_id"]], predictions.get(m["id"])
        if link is None:
            continue  # not linked: no working annotation to review
        working = {"kind": "entity", "id": link["qid"], "title": link["title"] or link["qid"]} if link["qid"] else {"kind": "nil"}
        candidates = [{"label": candidate_label(qid, working, store), "score": score}
                      for qid, _title, score in link["top_k"] if qid]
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


def low_confidence(item: dict) -> bool:
    """The AI run's own uncertainty: a low score, or a runner-up candidate close behind."""
    link = item["predictions"][0]
    scores = sorted((c["score"] for c in link["candidates"] if c.get("score") is not None), reverse=True)
    return (link.get("score") is not None and link["score"] < LOW_SCORE) or (len(scores) > 1 and scores[0] - scores[1] < LOW_GAP)


def label_blind_priority(members: list[dict]) -> float:
    """Inconsistency and uncertainty of the AI links alone, weighted by spread across documents."""
    links = Counter(key(m["predictions"][0]["label"]) for m in members)
    off_majority = len(members) - links.most_common(1)[0][1]
    nil_among_links = min(links.get("nil", 0), len(members) - links.get("nil", 0))
    signal = off_majority + sum(map(low_confidence, members)) + nil_among_links
    return signal * math.log2(1 + len({m["document_id"] for m in members}))


def split_gold(item: dict, visible: set[str], panel_visible: bool) -> tuple[dict, dict]:
    """(review occurrence, its evaluation gold): gold references and a gold panel move out."""
    review = {**item, "references": {s: label for s, label in item["references"].items() if s in visible}}
    gold = {"references": {s: label for s, label in item["references"].items() if s not in visible}}
    if "panel" in item and not panel_visible:
        gold["panel"] = review.pop("panel")
    return review, gold


def load_bundle(folder: Path) -> tuple[dict, list[dict], dict]:
    """(dataset meta, review items, provenance of the inputs) from a bundle folder (stages 1 and 2)."""
    bundle = json.loads((folder / "bundle.json").read_text(encoding="utf-8"))
    predictions = {json.loads(line)["mention_id"]: json.loads(line) for line in (folder / "predictions.jsonl").read_text(encoding="utf-8").splitlines()}
    titles = json.loads((folder / "titles.json").read_text(encoding="utf-8"))
    inputs = {
        "dataset_source": bundle["dataset"]["source"],
        "inputs": {name: sha16(folder / name) for name in ("bundle.json", "predictions.jsonl", "titles.json")},
        "working_annotation": "ReFinED (aida_model, wikipedia entity set) linking the dataset's mention spans, local inference",
        "title_resolution": dict(Counter(item["method"] for item in titles.values())),
    }
    return bundle["dataset"], occurrences(bundle, predictions, titles), inputs


# Manifest fields a builder does not own (written by hand or by another step); kept on a rebuild unless meta gives them.
CARRIED = ("workspace_dataset_id", "provider_inference")


def emit(meta: dict, items: list[dict], inputs: dict, limit: int = LIMIT, keep: bool = False) -> list[str]:
    """Select the label-blind repair opportunities among `items` and write their cases, withheld gold and the
    dataset manifest. `items` are review occurrences with every reference still attached (split out here);
    `inputs` is the provenance of whatever produced them."""
    groups: dict[str, list[dict]] = {}
    for item in items:
        groups.setdefault(normalize_surface(item["surface"]), []).append(item)

    eligible = [(surface_key, members) for surface_key, members in groups.items()
                if len(members) >= MIN_MENTIONS and label_blind_priority(members) > 0]
    chosen = sorted(eligible, key=lambda kv: (-label_blind_priority(kv[1]), kv[0]))[:limit]
    selection = (f"label-blind: surfaces with >= {MIN_MENTIONS} mentions, ranked by (links off the surface's most frequent "
                 f"link + low-confidence links + NIL among links) x log2(1 + documents); top {limit}")
    if keep:  # the populations already listed, whatever selected them
        listed = set(json.loads((OUT / "datasets" / f"{meta['id']}.json").read_text())["cases"])
        chosen = sorted(((k, v) for k, v in groups.items() if len(v) >= MIN_MENTIONS and f"{meta['id']}-{slug(k)}" in listed),
                        key=lambda kv: kv[0])
        emitted = [f"{meta['id']}-{slug(k)}" for k, _ in chosen]
        if sorted(emitted) != sorted(listed):
            raise SystemExit(f"cannot re-emit the listed populations exactly: {sorted(set(emitted) ^ listed)}")
        selection = ("kept from the earlier build, which ranked surfaces with >= 3 mentions by (mentions disputed by the "
                     "dataset's gold + entity/boundary annotator splits) x log2(1 + documents): selected WITH gold, "
                     "although the case no longer contains it")
    refs = meta["references"]
    visible = {source for source, r in refs.items() if r.get("reviewer_visible")}
    panel_visible = bool((meta.get("annotator_panel") or {}).get("reviewer_visible"))
    withheld = [r["label"] for source, r in refs.items() if source not in visible] + (
        ["annotator panel"] if meta.get("annotator_panel") and not panel_visible else [])
    provenance = {
        "generator": "backend/scripts/build_text_dataset_fixtures.py",
        **inputs,
        "candidate_titles": "each top-k candidate named by its own QID from the local Wikidata label store "
                            "(ReFinED's top-k repeats the top entity's title); an unresolved QID is shown as the QID",
        "selection": selection,
        "evaluation_gold": "withheld from the review case (app/evaluation/gold/reference_planner)" if withheld else "none",
        "license_note": meta["license_note"],
    }
    case_ids = []
    GOLD.mkdir(parents=True, exist_ok=True)
    for surface_key, members in chosen:
        surface = Counter(m["surface"] for m in members).most_common(1)[0][0]
        documents = len({m["document_id"] for m in members})
        targets = len({key(m["predictions"][0]["label"]) for m in members})
        low = sum(map(low_confidence, members))
        split_members = [split_gold(m, visible, panel_visible) for m in sorted(members, key=lambda m: m["id"])]
        case = {
            "id": f"{meta['id']}-{slug(surface_key)}",
            "title": f"“{surface}”",
            "description": f"ReFinED's links for “{surface}” in {documents} {'document' if documents == 1 else 'documents'} under review: "
                           f"{targets} distinct {'link' if targets == 1 else 'links'}, {low} low-confidence.",
            "working_reference": WORKING,
            "references": {source: refs[source]["description"] for source in sorted(visible)},
            "occurrences": [review for review, _ in split_members],
            "reference_usage": [],
            "provenance": provenance,
        }
        Case.model_validate(case)  # the planner's own contract
        (OUT / f"{case['id']}.json").write_text(json.dumps(case, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        gold = {"case_id": case["id"], "sources": {s: r["label"] for s, r in refs.items() if s not in visible},
                "occurrences": {review["id"]: g for review, g in split_members if g["references"] or "panel" in g}}
        if withheld:
            (GOLD / f"{case['id']}.json").write_text(json.dumps(gold, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        case_ids.append(case["id"])
    manifest_path = OUT / "datasets" / f"{meta['id']}.json"
    previous = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    stale = sorted(set(previous.get("cases", [])) - set(case_ids))
    manifest = {
        "id": meta["id"], "name": meta["name"], "modality": meta["modality"], "task": meta["task"], "split": meta["split"],
        "status": meta["status"], "status_note": meta["status_note"],
        "annotation_versions": [{"source": source, "kind": "reference", "label": r["label"], "description": r["description"]}
                                for source, r in refs.items() if source in visible]
        + [{"source": WORKING, "kind": "prediction", "label": "ReFinED",
            "description": "AI entity linker (ReFinED aida_model, local inference): the annotation under repair"}],
        "annotator_panel": meta.get("annotator_panel") if panel_visible else None,
        "evaluation_withheld": withheld,
        "document_source": meta["document_source"],
        "license_note": meta["license_note"],
        "cases": sorted(case_ids),
    }
    for field in CARRIED:
        if field in meta or field in previous:
            manifest[field] = meta.get(field, previous.get(field))
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print({"mentions": len(items), "surfaces": len(groups), "eligible": len(eligible), "cases": len(case_ids),
           "withheld": withheld})
    if stale:
        print("cases no longer selected (left in place; remove them deliberately):", stale)
    return case_ids


def main(folder: Path, limit: int, keep: bool = False) -> None:
    meta, items, inputs = load_bundle(folder)
    emit(meta, items, inputs, limit, keep)


if __name__ == "__main__":
    args = sys.argv[1:]
    main(Path(args[0]).resolve(), int(args[args.index("--limit") + 1]) if "--limit" in args else LIMIT,
         keep="--selection" in args and args[args.index("--selection") + 1] == "keep")
