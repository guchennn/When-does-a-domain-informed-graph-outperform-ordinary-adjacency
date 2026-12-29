"""Small CPU illustration of the 24-condition design on artificial, non-geographic grids.

The mock deliberately reduces epochs, sample sizes and replicates. No observation from
either event is loaded. Numerical agreement with a fitted city model is not expected.
"""

from pathlib import Path
import csv

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

OUT = Path(__file__).resolve().parents[1] / "generated"


def artificial(seed):
    random = np.random.default_rng(seed)
    row, col = np.indices((20, 24))
    row, col = row.ravel(), col.ravel()
    n = len(col)
    attributes = random.normal(size=(n, 18)).astype("float32")
    parent = np.maximum(0, np.arange(n) - 1)
    parent[col % 4 == 0] = -1
    signal = np.where(parent >= 0, attributes[parent, 0], 0)
    eta = -2.8 + 0.4 * attributes[:, 1] + 0.75 * signal
    # Fix the artificial class totals so all three 1:10 banks can be drawn.
    latent = eta + random.logistic(size=n)
    labels = np.zeros(n, dtype=bool)
    for candidates, total in ((np.flatnonzero(row < 12), 16), (np.flatnonzero(row >= 14), 8)):
        labels[candidates[np.argsort(latent[candidates])[-total:]]] = True
    return row, col, attributes, parent, labels


def graphs(ids, row, col, parent):
    dr = abs(row[ids, None] - row[ids])
    dc = abs(col[ids, None] - col[ids])
    adj = np.maximum(dc, dr) == 1
    d8 = parent[ids, None] == ids
    assert np.all(~d8 | adj)
    depth = np.zeros(len(ids), dtype=int)
    for i, incoming in enumerate(d8):
        if incoming.any():
            depth[i] = min(2, depth[incoming].max() + 1)
    return {"Own": np.zeros_like(d8), "Adj": adj, "D8": d8}, depth


def matrix(edges, fixed):
    a = torch.tensor(edges, dtype=torch.float32)
    if fixed:
        a += torch.eye(len(a))
    return a / a.sum(dim=1, keepdim=True).clamp_min(1)


class RankingNet(nn.Module):
    def __init__(self, d, fixed):
        super().__init__()
        self.fixed = fixed
        self.hidden = nn.Linear(2 * d, 32)
        self.second = nn.Linear(32 if fixed else 64, 32)
        self.out = nn.Linear(32, 1)

    def forward(self, x, a):
        state = F.relu(self.hidden(torch.cat([x, a @ x], dim=1)))
        if not self.fixed:
            state = torch.cat([state, a @ state], dim=1)
        return self.out(F.relu(self.second(state))).flatten()


def fit(train, test, features, ids, target, fixed, edge_train, edge_test, seed):
    torch.manual_seed(seed)
    seen = features[train[ids]]
    z = torch.tensor((features - seen.mean(0)) / seen.std(0).clip(min=1e-6))
    model = RankingNet(z.shape[1], fixed)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.001, weight_decay=0.0001)
    y = torch.tensor(target, dtype=torch.float32)
    weights = 0.5 * (y / y.sum() + (1 - y) / (1 - y).sum())
    a = matrix(edge_train, fixed)
    for _ in range(8):
        logits = model(z[train], a)[ids]
        loss = F.binary_cross_entropy_with_logits(
            logits, y, weight=weights, reduction="sum"
        )
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
    with torch.no_grad():
        return model(z[test], matrix(edge_test, fixed)).numpy()


def evaluate(score, positive, banks):
    reported = score[positive]
    t = (reported[None, :] >= reported[:, None]).sum(axis=1)
    f = (score[~positive][None, :] >= reported[:, None]).sum(axis=1)
    w = 10 * len(reported) / (~positive).sum()
    sampled = [t / (t + (score[b][None, :] >= reported[:, None]).sum(1)) for b in banks]
    return np.stack((t / (t + f), t / (t + w * f), np.mean(sampled, axis=0)))


def main():
    torch.set_num_threads(1)
    rows = []
    for region in range(2):
        seed = 437 + region
        r, c, x, upstream, label = artificial(seed)
        train, test = np.flatnonzero(r < 12), np.flatnonzero(r >= 14)
        train_graph, _ = graphs(train, r, c, upstream)
        test_graph, depth = graphs(test, r, c, upstream)
        rng = np.random.default_rng(seed)
        pos = label[test]
        assert 0 < pos.sum() * 10 <= (~pos).sum()
        banks = [
            rng.choice(np.flatnonzero(~pos), 10 * pos.sum(), replace=False)
            for _ in range(3)
        ]
        available = np.flatnonzero(label[train])
        for budget in [6, len(available)]:
            observed = rng.choice(available, budget, replace=False)
            other = rng.choice(
                np.setdiff1d(np.arange(len(train)), observed), 100, replace=False
            )
            ids = np.concatenate([observed, other])
            target = np.arange(len(ids)) < budget
            for width in (14, 16, 18):
                for family in ("FF", "SAGE"):
                    output = {}
                    for key in train_graph:
                        scores = fit(
                            train,
                            test,
                            x[:, :width],
                            ids,
                            target,
                            family == "FF",
                            train_graph[key],
                            test_graph[key],
                            seed,
                        )
                        output[key] = evaluate(scores, pos, banks)
                    for first, second in (("D8", "Own"), ("Adj", "Own"), ("D8", "Adj")):
                        delta = 100 * (output[first] - output[second])
                        parts = np.stack(
                            [
                                delta[:, depth[pos] == g].sum(1) / pos.sum()
                                for g in range(3)
                            ]
                        )
                        np.testing.assert_allclose(
                            parts.sum(0), delta.mean(1), atol=1e-12
                        )
                        for j, metric in enumerate(("equal", "weighted", "sampled")):
                            rows.append(
                                [
                                    region,
                                    budget,
                                    width,
                                    family,
                                    first,
                                    second,
                                    metric,
                                    delta[j].mean(),
                                    *parts[:, j],
                                ]
                            )
    OUT.mkdir(exist_ok=True)
    with (OUT / "mock_city.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(
            "artificial_grid budget features predictor candidate reference metric delta_pp L0 L1 L2plus".split()
        )
        writer.writerows(rows)
    assert len(rows) == 216
    print(
        "Mock illustration: 72 network fits and 216 additive checks on two artificial grids."
    )


if __name__ == "__main__":
    main()
