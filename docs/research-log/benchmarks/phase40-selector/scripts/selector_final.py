"""Consolidate every number the report needs, including the honest simple-rule check."""
import json
import numpy as np
from pathlib import Path
from selector_fit import FAMILIES, K_VALUES, cumulative_net, matrix, rank_by

HERE = Path(__file__).parent
rows = json.loads((HERE / "selector_dataset.json").read_text())
hel = [r for r in rows if r["split"] == "held_out"]
report = json.loads((HERE / "selector_report.json").read_text())
simple = json.loads((HERE / "selector_simple.json").read_text())
diag = json.loads((HERE / "selector_diagnostics.json").read_text())
rand = report["held_out_random"]

# the rule development actually froze, vs the one that only looks good post hoc
extra = {}
for spec in ("n_headers:desc", "pred_agreement_mean:asc"):
    name, tag = spec.rsplit(":", 1)
    sign = 1.0 if tag == "desc" else -1.0
    order = rank_by(hel, sign * matrix(hel, [name])[:, 0])
    extra[spec] = {str(k): v for k, v in cumulative_net(hel, order, K_VALUES).items()}

curves = dict(report["held_out_curves"])
curves["simple_frozen_on_development(n_headers desc)"] = extra["n_headers:desc"]
curves["simple_post_hoc_NOT_VALID(pred_agreement asc)"] = extra["pred_agreement_mean:asc"]
curves["seed_averaged_NOT_ENDORSED_by_development"] = simple["ensemble_held_out"]

print(f"{'selector':52s}" + "".join(f"{k:>7}" for k in K_VALUES))
for name, c in curves.items():
    print(f"{name:52s}" + "".join(f"{c[str(k)]:7.0f}" for k in K_VALUES))
print(f"{'random mean':52s}" + "".join(f"{rand[str(k)]['mean']:7.1f}" for k in K_VALUES))

print("\nsignificance vs random (z = (selector - random mean) / random sd)")
sig = {}
for name, c in curves.items():
    zs = {str(k): (c[str(k)] - rand[str(k)]["mean"]) / rand[str(k)]["sd"] for k in K_VALUES}
    sig[name] = zs
    print(f"{name:52s}" + "".join(f"{zs[str(k)]:7.1f}" for k in K_VALUES))

print("\nrecovery of oracle headroom, frozen selector")
oracle = curves["oracle_ceiling"]
rec = {}
for k in K_VALUES:
    head = oracle[str(k)] - rand[str(k)]["mean"]
    rec[str(k)] = {n: (c[str(k)] - rand[str(k)]["mean"]) / head for n, c in curves.items()}
    print(f"  k={k:3d} headroom={head:6.1f}  learned={rec[str(k)]['learned_selector']:6.1%} "
          f"simple={rec[str(k)]['simple_frozen_on_development(n_headers desc)']:6.1%}")

payload = {"curves": curves, "random": rand, "z_vs_random": sig, "recovery": rec,
           "discrimination": diag["discrimination"], "concentration": diag["concentration"],
           "seed_sensitivity": diag["seed_sensitivity"],
           "seed_averaging_development_verdict": simple["seed_averaging_dev"],
           "simple_rule_development_ranking": dict(sorted(
               simple["simple_rule_dev_scores"].items(), key=lambda kv: -kv[1])[:10]),
           "ablations": report["ablations"], "model_selection": report["model_selection"],
           "top25": report["top25"], "failure_cases_top50": report["failure_cases_top50"],
           "n_development": report["n_development"], "n_held_out": report["n_held_out"]}
(HERE / "selector_final.json").write_text(json.dumps(payload, indent=2))
print("\nsaved selector_final.json")
