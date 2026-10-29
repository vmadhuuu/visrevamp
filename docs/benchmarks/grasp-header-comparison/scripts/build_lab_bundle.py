"""Build grasp_lab_bundle.tar.gz: everything the lab GPU server needs, and no reference labels.

Contents: the three pilot inputs (B and B2 share pilot_baseline_rerun.jsonl), one prompt-check
input with its published trace, the published GRASP config (unchanged), the lab runner and KG
proxy, LAB_PROMPT.md, and SHA256SUMS. A guard refuses to build if any bundled file mentions a
reference-label field.

Usage (from backend/): .venv/bin/python ../docs/benchmarks/grasp-header-comparison/scripts/build_lab_bundle.py
"""

from __future__ import annotations

import hashlib
import shutil
import tarfile
from pathlib import Path

OUT = Path("data/mammotab25/analysis/grasp-header-comparison-v1")
GRASP = Path("data/mammotab25/external_baselines/adfr_grasp_published")
LAB = Path("../docs/benchmarks/grasp-header-comparison/scripts/lab")
PROMPT_CHECK_RECORD = 7654  # first trace in the published start-6k shard
FORBIDDEN = ("gold", "accepted_uris", "official_label", "label_state", "ground_truth", "baseline_correct")


def main() -> None:
    root = OUT / "grasp_lab_bundle"
    shutil.rmtree(root, ignore_errors=True)
    files = {
        "inputs/pilot_baseline_rerun.jsonl": OUT / "pilot_baseline_rerun.jsonl",
        "inputs/pilot_headers.jsonl": OUT / "pilot_headers.jsonl",
        "config/published_config.json": GRASP / "source/target_mammotab_2025.qwen3-next-80B-A3B-semtab2025.start-6k.config.json",
        "reference/published_trace_record_7654.json": OUT / "published_trace_record_7654.json",
        "tools/run_lab.py": LAB / "run_lab.py",
        "tools/kg_proxy.py": LAB / "kg_proxy.py",
        "LAB_PROMPT.md": LAB / "LAB_PROMPT.md",
    }
    for target, source in files.items():
        (root / target).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, root / target)
    with (GRASP / "published_inputs/target_mammotab_2025.jsonl").open() as handle:
        line = next(text for index, text in enumerate(handle) if index == PROMPT_CHECK_RECORD)
    (root / "inputs/prompt_check.jsonl").write_text(line)
    bundled = sorted(p for p in root.rglob("*") if p.is_file())
    for path in bundled:
        if path.suffix in (".jsonl", ".json"):
            text = path.read_text()
            assert not any(word in text for word in FORBIDDEN), f"reference-label field in {path}"
    sums = "".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(root).as_posix()}\n" for p in bundled
    )
    (root / "SHA256SUMS").write_text(sums)
    archive = OUT / "grasp_lab_bundle.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(root, arcname="grasp_lab_bundle")
    print(archive.resolve(), f"{archive.stat().st_size / 1e6:.1f} MB")
    print(sums)


if __name__ == "__main__":
    main()
