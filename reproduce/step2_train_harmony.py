#!/usr/bin/env python
"""Step 2 - train the HarmonyGNN encoder, self-supervised, on DEVELOPMENT populations only.

No gold annotation labels are used at any point: the objective is the teacher-student latent
prediction loss of Eqn 2, and the teacher is an EMA of the student (Eqn 1). Masking follows the
+Prob node-difficulty schedule (Eqns 16-17) after a random warm-up.

Training budget: the paper runs 200 epochs on ONE graph (200 updates). We batch over 555 graphs,
so 60 epochs is 33,300 updates -- already far more optimisation than the paper's setting.

Runtime: ~25 min on CPU.  Output: harmony.pt, standardiser.pt, training.json
"""
import argparse, json, time
from pathlib import Path

import numpy as np
import torch

from data import apply_standardiser, build, load_cache, load_split, standardiser
from harmony_gnn import HarmonyGNN, difficulty_mask

HERE = Path(__file__).resolve().parent


def train(graphs, *, epochs, warmup, ratio, exploitation, momentum, lr, channels, seed):
    torch.manual_seed(seed)
    generator = torch.Generator().manual_seed(seed)
    model = HarmonyGNN(graphs[0]["x"].shape[1], channels=channels, momentum=momentum)
    optimiser = torch.optim.AdamW(model.student.parameters(), lr=lr, weight_decay=1e-4)
    difficulty = {g["mention"]: None for g in graphs}
    order, history = np.arange(len(graphs)), []
    for epoch in range(epochs):
        np.random.default_rng(seed + epoch).shuffle(order)
        total = 0.0
        for index in order:
            g = graphs[index]
            use = None if epoch < warmup else difficulty[g["mention"]]
            mask = difficulty_mask(g["n"], ratio, use, exploitation, generator)
            student, teacher = model(g["x"], g["edge_index"], g["edge_weight"],
                                     g["degree"], mask)
            per_node = ((student - teacher) ** 2).sum(1)
            loss = per_node.mean()                                    # Eqn 2
            optimiser.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.student.parameters(), 1.0)
            optimiser.step()
            model.update_teacher()                                    # Eqn 1
            difficulty[g["mention"]] = per_node.detach()              # Eqn 16
            total += float(loss.detach())
        history.append(total / len(graphs))
        if epoch % 10 == 0 or epoch == epochs - 1:
            print(f"  epoch {epoch:3d}  loss {history[-1]:.5f}", flush=True)
    return model, history


def main(args):
    cache, split = load_cache(args.cache), load_split(args.split)
    dev = [m for m in cache if split.get(m) == "development"]
    print(f"development populations: {len(dev)}  "
          f"nodes: {sum(len(cache[m]['ids']) for m in dev)}")
    graphs = [build(m, cache) for m in dev]
    mean, std = standardiser(graphs)
    graphs = apply_standardiser(graphs, mean, std)
    args.out.mkdir(parents=True, exist_ok=True)
    torch.save({"mean": mean, "std": std}, args.out / "standardiser.pt")

    started = time.time()
    model, history = train(graphs, epochs=args.epochs, warmup=args.warmup, ratio=args.ratio,
                           exploitation=args.exploitation, momentum=args.momentum,
                           lr=args.lr, channels=args.channels, seed=args.seed)
    torch.save(model.state_dict(), args.out / "harmony.pt")
    (args.out / "training.json").write_text(json.dumps(
        {"loss": history, "epochs": args.epochs, "warmup": args.warmup, "ratio": args.ratio,
         "exploitation": args.exploitation, "momentum": args.momentum, "lr": args.lr,
         "channels": args.channels, "seed": args.seed,
         "n_development": len(dev), "seconds": time.time() - started}, indent=2))
    print(f"done in {time.time() - started:.0f}s; loss {history[0]:.2f} -> {history[-1]:.2f}")
    if history[-1] > history[0]:
        print("WARNING: loss did not decrease -- check the stability fix in harmony_gnn.py")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path, default=HERE / "artifacts/cache.pkl")
    p.add_argument("--split", type=Path, default=HERE / "split.json")
    p.add_argument("--out", type=Path, default=HERE / "artifacts")
    p.add_argument("--epochs", type=int, default=60)
    p.add_argument("--warmup", type=int, default=10)
    p.add_argument("--ratio", type=float, default=0.5)          # R in Sec 2.2.5
    p.add_argument("--exploitation", type=float, default=0.5)   # r in Eqn 17
    p.add_argument("--momentum", type=float, default=0.996)     # alpha in Eqn 1
    p.add_argument("--lr", type=float, default=1e-3)
    p.add_argument("--channels", type=int, default=128)         # C in Eqn 8
    p.add_argument("--seed", type=int, default=0)
    main(p.parse_args())
