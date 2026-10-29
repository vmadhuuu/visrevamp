"""Phase 46: train HarmonyGNN (self-supervised) and HeroFilter (supervised) on DEVELOPMENT."""
import json, pickle, time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from phase46_data import apply_standardiser, build, eigen, load_all, standardiser
from phase46_models import HarmonyGNN, HeroFilter, difficulty_mask

HERE = Path(__file__).parent
DEVICE = torch.device("cpu")


def evidence_features(graph):
    """HeroFilter is supervised and conditions on the reviewer evidence through its inputs."""
    n, x = graph["n"], graph["x"]
    z = F.normalize(x, dim=1)
    pos = F.normalize(z[graph["positives"]].mean(0, keepdim=True), dim=1)
    to_pos = (z @ pos.T).squeeze(1)
    if graph["negatives"]:
        neg = F.normalize(z[graph["negatives"]].mean(0, keepdim=True), dim=1)
        to_neg = (z @ neg.T).squeeze(1)
    else:
        to_neg = torch.zeros(n)
    is_pos = torch.zeros(n); is_pos[graph["positives"]] = 1.0
    is_neg = torch.zeros(n)
    if graph["negatives"]:
        is_neg[graph["negatives"]] = 1.0
    return torch.cat([x, is_pos[:, None], is_neg[:, None],
                      to_pos[:, None], to_neg[:, None]], dim=1)


def train_harmony(graphs, *, epochs=60, warmup=10, ratio=0.5, exploitation=0.5,
                  momentum=0.996, lr=1e-3, channels=128, seed=0, log=print):
    torch.manual_seed(seed)
    generator = torch.Generator().manual_seed(seed)
    model = HarmonyGNN(graphs[0]["x"].shape[1], channels=channels, momentum=momentum).to(DEVICE)
    optimiser = torch.optim.AdamW(model.student.parameters(), lr=lr, weight_decay=1e-4)
    difficulty = {g["mention"]: None for g in graphs}
    order = np.arange(len(graphs))
    history = []
    for epoch in range(epochs):
        np.random.default_rng(seed + epoch).shuffle(order)
        total, count = 0.0, 0
        for index in order:
            g = graphs[index]
            use = None if epoch < warmup else difficulty[g["mention"]]
            mask = difficulty_mask(g["n"], ratio, use, exploitation, generator)
            student, teacher = model(g["x"], g["edge_index"], g["edge_weight"], g["degree"], mask)
            per_node = ((student - teacher) ** 2).sum(1)
            loss = per_node.mean()                                    # Eqn 2
            optimiser.zero_grad(); loss.backward()
            torch.nn.utils.clip_grad_norm_(model.student.parameters(), 1.0)
            optimiser.step()
            model.update_teacher()                                    # Eqn 1
            difficulty[g["mention"]] = per_node.detach()              # Eqn 16
            total += float(loss.detach()); count += 1
        history.append(total / count)
        if epoch % 20 == 0 or epoch == epochs - 1:
            log(f"    harmony epoch {epoch:3d}  loss {total / count:.5f}")
    return model, history


def train_herofilter(graphs, eigens, *, epochs=60, lr=1e-3, hidden=128, patch=8, order=3,
                     seed=0, log=print):
    torch.manual_seed(seed)
    in_dim = evidence_features(graphs[0]).shape[1]
    model = HeroFilter(in_dim, hidden=hidden, patch=patch, order=order).to(DEVICE)
    optimiser = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    inputs = [evidence_features(g) for g in graphs]
    indices = np.arange(len(graphs))
    history = []
    for epoch in range(epochs):
        np.random.default_rng(seed + epoch).shuffle(indices)
        total, count = 0.0, 0
        for i in indices:
            g, (values, vectors) = graphs[i], eigens[i]
            _, logits = model(inputs[i], values, vectors)
            loss = F.binary_cross_entropy_with_logits(logits, g["after_ok"])
            optimiser.zero_grad(); loss.backward(); optimiser.step()
            total += float(loss.detach()); count += 1
        history.append(total / count)
        if epoch % 20 == 0 or epoch == epochs - 1:
            log(f"    herofilter epoch {epoch:3d}  loss {total / count:.5f}")
    return model, history, inputs


def main():
    cache, feats, split = load_all()
    dev = [m for m in cache if split.get(m) == "development" and m in feats]
    print(f"development populations with features: {len(dev)}", flush=True)
    graphs = [build(m, cache, feats) for m in dev]
    mean, std = standardiser(graphs)
    graphs = apply_standardiser(graphs, mean, std)
    torch.save({"mean": mean, "std": std}, HERE / "phase46_standardiser.pt")

    started = time.time()
    print("training HarmonyGNN (self-supervised, no gold)...", flush=True)
    harmony, harmony_history = train_harmony(graphs, log=lambda s: print(s, flush=True))
    torch.save(harmony.state_dict(), HERE / "phase46_harmony.pt")
    print(f"  done in {time.time() - started:.0f}s", flush=True)

    started = time.time()
    print("precomputing eigendecompositions...", flush=True)
    eigens = [eigen(g) for g in graphs]
    print("training HeroFilter (supervised on development labels)...", flush=True)
    hero, hero_history, _ = train_herofilter(graphs, eigens, log=lambda s: print(s, flush=True))
    torch.save(hero.state_dict(), HERE / "phase46_hero.pt")
    print(f"  done in {time.time() - started:.0f}s", flush=True)

    (HERE / "phase46_training.json").write_text(json.dumps(
        {"n_development": len(dev), "epochs_harmony": 60, "epochs_hero": 60,
         "note": "the paper trains 200 epochs on ONE graph (200 updates); we batch over 555 graphs, so 60 epochs is 33,300 updates",
         "harmony_loss": harmony_history,
         "hero_loss": hero_history}, indent=2))
    print("saved models and phase46_training.json")


if __name__ == "__main__":
    main()
