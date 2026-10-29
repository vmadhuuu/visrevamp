"""Offline dataset audit (reads gold). Writes outputs/audit/<ds>.json and the adjudication queue.

Run: python -I src/audit.py s2abel aida
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CORPUS, GOLD, NIL, OUT, write_json, write_jsonl


def load(ds: str) -> pd.DataFrame:
    m = pd.read_parquet(CORPUS / ds / "mentions.parquet")
    g = pd.read_parquet(GOLD / ds / "gold.parquet")
    df = m.merge(g, on="mention_id")
    if "gold_trust" not in df:
        df["gold_trust"] = np.where(df.gold == NIL, "nil", "linked")
    return df


def error_kind(initial: str, gold: str, kb_ids: set[str] | None) -> str:
    if initial == gold:
        return "correct"
    if kb_ids is not None and gold != NIL and gold not in kb_ids:
        return "gold_target_missing_from_kb_snapshot"
    if initial == NIL:
        return "missed_link (NIL -> entity)"
    if gold == NIL:
        return "spurious_link (entity -> NIL / out-of-KB)"
    return "wrong_entity (entity -> other entity)"


def population_stats(df: pd.DataFrame, key: str) -> dict:
    groups = df.groupby(key)
    sizes = groups.size()
    gold_targets = groups.gold.nunique()
    docs = groups.doc_id.nunique()
    wrong = df[df.initial != df.gold]
    # A propagation opportunity: >= 2 wrong mentions in one population needing the *same* fix.
    patterns = wrong.groupby([key, "initial", "gold"]).agg(n=("mention_id", "size"), docs=("doc_id", "nunique")).reset_index()
    multi = patterns[patterns.n >= 2]
    # Collateral risk: populations that also contain mentions whose initial link is correct, or
    # whose correct fix differs (heterogeneous gold).
    pop_wrong = wrong.groupby(key).size()
    pop_right = df[df.initial == df.gold].groupby(key).size()
    mixed = sorted(set(pop_wrong.index) & set(pop_right.index))
    return {
        "mentions": len(df),
        "populations": len(sizes),
        "populations_ge2": int((sizes >= 2).sum()),
        "populations_ge5": int((sizes >= 5).sum()),
        "mentions_in_populations_ge2": int(sizes[sizes >= 2].sum()),
        "heterogeneous_gold_populations_ge2": int(((sizes >= 2) & (gold_targets >= 2)).sum()),
        "cross_document_populations_ge2": int(((sizes >= 2) & (docs >= 2)).sum()),
        "wrong_initial": len(wrong),
        "wrong_in_repeated_patterns": int(multi.n.sum()),
        "repeated_error_patterns": len(multi),
        "repeated_error_patterns_cross_doc": int((multi.docs >= 2).sum()),
        "max_pattern_size": int(multi.n.max()) if len(multi) else 0,
        "populations_mixing_wrong_and_right": len(mixed),
        "right_links_in_populations_with_errors": int(pop_right.reindex(mixed).sum()) if mixed else 0,
        "pattern_size_hist": {str(k): int(v) for k, v in Counter(np.minimum(multi.n, 20)).items()},
    }


def audit(ds: str) -> dict:
    df = load(ds)
    kb = pd.read_parquet(CORPUS / ds / "kb.parquet")
    kb_ids = set(kb.entity_id) if ds == "s2abel" else None
    out: dict = {"dataset": ds, "splits": {}}
    trusted = df[df.gold != "UNMAPPED"]
    out["untrusted_gold_unmapped"] = int((df.gold == "UNMAPPED").sum())
    for split, part in trusted.groupby("split"):
        kinds = Counter(error_kind(i, g, kb_ids) for i, g in zip(part.initial, part.gold, strict=True))
        cand_recall = float(np.mean([g in set(c) for g, c in zip(part.gold, part.candidates, strict=True)]))
        info = {
            "mentions": len(part), "documents": int(part.doc_id.nunique()), "containers": int(part.container_id.nunique()),
            "gold_nil_rate": round(float((part.gold == NIL).mean()), 4),
            "distinct_gold_entities": int(part[part.gold != NIL].gold.nunique()),
            "initial_accuracy": round(float((part.initial == part.gold).mean()), 4),
            "initial_accuracy_by_source": {k: {"n": len(v), "acc": round(float((v.initial == v.gold).mean()), 4)} for k, v in part.groupby("initial_source")},
            "candidate_recall_incl_nil": round(cand_recall, 4),
            "error_kinds": dict(kinds),
            "type_tags": part.type_tag.value_counts().to_dict(),
            "exact_key": population_stats(part, "key"),
            "conservative_key": population_stats(part, "cons_key") if ds == "s2abel" else None,
        }
        if kb_ids is not None:
            linked = part[part.gold != NIL]
            info["gold_in_kb_snapshot"] = {"mentions": round(float(linked.gold.isin(kb_ids).mean()), 4),
                                           "entities": round(float(pd.Series(linked.gold.unique()).isin(kb_ids).mean()), 4)}
        out["splits"][split] = info
    # Leakage and overlap across splits
    train_entities = set(trusted[(trusted.split == "train") & (trusted.gold != NIL)].gold)
    train_keys = set(trusted[trusted.split == "train"].key)
    for split in ("dev", "test"):
        part = trusted[trusted.split == split]
        linked = part[part.gold != NIL]
        if not train_keys:  # ZELDA: the prior linker is fitted on ZELDA train, which is not in this table
            out["splits"][split]["overlap_with_train"] = {
                "mentions_with_seen_surface (ZELDA train)": round(float((part.initial_source == "train_prior_exact").mean()), 4)}
            continue
        out["splits"][split]["overlap_with_train"] = {
            "documents_shared": len(set(part.doc_id) & set(trusted[trusted.split == "train"].doc_id)),
            "mentions_with_seen_surface": round(float(part.key.isin(train_keys).mean()), 4),
            "linked_mentions_with_seen_entity": round(float(linked.gold.isin(train_entities).mean()), 4),
        }
    if ds == "aida":  # duplicated document text across splits
        docs = pd.read_parquet(Path(__file__).resolve().parents[2] / "general_entity_link_repair" / "data" / "corpus" / "aida" / "docs.parquet")
        dup = docs.groupby("text").aida_split.agg(lambda s: tuple(sorted(set(s))))
        out["duplicate_document_texts"] = {"groups": int((docs.text.duplicated(keep=False)).sum()),
                                           "cross_split_groups": int(sum(len(v) > 1 for v in dup))}
    if ds == "s2abel":
        out["duplicate_tables_across_splits"] = _s2abel_table_dups(df)
    out["within_container_gold_conflicts"] = gold_conflicts(df, ds)
    return out


def _s2abel_table_dups(df: pd.DataFrame) -> dict:
    sig = df.groupby("container_id").agg(split=("split", "first"), text=("mention", lambda s: "|".join(sorted(s))))
    dup = sig.groupby("text").split.agg(lambda s: tuple(sorted(set(s))))
    return {"cross_split_identical_mention_sets": int(sum(len(v) > 1 for v in dup))}


def gold_conflicts(df: pd.DataFrame, ds: str) -> dict:
    """Same exact surface in the same table/document linked to different gold labels."""
    test = df[df.split.isin(["dev", "test"]) & (df.gold != "UNMAPPED")]
    g = test.groupby(["container_id", "key"]).gold.nunique()
    conflicted = g[g >= 2].reset_index()[["container_id", "key"]]
    rows = test.merge(conflicted, on=["container_id", "key"])
    return {"container_surface_groups": len(conflicted), "mentions": len(rows),
            "examples": rows.groupby(["container_id", "key"]).gold.agg(lambda s: sorted(set(s))).reset_index().head(12).to_dict("records")}


def adjudication_queue(ds: str, size: int = 60, seed: int = 7) -> list[dict]:
    """Blinded queue: suspicious items (gold conflicts / gold missing from KB / gold disagrees with
    the majority gold of its surface in the same split) mixed with matched apparently-correct
    items. The queue file shows NO gold-vs-initial correctness and no suspicion flag; the key
    (which items were suspicious) is stored separately for unblinding."""
    df = load(ds)
    test = df[(df.split == "test") & (df.gold != "UNMAPPED")].copy()
    major = test.groupby("key").gold.agg(lambda s: s.value_counts().index[0])
    count = test.groupby("key").size()
    test["majority_gold"] = test.key.map(major)
    test["pop"] = test.key.map(count)
    conf = test.groupby(["container_id", "key"]).gold.transform("nunique") >= 2
    kb_ids = set(pd.read_parquet(CORPUS / ds / "kb.parquet").entity_id) if ds == "s2abel" else None
    missing = test.gold.ne(NIL) & ~test.gold.isin(kb_ids) if kb_ids is not None else pd.Series(False, index=test.index)
    deviant = (test["pop"] >= 3) & (test.gold != test.majority_gold)
    test["suspicion"] = np.select([conf, missing, deviant], ["within_container_conflict", "gold_missing_from_kb", "deviates_from_surface_majority"], "none")
    rng = random.Random(seed)
    suspicious = test[test.suspicion != "none"]
    sus_ids = suspicious.mention_id.tolist()
    rng.shuffle(sus_ids)
    sus_ids = sus_ids[: size // 2]
    # matched controls: same population-size band and type tag, not suspicious
    controls = []
    pool = test[test.suspicion == "none"]
    for mid in sus_ids:
        s = test.set_index("mention_id").loc[mid]
        cand = pool[(pool.type_tag == s.type_tag) & (pool["pop"].between(max(1, s["pop"] // 2), s["pop"] * 2 + 1))]
        cand = cand[~cand.mention_id.isin(controls)]
        if len(cand):
            controls.append(cand.sample(1, random_state=rng.randint(0, 10**6)).mention_id.iloc[0])
    ids = sus_ids + controls
    rng.shuffle(ids)
    items, key = [], []
    t = test.set_index("mention_id")
    for n, mid in enumerate(ids):
        r = t.loc[mid]
        items.append({"queue_item": f"{ds}-adj-{n:03d}", "mention": r.mention, "type_tag": r.type_tag, "document_title": r.doc_title,
                      "column_header": r.column_header, "row": list(r.row_values)[:12],
                      "left_context": r.left_context[-200:], "right_context": r.right_context[:200],
                      "reference_label": r.gold, "question": "Is the reference label correct for this mention under the dataset's guidelines? Answer correct / incorrect (give the right label or NIL) / ambiguous-alternative-valid / cannot-tell."})
        key.append({"queue_item": f"{ds}-adj-{n:03d}", "mention_id": mid, "suspicion": r.suspicion, "initial": r.initial, "gold": r.gold})
    write_jsonl(OUT / "adjudication" / f"{ds}_queue_blinded.jsonl", items)
    write_jsonl(OUT / "adjudication" / f"{ds}_queue_key_DO_NOT_SHOW_REVIEWERS.jsonl", key)
    return key


if __name__ == "__main__":
    for name in sys.argv[1:]:
        result = audit(name)
        q = adjudication_queue(name)
        result["adjudication_queue"] = {"items": len(q), "suspicious": sum(k["suspicion"] != "none" for k in q),
                                        "suspicion_breakdown_in_test": dict(Counter(k["suspicion"] for k in q))}
        write_json(OUT / "audit" / f"{name}.json", result)
        print(json.dumps(result, indent=1, default=str)[:6000])
