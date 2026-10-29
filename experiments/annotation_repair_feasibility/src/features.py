"""Method-visible features: KB descriptions, backend runtime features, MiniLM embeddings.

Text adapter (AIDA, CWEB, WNED-WIKI): the backend's feature whitelist is table-shaped. A text mention is mapped
onto it as: column header := NER tag (AIDA; the constant 'mention' for ZELDA, which has no NER tags), row values := [left context, right context] under the
headers ["left context", "right context"], caption := document title. S2abEL tables map natively
(column header, header row, row values, paper title as table name).

Run: python -I src/features.py kb aida      # Wikidata labels/descriptions + search (cached, free)
     python -I src/features.py embed s2abel aida
"""

from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CACHE, CORPUS, NIL, REPO, ROOT, TEXT_DATASETS, assert_no_gold_path

sys.path.insert(0, str(REPO / "backend"))
ENCODER_DIR = REPO / "backend" / "data" / "models" / "boundary-minilm"


def mentions(ds: str) -> pd.DataFrame:
    path = CORPUS / ds / "mentions.parquet"
    assert_no_gold_path(path)
    return pd.read_parquet(path)


@lru_cache(maxsize=4)
def kb(ds: str) -> dict[str, dict]:
    path = CORPUS / ds / "kb.parquet"
    assert_no_gold_path(path)
    frame = pd.read_parquet(path)
    return {r["entity_id"]: r for r in frame.to_dict("records")}


def entity_card(ds: str, entity_id: str) -> dict:
    if entity_id == NIL:
        return {"id": NIL, "label": "NIL (no entity in the KB / out-of-KB)", "description": ""}
    row = kb(ds).get(entity_id)
    if row is None:
        return {"id": entity_id, "label": entity_id.rsplit("/", 1)[-1], "description": "(not in KB snapshot)"}
    return {"id": entity_id, "label": row.get("label") or entity_id, "description": (row.get("description") or "")[:200]}


# --------------------------------------------------------------------------------------------
# AIDA KB enrichment: Wikidata labels/descriptions for candidates, plus label search for
# evaluation surfaces (label-blind; responses cached by the previous experiment's client)
# --------------------------------------------------------------------------------------------


def enrich_aida_kb(search_splits: tuple[str, ...] = ("dev", "test"), min_population: int = 2) -> None:
    import importlib.util

    # The prior experiment's disk-cached Wikidata client, loaded by path (its module is also `common`).
    spec = importlib.util.spec_from_file_location("gelr_common", ROOT.parent / "general_entity_link_repair" / "src" / "common.py")
    gelr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gelr)
    wd = gelr.Wikidata(cache=CACHE / "wikidata")
    m = mentions("aida")
    sizes = m[m.split.isin(search_splits)].groupby(["split", "key"]).size()
    keys = sorted({k for (_, k), n in sizes.items() if n >= min_population})
    surface = m[m.split.isin(search_splits)].groupby("key").mention.first()
    found: dict[str, list[str]] = {}
    for n, key in enumerate(keys):
        hits = wd.label_search(surface[key], limit=5)
        found[key] = [h["id"] for h in hits]
        if n % 200 == 0:
            print(f"search {n}/{len(keys)}", flush=True)
    cands = []
    for r in m.itertuples():
        extra = found.get(r.key, []) if r.split in search_splits else []
        merged = list(dict.fromkeys([c for c in r.candidates if c != NIL] + extra))[:7] + [NIL]
        cands.append(merged)
    m["candidates"] = cands
    ids = sorted({c for cs in cands for c in cs if c != NIL})
    info = {}
    for start in range(0, len(ids), 50):
        data = wd._get({"action": "wbgetentities", "ids": "|".join(ids[start:start + 50]), "props": "labels|descriptions", "languages": "en"})
        for key, entity in (data.get("entities") or {}).items():
            info[key] = {"label": ((entity.get("labels") or {}).get("en") or {}).get("value", key),
                         "description": ((entity.get("descriptions") or {}).get("en") or {}).get("value", "")}
    kb_frame = pd.DataFrame([{"entity_id": i, **info.get(i, {"label": i, "description": ""})} for i in ids])
    m.to_parquet(CORPUS / "aida" / "mentions.parquet", index=False)
    kb_frame.to_parquet(CORPUS / "aida" / "kb.parquet", index=False)
    print({"searched_keys": len(keys), "kb_entities": len(kb_frame), "wikidata_network_calls": wd.network_calls})


# --------------------------------------------------------------------------------------------
# Backend runtime features (the VisRevamp whitelist) and semantic text
# --------------------------------------------------------------------------------------------


def case_dict(ds: str, r: dict, current: str) -> dict:
    """A case in the backend's whitelist schema. `current` is the label being repaired."""
    if ds in TEXT_DATASETS:
        headers = ["left context", "right context"]
        values = [r["left_context"][-160:], r["right_context"][:160]]
        column_header, column_index, caption, name = r["type_tag"], 99, r["doc_title"], ""
    else:
        headers = list(r["headers"])[:12]
        values = list(r["row_values"])[:12]
        column_header, column_index, caption, name = r["column_header"], int(r["col"]), "", r["doc_title"]
    card = entity_card(ds, current)
    candidates = []
    for c in r["candidates"]:
        if c == NIL:
            continue
        e = entity_card(ds, c)
        candidates.append({"entity_id": c, "label": e["label"], "description": e["description"]})
    return {
        "annotation_id": r["mention_id"], "dataset_id": ds, "surface_value": r["mention"], "column_index": column_index,
        "current_predicted_entity": {"entity_id": current, "label": card["label"]} if current != NIL else {"entity_id": "NIL"},
        "candidate_entities": candidates, "row_context": {"values": values}, "column_context": {"header": column_header},
        "table_context": {"headers": headers, "caption": caption, "display_name": name},
        "dataset_metadata": {"annotation_type": "CEA", "prediction_status": "nil" if current == NIL else "linked"},
    }


def runtime_case(ds: str, r: dict, current: str):
    from app.boundary_graph.features import runtime_features

    return runtime_features(case_dict(ds, r, current))


@lru_cache(maxsize=1)
def encoder():
    from app.boundary_graph.representation import LocalMiniLMEncoder

    return LocalMiniLMEncoder(ENCODER_DIR)


def embed_split(ds: str, splits: tuple[str, ...] = ("dev", "test")) -> None:
    """MiniLM embedding of the backend semantic text (mention + context) for every mention."""
    m = mentions(ds)
    m = m[m.split.isin(splits)].reset_index(drop=True)
    texts = [runtime_case(ds, r, r["initial"]).semantic_text for r in m.to_dict("records")]
    vectors = np.asarray(encoder().encode(texts), dtype=np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True) + 1e-12
    out = CACHE / "embeddings"
    out.mkdir(parents=True, exist_ok=True)
    np.save(out / f"{ds}.npy", vectors)
    m[["mention_id"]].to_parquet(out / f"{ds}_ids.parquet", index=False)
    print(ds, vectors.shape, encoder().version)


def load_embeddings(ds: str) -> tuple[np.ndarray, dict[str, int]]:
    vectors = np.load(CACHE / "embeddings" / f"{ds}.npy")
    ids = pd.read_parquet(CACHE / "embeddings" / f"{ds}_ids.parquet").mention_id.tolist()
    return vectors, {m: i for i, m in enumerate(ids)}


if __name__ == "__main__":
    command, *names = sys.argv[1:]
    for name in names:
        if command == "kb":
            assert name == "aida"
            enrich_aida_kb()
        elif command == "embed":
            embed_split(name)
