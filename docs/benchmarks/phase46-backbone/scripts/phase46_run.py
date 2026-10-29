"""Phase 46: development tau selection, freeze, confirmatory held-out run, paired statistics."""
import json, time
from pathlib import Path

import numpy as np
import torch

from phase46_data import apply_standardiser, build, load_all, standardiser
from phase46_eval import evaluate, summarise
from phase46_models import HarmonyGNN, HeroFilter
from phase46_train import evidence_features

HERE = Path(__file__).parent
TAUS = [0.0, 0.5, 0.7, 0.9]
RNG = np.random.default_rng(46)
METHODS = ["poisson_hybrid", "harmony_gnn", "hero_filter"]


def load_models(feature_dim, evidence_dim):
    harmony = HarmonyGNN(feature_dim, channels=128)
    harmony.load_state_dict(torch.load(HERE / "phase46_harmony.pt"))
    harmony.eval()
    hero = HeroFilter(evidence_dim, hidden=128, patch=8, order=3)
    hero.load_state_dict(torch.load(HERE / "phase46_hero.pt"))
    hero.eval()
    return harmony, hero


def main():
    cache, feats, split = load_all()
    dev = [m for m in cache if split.get(m) == "development" and m in feats]
    held = [m for m in cache if split.get(m) == "held_out" and m in feats]
    stats = torch.load(HERE / "phase46_standardiser.pt")
    mean, std = stats["mean"], stats["std"]
    probe = build(dev[0], cache, feats); probe["x"] = (probe["x"] - mean) / std
    harmony, hero = load_models(probe["x"].shape[1], evidence_features(probe).shape[1])
    print(f"development {len(dev)}  held-out {len(held)}")

    # ---------------------------------------------- development: select tau only
    print("\ndevelopment tau selection (one-sided model-dominance gate)")
    print(f"{'tau':>6}{'harmony net':>14}{'harmony harm':>14}{'hero net':>12}{'hero harm':>12}")
    grid = {}
    for tau in TAUS:
        rows, meta, _ = evaluate(dev, cache, feats, harmony, hero, mean, std, tau, tau)
        h = summarise(rows["harmony_gnn"], meta)
        f = summarise(rows["hero_filter"], meta)
        grid[str(tau)] = {"harmony": h, "hero": f}
        print(f"{tau:6.1f}{h['net']:14d}{h['harm_rate']:14.4f}{f['net']:12d}{f['harm_rate']:12.4f}")
        if tau == TAUS[0]:
            base_dev = summarise(rows["poisson_hybrid"], meta)
            print(f"{'ref':>6}{base_dev['net']:14d}{base_dev['harm_rate']:14.4f}")
    cap = base_dev["harm_rate"]
    def pick(key):
        ok = [t for t in TAUS if grid[str(t)][key]["harm_rate"] <= cap + 1e-12]
        pool = ok or TAUS
        return max(pool, key=lambda t: grid[str(t)][key]["net"])
    tau_h, tau_f = pick("harmony"), pick("hero")
    print(f"\nFROZEN on development: tau_harmony={tau_h}  tau_hero={tau_f}"
          f"   (rule: max net subject to harm rate <= reference {cap:.4f})")

    # ---------------------------------------------- confirmatory held-out, single pass
    print("\n=== CONFIRMATORY HELD-OUT (single pass, no retuning) ===")
    rows, meta, runtime = evaluate(held, cache, feats, harmony, hero, mean, std, tau_h, tau_f)
    report = {"tau_harmony": tau_h, "tau_hero": tau_f, "development_grid": grid,
              "development_reference": base_dev, "runtime_ms": runtime,
              "n_development": len(dev), "n_held_out": len(held), "held_out": {}}
    header = (f"{'method':18s}{'newly':>8}{'broken':>8}{'net':>7}{'harm':>9}{'prec':>9}"
              f"{'recall':>9}{'corpus F1':>12}{'ms/pop':>9}")
    print(header)
    for m in METHODS:
        s = summarise(rows[m], meta)
        report["held_out"][m] = s
        print(f"{m:18s}{s['newly_correct']:8d}{s['broken']:8d}{s['net']:7d}{s['harm_rate']:9.4f}"
              f"{s['precision']:9.4f}{s['recall_recoverable']:9.4f}{s['f1']:12.4f}"
              f"{runtime[m]:9.2f}")

    # ---------------------------------------------- strata
    print("\nstrata (held-out)")
    strata = {
        "homogeneous": [i for i, x in enumerate(meta) if not x["heterogeneous"]],
        "heterogeneous": [i for i, x in enumerate(meta) if x["heterogeneous"]],
        "one_sided": [i for i, x in enumerate(meta) if x["one_sided"]],
        "two_sided": [i for i, x in enumerate(meta) if not x["one_sided"]],
    }
    report["strata"] = {}
    for name, subset in strata.items():
        report["strata"][name] = {}
        print(f"  {name} (n={len(subset)})")
        for m in METHODS:
            s = summarise(rows[m], meta, subset)
            report["strata"][name][m] = s
            print(f"    {m:18s} net={s['net']:6d} harm={s['harm_rate']:.4f} "
                  f"recall={s['recall_recoverable']:.4f}")

    # ---------------------------------------------- paired bootstrap / non-inferiority
    print("\npaired bootstrap vs poisson_hybrid + R1 (2000 resamples)")
    base = np.array([r["net"] for r in rows["poisson_hybrid"]], dtype=float)
    report["paired"] = {}
    for m in METHODS[1:]:
        delta = np.array([r["net"] for r in rows[m]], dtype=float) - base
        draws = np.array([delta[RNG.integers(0, len(delta), len(delta))].sum()
                          for _ in range(2000)])
        margin = -0.05 * abs(base.sum())
        report["paired"][m] = {
            "observed": float(delta.sum()),
            "ci95": [float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))],
            "p_worse": float((draws < 0).mean()),
            "non_inferior_5pct": bool(np.percentile(draws, 2.5) > margin),
            "non_inferiority_margin": float(margin),
            "better": int((delta > 0).sum()), "worse": int((delta < 0).sum()),
            "tied": int((delta == 0).sum())}
        p = report["paired"][m]
        print(f"  {m:18s} net diff {p['observed']:+7.0f}  95% CI "
              f"[{p['ci95'][0]:+.0f}, {p['ci95'][1]:+.0f}]  P(worse)={p['p_worse']:.3f}  "
              f"better/worse {p['better']}/{p['worse']}  "
              f"non-inferior(5%)={'yes' if p['non_inferior_5pct'] else 'NO'}")
    report["per_population"] = [
        {"mention": meta[i]["mention"], **{m: rows[m][i]["net"] for m in METHODS},
         "one_sided": meta[i]["one_sided"], "heterogeneous": meta[i]["heterogeneous"]}
        for i in range(len(meta))]
    (HERE / "phase46_results.json").write_text(json.dumps(report, indent=2, default=float))
    print("\nsaved phase46_results.json")


if __name__ == "__main__":
    main()
