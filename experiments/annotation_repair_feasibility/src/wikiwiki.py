"""WikiWiki access check, streaming audit and reproducible stratified mention sample.

STATUS (2026-10-27): BLOCKED. All four official objects (s3://wiki-wiki/{test_seen_entities.jsonl,
test_unseen_entities.jsonl, glossary.tsv.zip, train.jsonl.zip}) return HTTP 403 AccessDenied; GitHub
issue #1 (2024-04-02) reports the same and is unanswered; no Hugging Face or Wayback mirror found.
This module is ready to run once files are placed in data/raw/wikiwiki/.

Documented schema (README): one JSON object per paragraph with
  context: str
  mention2entity: {surface string: [QID, ...]}   <- keyed by STRING: no offsets, one entry per
                                                     distinct surface per paragraph, may hold >1 QID
  entity2type:   {QID: [type QID, ...]}
glossary.tsv: qid \t name \t description \t aliases ('||'-separated)

Run: python -I src/wikiwiki.py check
     python -I src/wikiwiki.py audit  [--train-lines 200000]
     python -I src/wikiwiki.py sample --size 3000 --seed 7
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import urllib.request
from collections import Counter, defaultdict
from collections.abc import Iterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import OUT, RAW, normalize_surface, write_json, write_jsonl

BUCKET = "https://wiki-wiki.s3.amazonaws.com/"
FILES = {"test_seen": "test_seen_entities.jsonl", "test_unseen": "test_unseen_entities.jsonl",
         "glossary": "glossary.tsv.zip", "train": "train.jsonl.zip"}
DIR = RAW / "wikiwiki"


def check() -> dict:
    status = {}
    for name, obj in FILES.items():
        request = urllib.request.Request(BUCKET + obj, method="HEAD")
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                status[name] = response.status
        except Exception as exc:  # noqa: BLE001  HTTPError carries the status code
            status[name] = getattr(exc, "code", type(exc).__name__)
    status["local_files"] = sorted(p.name for p in DIR.glob("*")) if DIR.exists() else []
    return status


def paragraphs(path: Path, limit: int | None = None) -> Iterator[dict]:
    import zipfile

    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as archive:
            inner = archive.namelist()[0]
            with archive.open(inner) as handle:
                for n, line in enumerate(handle):
                    if limit and n >= limit:
                        return
                    yield json.loads(line)
    else:
        with path.open() as handle:
            for n, line in enumerate(handle):
                if limit and n >= limit:
                    return
                yield json.loads(line)


def mention_rows(split: str, doc_index: int, p: dict) -> list[dict]:
    """Expand a paragraph into mention rows. Offsets are NOT in the data: we record how many
    times the surface string occurs in the context (0 = surface not found verbatim)."""
    rows = []
    for surface, qids in p.get("mention2entity", {}).items():
        occurrences = len(re.findall(re.escape(surface), p.get("context", "")))
        types = sorted({t for q in qids for t in p.get("entity2type", {}).get(q, [])})
        rows.append({"split": split, "paragraph": f"{split}:{doc_index}", "surface": surface, "key": normalize_surface(surface),
                     "qids": list(qids), "n_qids": len(qids), "types": types, "n_types": len(types),
                     "string_occurrences": occurrences, "context_chars": len(p.get("context", ""))})
    return rows


def load_rows(train_lines: int | None) -> list[dict]:
    rows: list[dict] = []
    for split in ("test_seen", "test_unseen", "train"):
        path = DIR / FILES[split]
        if not path.exists():
            continue
        for i, p in enumerate(paragraphs(path, train_lines if split == "train" else None)):
            rows += mention_rows(split, i, p)
    return rows


def audit(rows: list[dict]) -> dict:
    by_split = defaultdict(list)
    for r in rows:
        by_split[r["split"]].append(r)
    out: dict = {}
    for split, rs in by_split.items():
        surface_targets: dict[str, set] = defaultdict(set)
        entity_paragraphs: dict[str, set] = defaultdict(set)
        type_count = Counter()
        for r in rs:
            surface_targets[r["key"]].update(r["qids"])
            for q in r["qids"]:
                entity_paragraphs[q].add(r["paragraph"])
            type_count.update(r["types"])
        out[split] = {
            "paragraphs": len({r["paragraph"] for r in rs}), "mention_entries": len(rs),
            "entries_with_multiple_qids": sum(r["n_qids"] > 1 for r in rs),
            "entries_with_multiple_types": sum(r["n_types"] > 1 for r in rs),
            "entries_without_type": sum(r["n_types"] == 0 for r in rs),
            "surface_not_found_verbatim": sum(r["string_occurrences"] == 0 for r in rs),
            "surface_occurs_more_than_once": sum(r["string_occurrences"] > 1 for r in rs),
            "ambiguous_surfaces (>=2 QIDs across split)": sum(len(v) > 1 for v in surface_targets.values()),
            "entities_in_>=2_paragraphs": sum(len(v) > 1 for v in entity_paragraphs.values()),
            "distinct_types": len(type_count), "types_used_once": sum(c == 1 for c in type_count.values()),
        }
    if "train" in by_split:
        train_entities = {q for r in by_split["train"] for q in r["qids"]}
        for split in ("test_seen", "test_unseen"):
            if split in by_split:
                rs = by_split[split]
                out[split]["entities_seen_in_loaded_train"] = round(sum(any(q in train_entities for q in r["qids"]) for r in rs) / len(rs), 4)
    return out


def stratified_sample(rows: list[dict], size: int, seed: int) -> tuple[list[dict], dict]:
    """Strata (a row can match several; first match wins in this priority order):
    ambiguous surface, rare type, multi-type, frequent surface, unseen-entity split, other."""
    rng = random.Random(seed)
    surface_targets: dict[str, set] = defaultdict(set)
    surface_freq, type_freq = Counter(), Counter()
    for r in rows:
        surface_targets[r["key"]].update(r["qids"])
        surface_freq[r["key"]] += 1
        type_freq.update(r["types"])
    freq_cut = sorted(surface_freq.values())[int(0.9 * (len(surface_freq) - 1))] if surface_freq else 0
    type_cut = sorted(type_freq.values())[int(0.1 * (len(type_freq) - 1))] if type_freq else 0

    def stratum(r: dict) -> str:
        if len(surface_targets[r["key"]]) > 1:
            return "ambiguous_surface"
        if r["types"] and min(type_freq[t] for t in r["types"]) <= type_cut:
            return "rare_type"
        if r["n_types"] > 1:
            return "multi_type"
        if surface_freq[r["key"]] >= freq_cut:
            return "frequent_surface"
        if r["split"] == "test_unseen":
            return "unseen_entity"
        return "other"

    groups = defaultdict(list)
    for r in rows:
        groups[stratum(r)].append(r)
    quota = max(1, size // max(len(groups), 1))
    sample = []
    for name in sorted(groups):
        members = groups[name][:]
        rng.shuffle(members)
        sample += [{**m, "stratum": name} for m in members[:quota]]
    population = {k: round(len(v) / len(rows), 4) for k, v in groups.items()}
    drawn = Counter(s["stratum"] for s in sample)
    report = {"sample_size": len(sample), "strata_share_full": population,
              "strata_share_sample": {k: round(v / max(len(sample), 1), 4) for k, v in drawn.items()},
              "note": "Equal-quota strata deliberately over-sample ambiguous, rare-type and multi-type mentions; weight by strata_share_full / strata_share_sample to recover corpus-level estimates."}
    return sample, report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["check", "audit", "sample"])
    parser.add_argument("--train-lines", type=int, default=200_000)
    parser.add_argument("--size", type=int, default=3000)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    if args.command == "check":
        result = check()
        write_json(OUT / "wikiwiki" / "access_check.json", result)
        print(json.dumps(result, indent=1))
        sys.exit()
    rows = load_rows(args.train_lines)
    if not rows:
        sys.exit(f"BLOCKED: no WikiWiki files in {DIR}. Run `check`; see dataset_feasibility.md.")
    if args.command == "audit":
        result = audit(rows)
        write_json(OUT / "wikiwiki" / "audit.json", result)
        print(json.dumps(result, indent=1))
    else:
        sample, report = stratified_sample(rows, args.size, args.seed)
        write_jsonl(OUT / "wikiwiki" / f"sample_seed{args.seed}.jsonl", sample)
        write_json(OUT / "wikiwiki" / f"sample_seed{args.seed}_report.json", report)
        print(json.dumps(report, indent=1))
