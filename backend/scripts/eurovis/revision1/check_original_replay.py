"""Check that the original evaluation still replays byte for byte under the original-code overlay.

Runs scripts/eurovis/replay.py's tables with the overlay installed, writing to a scratch directory, and compares
each predictions file with the published evaluation/eurovis/raw/predictions_*.jsonl. Offline; reads no gold."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from original_overlay import BACKEND, install  # noqa: E402

install()
sys.path.insert(0, str(HERE.parent))
import common  # noqa: E402
import replay  # noqa: E402

out = Path(tempfile.mkdtemp(prefix="revision1-original-replay-"))
replay.RAW = out
replay.SUMMARY = out
replay.main()
report = {}
for name in ("predictions_A", "predictions_B", "predictions_B_run2", "dev_predictions_A", "dev_predictions_B"):
    a, b = (common.RAW / f"{name}.jsonl").read_bytes(), (out / f"{name}.jsonl").read_bytes()
    report[name] = {"published_sha256": hashlib.sha256(a).hexdigest()[:16], "replayed_sha256": hashlib.sha256(b).hexdigest()[:16], "identical": a == b}
print(json.dumps(report, indent=1))
target = BACKEND.parent / "evaluation" / "eurovis" / "revision1" / "summary"
target.mkdir(parents=True, exist_ok=True)
(target / "original_replay_check.json").write_text(json.dumps(report, indent=1) + "\n")
sys.exit(0 if all(v["identical"] for v in report.values()) else 1)
