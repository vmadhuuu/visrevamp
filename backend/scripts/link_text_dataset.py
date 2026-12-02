"""Stage 2 of the text-dataset pipeline: AI links and Wikidata ids for a bundle (text_dataset_bundle.py).

1. AI annotation: ReFinED (Ayoola et al., NAACL 2022), the 'aida_model' with the 'wikipedia' entity
   set, run locally on the bundle's own mention spans (entity disambiguation; ReFinED's mention
   detection is not used). Writes <dir>/predictions.jsonl:
       {mention_id, qid, title, score, top_k: [[qid, title, score], ...]}
   `score` is ReFinED's linking confidence as reported, not a calibrated probability.
2. Wikidata ids for the titles the dataset's humans gave, in this order, recorded per title:
   - "dataset": the dataset gives the id itself (Mewsli-9); taken as given;
   - "refined-exact": exact title match in ReFinED's own qcode_to_wiki table (offline);
   - "wikipedia-api": the free Wikipedia API, following redirects (only for titles left over);
   - "unresolved": neither found it (the label keeps the dataset's title; nothing is guessed).
   A section link ("Page#Section") resolves to its page; a copied URL's "?wprov=" tracking suffix
   and doubled quotes are removed first. Writes <dir>/titles.json.

Runs in ReFinED's own environment (it pins torch/transformers), reading downloaded data only:
    experiments/annotation_repair_feasibility/.venv-refined/bin/python -I \
        backend/scripts/link_text_dataset.py <bundle dir> [--offline]
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODEL_DATA = ROOT / "experiments" / "annotation_repair_feasibility" / "data" / "cache" / "refined" / "model_data"
TOP_K = 10


def link(bundle: dict, out: Path) -> None:
    from refined.data_types.base_types import Span
    from refined.inference.processor import Refined

    model = Refined.from_pretrained(model_name="aida_model", entity_set="wikipedia", data_dir=str(MODEL_DATA))
    by_doc: dict[str, list[dict]] = {}
    for mention in bundle["mentions"]:
        by_doc.setdefault(mention["document_id"], []).append(mention)
    rows, started = [], time.monotonic()
    for n, document in enumerate(bundle["documents"]):
        mentions = by_doc.get(document["id"], [])
        if not mentions:
            continue
        text = document["text"]
        by_pos = {(m["start"], m["end"] - m["start"]): m["id"] for m in mentions}
        given = [Span(text=text[m["start"]:m["end"]], start=m["start"], ln=m["end"] - m["start"]) for m in mentions]
        for span in model.process_text(text, spans=given):
            mention_id = by_pos.get((span.start, span.ln))
            if mention_id is None:
                continue
            entity = span.predicted_entity
            top = [[e.wikidata_entity_id, e.wikipedia_entity_title, round(float(p), 4)]
                   for e, p in (span.top_k_predicted_entities or [])[:TOP_K]]
            rows.append({"mention_id": mention_id, "qid": getattr(entity, "wikidata_entity_id", None),
                         "title": getattr(entity, "wikipedia_entity_title", None),
                         "score": round(float(span.entity_linking_model_confidence_score or 0.0), 4), "top_k": top})
        if n % 200 == 0:
            print(f"{n}/{len(bundle['documents'])} documents, {time.monotonic() - started:.0f}s", flush=True)
    with (out / "predictions.jsonl").open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print("linked", len(rows), "of", len(bundle["mentions"]), "mentions", flush=True)


def _titles(bundle: dict) -> set[str]:
    labels = [label for m in bundle["mentions"] for label in m["references"].values()]
    labels += [vote["label"] for m in bundle["mentions"] if m.get("panel") for vote in m["panel"]["votes"]]
    return {label["title"] for label in labels if label["kind"] == "entity"}


def _given(bundle: dict) -> dict[str, dict]:
    """Titles whose Wikidata id the dataset itself gives (e.g. Mewsli-9): taken as given, not looked up."""
    labels = [label for m in bundle["mentions"] for label in m["references"].values()]
    return {label["title"]: {"qid": label["qid"], "title": _page(label["title"]), "method": "dataset"}
            for label in labels if label["kind"] == "entity" and label.get("qid")}


def _page(title: str) -> str:
    """The page a title names: without a section, a copied URL's tracking query, or doubled quotes."""
    page = re.sub(r"\?wprov=\S*(\s+\d+)?$", "", title.split("#", 1)[0]).replace("''", "'").strip()
    return page[:1].upper() + page[1:]


def resolve(bundle: dict, out: Path, online: bool) -> None:
    import lmdb

    given = _given(bundle)
    wanted = {title: _page(title) for title in _titles(bundle) if title not in given}
    pages = set(wanted.values())
    found: dict[str, str] = {}
    env = lmdb.open(str(MODEL_DATA / "wikipedia_data" / "qcode_to_wiki.lmdb"), readonly=True, subdir=False, lock=False)
    with env.begin() as txn:
        for key, value in txn.cursor():
            title = json.loads(value)
            if title in pages:
                found[title] = key.decode()
    resolved = {t: {"qid": found[p], "title": p, "method": "refined-exact"} for t, p in wanted.items() if p in found} | given
    left = sorted({p for t, p in wanted.items() if t not in resolved})
    api: dict[str, dict] = {}
    if online:
        for i in range(0, len(left), 50):
            query = urllib.parse.urlencode({"action": "query", "format": "json", "redirects": 1, "prop": "pageprops",
                                            "ppprop": "wikibase_item", "titles": "|".join(left[i:i + 50])})
            request = urllib.request.Request(f"https://en.wikipedia.org/w/api.php?{query}",
                                             headers={"User-Agent": "VisRevamp research prototype (title resolution)"})
            with urllib.request.urlopen(request, timeout=30) as response:
                data = json.load(response)["query"]
            alias = {item["from"]: item["to"] for key in ("normalized", "redirects") for item in data.get(key, [])}
            pages_by_title = {p["title"]: p for p in data.get("pages", {}).values()}
            for title in left[i:i + 50]:
                final = title
                while final in alias:
                    final = alias[final]
                qid = pages_by_title.get(final, {}).get("pageprops", {}).get("wikibase_item")
                if qid:
                    api[title] = {"qid": qid, "title": final, "method": "wikipedia-api"}
            time.sleep(0.5)
    for t, p in wanted.items():
        if t not in resolved:
            resolved[t] = api.get(p) or {"qid": None, "title": t, "method": "unresolved"}
    (out / "titles.json").write_text(json.dumps(dict(sorted(resolved.items())), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    counts: dict[str, int] = {}
    for item in resolved.values():
        counts[item["method"]] = counts.get(item["method"], 0) + 1
    print("titles", counts, flush=True)


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    data = json.loads((folder / "bundle.json").read_text(encoding="utf-8"))
    resolve(data, folder, online="--offline" not in sys.argv)
    if "--titles-only" not in sys.argv:
        link(data, folder)
