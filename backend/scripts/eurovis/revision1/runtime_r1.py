"""Revision 1: runtime and model cost of O (original code) and R (revised code), from the live inference logs.

Only the held-out revision-1 cases were inferred live under BOTH conditions (O on the development cases is the first
evaluation's run, measured on another day), so the matched comparison is over those. Fidelity (R only) and the
recovery pass (R only; its searches are Wikidata, its re-selection is counted in R's P2 calls) are reported apart.
mammotab-lincoln's R stage times come from its retry after a provider failure (only the unrecorded keys were asked), so
its timings are excluded from the matched timing totals; its token counts are the sum of both attempts as metered.

    cd backend && .venv/bin/python -I scripts/eurovis/revision1/runtime_r1.py
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from common import dump  # noqa: E402

REVISION = HERE.parents[2].parent / "evaluation" / "eurovis" / "revision1"
HELD_OUT = json.loads((REVISION / "protocol.json").read_text())["splits"]["held_out_revision1"]["cases"]
RETRIED = {"mammotab-lincoln"}


def log(cond: str) -> dict:
    return json.loads((REVISION / "recorded" / cond / "usage" / "infer-log.json").read_text())


def main() -> None:
    out: dict = {"note": __doc__.split("\n\n")[1].replace("\n", " "), "matched_held_out": {}, "R_all_cases": {}}
    for cond in ("O", "R"):
        d = log(cond)
        seconds: dict[str, float] = defaultdict(float)
        tokens: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        calls = 0.0
        occ = 0
        for case_id, c in d["cases"].items():
            if case_id not in HELD_OUT:
                continue
            occ += c["occurrences"]
            if case_id not in RETRIED:
                for stage, s in c["timing_seconds"].items():
                    seconds[stage] += s
            for stage, t in (c.get("tokens") or {}).items():
                for k, v in t.items():
                    if isinstance(v, (int, float)):
                        tokens[stage][k] += v
                calls += t.get("calls", 0)
        out["matched_held_out"][cond] = {"cases": len([k for k in d["cases"] if k in HELD_OUT]), "occurrences": occ,
                                         "seconds_by_stage_excluding_retried": {k: round(v, 1) for k, v in seconds.items()},
                                         "seconds_total_excluding_retried": round(sum(seconds.values()), 1),
                                         "model_calls": calls, "tokens_by_stage": {k: {m: int(n) for m, n in v.items() if m != "seconds"} for k, v in tokens.items()},
                                         "tokens_total": {m: int(sum(v.get(m, 0) for v in tokens.values())) for m in ("input_tokens", "output_tokens", "reasoning_tokens")}}
    r = log("R")
    out["R_all_cases"] = {"cases": len(r["cases"]), "errors": r["errors"],
                          "recovery_runs": sum(c["run"].get("recovery_runs", 0) for c in r["cases"].values()),
                          "recovered": sum(c["run"].get("recovered", 0) for c in r["cases"].values()),
                          "fidelity_seconds": round(sum(c["timing_seconds"].get("fidelity", 0) for c in r["cases"].values()), 1),
                          "fidelity_tokens": {m: int(sum((c.get("tokens") or {}).get("fidelity", {}).get(m, 0) for c in r["cases"].values()))
                                              for m in ("calls", "input_tokens", "output_tokens", "reasoning_tokens")}}
    api = REVISION / "raw" / "api_checks.json"
    if api.is_file():
        checks = json.loads(api.read_text())
        out["p3"] = [{"case": c, "item": b["item"], "seconds": b.get("p3_seconds")} for c, v in checks.items() for b in v.get("boundaries", []) if b.get("p3_seconds")]
    dump(REVISION / "summary" / "runtime.json", out)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
