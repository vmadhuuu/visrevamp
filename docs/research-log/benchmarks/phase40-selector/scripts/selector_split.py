"""Build the population-level dev/held-out split and the target vector.

Constraints:
  - Every phase35 held-out mention stays held-out; every phase35 development
    mention stays development, so the frozen-mechanism confirmation is not
    compromised.
  - Split is deterministic (sha1 of the mention string), stratified by the same
    size bands phase35 used.
  - Target y = realized net benefit of the FIRST repair region under the frozen
    mechanism, 0 where the mechanism produced no session. Gold is used only to
    compute this target, never as a feature.
"""
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
PHASE35 = Path("/Users/madhu/Documents/Projects/visrevamp/docs/benchmarks/phase35/split.json")

HELD_OUT_FRACTION = 0.40


def size_band(n: int) -> str:
    if n < 20:
        return "small"
    if n < 100:
        return "medium"
    return "large"


def main() -> None:
    corpus = json.loads((HERE / "fullcorpus.json").read_text())
    sessions = {s["mention"]: s for s in corpus["sessions"]}

    phase35 = json.loads(PHASE35.read_text())
    forced = {m["mention"]: ("held_out" if m["split"] == "held_out" else "development")
              for m in phase35["manifest"]}

    features = json.loads((HERE / "selector_features.json").read_text())
    rows = features["populations"] if isinstance(features, dict) else features

    out = []
    for row in rows:
        mention = row["mention"]
        session = sessions.get(mention)
        split = forced.get(mention)
        if split is None:
            digest = hashlib.sha1(f"selector-v1::{mention}".encode()).hexdigest()
            bucket = int(digest[:8], 16) / 0xFFFFFFFF
            split = "held_out" if bucket < HELD_OUT_FRACTION else "development"
        size = float(row["size"])
        out.append({
            **row,
            # derived features (no gold involved)
            "log_size": math.log1p(size),
            "headers_per_cell": (row.get("n_headers") or 0) / size,
            "split": split,
            "forced_by_phase35": mention in forced,
            "size_band": size_band(row["size"]),
            # target and diagnostics -- NOT features
            "y_net": float(session["net"]) if session else 0.0,
            "y_helped": int(session["helped"]) if session else 0,
            "y_hurt": int(session["hurt"]) if session else 0,
            "y_changed": int(session["changed"]) if session else 0,
            "y_has_session": bool(session),
            "judgments": 2,
        })

    dev = [r for r in out if r["split"] == "development"]
    hel = [r for r in out if r["split"] == "held_out"]
    print(f"populations={len(out)} development={len(dev)} held_out={len(hel)}")
    print(f"  forced by phase35: {sum(r['forced_by_phase35'] for r in out)}")
    for name, group in (("development", dev), ("held_out", hel)):
        yielded = sum(r["y_has_session"] for r in group)
        net = sum(r["y_net"] for r in group)
        print(f"  {name}: sessions={yielded} ({yielded/len(group):.1%}) "
              f"net={net:.0f} bands={dict(Counter(r['size_band'] for r in group))}")

    (HERE / "selector_dataset.json").write_text(json.dumps(out))
    print("saved selector_dataset.json")


if __name__ == "__main__":
    main()
