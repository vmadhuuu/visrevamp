"""Retrain HarmonyGNN after the stability fix. HeroFilter is unchanged and not retrained."""
import json, time
from pathlib import Path
import torch
from phase46_data import apply_standardiser, build, load_all, standardiser
from phase46_train import train_harmony

HERE = Path(__file__).parent
cache, feats, split = load_all()
dev = [m for m in cache if split.get(m) == "development" and m in feats]
graphs = [build(m, cache, feats) for m in dev]
mean, std = standardiser(graphs)
graphs = apply_standardiser(graphs, mean, std)
torch.save({"mean": mean, "std": std}, HERE / "phase46_standardiser.pt")
print(f"development populations: {len(dev)}", flush=True)
started = time.time()
model, history = train_harmony(graphs, log=lambda s: print(s, flush=True))
torch.save(model.state_dict(), HERE / "phase46_harmony.pt")
existing = json.loads((HERE / "phase46_training.json").read_text())
existing["harmony_loss"] = history
existing["harmony_diverged_before_fix"] = True
existing["harmony_fix"] = ("final LayerNorm on the encoder output + gradient clipping; the "
                           "unbounded residual stream of Eqns 12-13 made the student-teacher "
                           "gap self-amplifying under the EMA teacher")
(HERE / "phase46_training.json").write_text(json.dumps(existing, indent=2))
print(f"done in {time.time() - started:.0f}s; final loss {history[-1]:.4f}")
