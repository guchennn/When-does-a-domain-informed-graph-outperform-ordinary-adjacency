"""Synthetic operating check in the empirical regime of the city analyses.

The strong-signal logistic study (synthetic_diagnostic_validation_v1) used fully observed labels.
This generator keeps its horizontal four-cell chains, row-band spatial split and degree-preserving
rewiring, but adds the conditions of the city analyses: a weak upstream effect, recorded floods as
a reported subset of flooded cells, 100 revealed training positives with 2,000 unlabelled cells,
five revelation draws, the fixed-propagation network used for the cities, five grids per study in
the role of the five folds, and nine own-attribute refit seeds for a variance-matched reference.

Questions:
1. Do the reference comparisons separate useful chains from degree-preserving wrong edges when the
   gains are of the size observed in the cities?
2. How often does the group decomposition flag a group beyond the own-versus-own refit reference
   when the graph carries no signal (false flags), and when it does?
3. Does truncation still produce more adverse changes where support is removed?

Self-contained numpy implementation (the helper functions repeat the v1 definitions) so that many
grids can be fitted in parallel CPU processes. Test cells never enter training or selection.
"""

from __future__ import annotations

import argparse
import json
import os
import pickle
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CONFIG = {
    "protocol_id": "synthetic-pu-regime-v1-20261029",
    "grid_rows": 192,
    "grid_columns": 96,
    "train_rows": [0, 64],
    "validation_rows": [72, 120],
    "test_rows": [128, 192],
    "feature_count": 3,
    "label_intercept": -2.0,
    "own_coefficient": 0.5,
    "upstream_coefficients": [0.0, 0.5, 1.0],
    "report_probability": 0.25,
    "revealed_positives": 100,
    "unlabelled_cells": 2000,
    "trajectories": 5,
    "own_seeds": 9,
    "graph_seeds": 3,
    "grids_per_study": 5,
    "studies": 10,
    "network": {"hidden": 32, "dropout": 0.2, "learning_rate": 0.001, "weight_decay": 0.0001},
    "max_epochs": 250,
    "patience": 30,
    "null_draws": 2000,
    "base_seed": 7102901,
}
GROUPS = ("0", "1", "2")


# --- v1 definitions (synthetic_diagnostic_validation.py), repeated without heavy imports -------
def spatial_split(config: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    row, col = np.indices((config["grid_rows"], config["grid_columns"]))
    row, col = row.ravel(), col.ravel()
    split = np.full(len(row), -1, dtype=int)
    for code, name in enumerate(("train_rows", "validation_rows", "test_rows")):
        start, stop = config[name]
        split[(row >= start) & (row < stop)] = code
    return row, col, split


def isolated_edges(edges: np.ndarray, split: np.ndarray) -> np.ndarray:
    return edges[(split[edges[:, 0]] == split[edges[:, 1]]) & (split[edges[:, 0]] >= 0)]


def degree_preserving_rewire(edges: np.ndarray, split: np.ndarray,
                             rng: np.random.Generator) -> np.ndarray:
    result = edges.copy()
    for code in (0, 1, 2):
        indices = np.flatnonzero(split[result[:, 0]] == code)
        occupied = {tuple(edge) for edge in result[indices]}
        if len(indices) < 2:
            continue
        for _ in range(10 * len(indices)):
            i, j = rng.choice(indices, 2, replace=False)
            a, b = result[i]
            c, d = result[j]
            if a == d or c == b or (a, d) in occupied or (c, b) in occupied:
                continue
            occupied.remove((a, b))
            occupied.remove((c, d))
            occupied.update(((a, d), (c, b)))
            result[i, 1], result[j, 1] = d, b
    return result


def depth_groups(edges: np.ndarray, n: int) -> np.ndarray:
    """0: no incoming edge; 1: one hop without a two-hop path; 2: a path of at least two hops."""
    indegree = np.bincount(edges[:, 1], minlength=n)
    two_hop = np.zeros(n, bool)
    two_hop[edges[indegree[edges[:, 0]] > 0, 1]] = True
    return np.where(two_hop, "2", np.where(indegree > 0, "1", "0"))


def positive_terms(labels: np.ndarray, scores: np.ndarray) -> np.ndarray:
    """Per-positive AP terms (threshold includes ties) and background mid-ranks, as for cities."""
    positive, background = scores[labels == 1], np.sort(scores[labels == 0])
    positive_sorted = np.sort(positive)
    tp = len(positive) - np.searchsorted(positive_sorted, positive, side="left")
    fp = len(background) - np.searchsorted(background, positive, side="left")
    rank = (np.searchsorted(background, positive, side="left")
            + np.searchsorted(background, positive, side="right")) / (2 * len(background))
    return np.column_stack([tp / (tp + fp) / len(positive), rank])


def average_precision(labels: np.ndarray, scores: np.ndarray) -> float:
    return float(positive_terms(labels, scores)[:, 0].sum())


# --- generator and predictor -------------------------------------------------------------------
def propagate(x: np.ndarray, edges: np.ndarray) -> np.ndarray:
    """The cities' fixed propagation: [X, (X_i + sum of incoming X_j) / (1 + in-degree)]."""
    total = x.copy()
    count = np.ones(len(x))
    np.add.at(total, edges[:, 1], x[edges[:, 0]])
    np.add.at(count, edges[:, 1], 1)
    return np.concatenate([x, total / count[:, None]], axis=1)


def generate(seed: int, beta: float) -> dict:
    config = CONFIG
    row, col, split = spatial_split(config)
    rng = np.random.default_rng(seed)
    n = len(row)
    features = rng.normal(size=(n, config["feature_count"]))
    source = np.flatnonzero((col % 4 != 3) & (col + 1 < config["grid_columns"]))
    full = np.column_stack((source, source + 1))
    useful = isolated_edges(full, split)
    upstream = np.zeros(n)
    upstream[full[:, 1]] = features[full[:, 0], 0]
    logit = config["label_intercept"] + config["own_coefficient"] * features[:, 0] + beta * upstream
    flooded = rng.random(n) < 1 / (1 + np.exp(-logit))
    recorded = (flooded & (rng.random(n) < config["report_probability"])).astype(np.int8)
    wrong = degree_preserving_rewire(useful, split, rng)
    tile = (col - 1) // 8
    truncated = useful[tile[useful[:, 0]] == tile[useful[:, 1]]]
    supported_before = np.bincount(useful[:, 1], minlength=n) > 0
    supported_after = np.bincount(truncated[:, 1], minlength=n) > 0
    support = np.where(~supported_before, "root", np.where(supported_after, "retained", "cut"))
    return {"features": features, "recorded": recorded, "split": split,
            "groups": depth_groups(useful, n), "support": support,
            "edges": {"useful": useful, "wrong": wrong, "truncated": truncated}}


def fit_network(x: np.ndarray, data: dict, sample: np.ndarray, labels: np.ndarray,
                seed: int) -> np.ndarray:
    """Two hidden ReLU layers with dropout, full-batch AdamW, equal class weights, as for cities.

    Early stopping uses recorded AP in the validation band.
    """
    net = CONFIG["network"]
    rng = np.random.default_rng(seed)
    mean, scale = x[sample].mean(axis=0), x[sample].std(axis=0)
    scale[scale == 0] = 1
    z = (x - mean) / scale
    hidden, drop = net["hidden"], net["dropout"]
    params = []
    for fan_in, fan_out in ((z.shape[1], hidden), (hidden, hidden), (hidden, 1)):
        bound = 1 / np.sqrt(fan_in)
        params += [rng.uniform(-bound, bound, (fan_in, fan_out)), rng.uniform(-bound, bound, fan_out)]
    first = [np.zeros_like(p) for p in params]
    second = [np.zeros_like(p) for p in params]
    positives = int(labels.sum())
    weights = np.where(labels == 1, 0.5 / positives, 0.5 / (len(labels) - positives))
    xs = z[sample]
    validation = np.flatnonzero(data["split"] == 1)
    validation_labels = data["recorded"][validation]
    z_validation = z[validation]

    def forward(inputs, training):
        w1, b1, w2, b2, w3, b3 = params
        h1 = np.maximum(inputs @ w1 + b1, 0)
        m1 = (rng.random(h1.shape) >= drop) / (1 - drop) if training else 1.0
        d1 = h1 * m1
        h2 = np.maximum(d1 @ w2 + b2, 0)
        m2 = (rng.random(h2.shape) >= drop) / (1 - drop) if training else 1.0
        d2 = h2 * m2
        return (d2 @ w3 + b3)[:, 0], (h1, m1, d1, h2, m2, d2)

    lr, decay, beta1, beta2, eps = net["learning_rate"], net["weight_decay"], 0.9, 0.999, 1e-8
    best, best_params, stale = -np.inf, None, 0
    for step in range(1, CONFIG["max_epochs"] + 1):
        logits, (h1, m1, d1, h2, m2, d2) = forward(xs, True)
        g = ((1 / (1 + np.exp(-logits)) - labels) * weights)[:, None]
        w1, b1, w2, b2, w3, b3 = params
        g_h2 = (g @ w3.T) * m2 * (h2 > 0)
        g_h1 = (g_h2 @ w2.T) * m1 * (h1 > 0)
        grads = [xs.T @ g_h1, g_h1.sum(axis=0), d1.T @ g_h2, g_h2.sum(axis=0),
                 d2.T @ g, g.sum(axis=0)]
        for i, grad in enumerate(grads):
            params[i] = params[i] * (1 - lr * decay)
            first[i] = beta1 * first[i] + (1 - beta1) * grad
            second[i] = beta2 * second[i] + (1 - beta2) * grad**2
            params[i] = params[i] - lr * (first[i] / (1 - beta1**step)) / (
                np.sqrt(second[i] / (1 - beta2**step)) + eps)
        value = average_precision(validation_labels, forward(z_validation, False)[0])
        if value > best:
            best, stale, best_params = value, 0, [p.copy() for p in params]
        else:
            stale += 1
            if stale >= CONFIG["patience"]:
                break
    params[:] = best_params
    return forward(z, False)[0]


def run_grid(task: tuple[int, int, float]) -> dict:
    """All fits for one generated grid and one upstream coefficient."""
    study, grid, beta = task
    seed = CONFIG["base_seed"] + 1000 * study + grid
    data = generate(seed, beta)
    split, recorded = data["split"], data["recorded"]
    rng = np.random.default_rng(seed + 17)
    train = np.flatnonzero(split == 0)
    test = np.flatnonzero(split == 2)
    y_test = recorded[test]
    inputs = {"own": np.concatenate([data["features"], data["features"]], axis=1)}
    names = ("useful",) if beta == 0.0 else ("useful", "wrong", "truncated")
    for name in names:
        inputs[name] = propagate(data["features"], data["edges"][name])
    stats = {}
    for trajectory in range(CONFIG["trajectories"]):
        train_positive = train[recorded[train] == 1]
        revealed = rng.choice(train_positive, CONFIG["revealed_positives"], replace=False)
        unlabelled = rng.choice(np.setdiff1d(train, revealed), CONFIG["unlabelled_cells"],
                                replace=False)
        sample = np.concatenate([revealed, unlabelled])
        labels = np.r_[np.ones(len(revealed)), np.zeros(len(unlabelled))]
        for model, x in inputs.items():
            seeds = CONFIG["own_seeds"] if model == "own" else CONFIG["graph_seeds"]
            for s in range(seeds):
                score = fit_network(x, data, sample, labels, seed * 1000 + 100 * trajectory + s)
                stats[(model, trajectory, s)] = positive_terms(y_test, score[test])
    return {"study": study, "grid": grid, "beta": beta, "stats": stats,
            "groups": data["groups"][test][y_test == 1],
            "support": data["support"][test][y_test == 1],
            "positives": int(y_test.sum()), "train_positives": int(recorded[train].sum())}


# --- analysis ----------------------------------------------------------------------------------
def contrast(result: dict, a: str, b: str) -> np.ndarray:
    """Per-positive change averaged over trajectories and the three paired seed slots."""
    stats = result["stats"]
    return np.mean([stats[(a, t, s)] - stats[(b, t, s)]
                    for t in range(CONFIG["trajectories"]) for s in range(3)], axis=0)


def null_contrast(result: dict, rng: np.random.Generator) -> np.ndarray:
    """Own-versus-own with disjoint random seed triplets per trajectory (variance matched)."""
    stats, diffs = result["stats"], []
    for t in range(CONFIG["trajectories"]):
        order = rng.permutation(CONFIG["own_seeds"])
        diffs += [stats[("own", t, order[k])] - stats[("own", t, order[k + 3])] for k in range(3)]
    return np.mean(diffs, axis=0)


def group_sums(difference: np.ndarray, groups: np.ndarray) -> np.ndarray:
    return np.array([difference[groups == g, 0].sum() for g in GROUPS])


def summarize(results: list[dict], output: Path) -> None:
    rng = np.random.default_rng(CONFIG["base_seed"])
    grid_rows, flag_rows, truncation_rows = [], [], []
    for beta in CONFIG["upstream_coefficients"]:
        for study in range(CONFIG["studies"]):
            grids = sorted((r for r in results if r["beta"] == beta and r["study"] == study),
                           key=lambda r: r["grid"])
            if len(grids) != CONFIG["grids_per_study"]:
                raise ValueError("incomplete synthetic study")
            pairs = [("useful", "own")] + ([("wrong", "own"), ("truncated", "useful")]
                                           if beta > 0 else [])
            for a, b in pairs:
                for r in grids:
                    diff = contrast(r, a, b)
                    grid_rows.append({"beta": beta, "study": study, "grid": r["grid"],
                                      "contrast": f"{a} - {b}", "ap_gain": diff[:, 0].sum(),
                                      "positives": r["positives"],
                                      "train_positives": r["train_positives"]})
            actual = np.array([group_sums(contrast(r, "useful", "own"), r["groups"])
                               for r in grids])
            null = np.empty((CONFIG["null_draws"], len(GROUPS)))
            for d in range(CONFIG["null_draws"]):
                null[d] = np.mean([group_sums(null_contrast(r, rng), r["groups"])
                                   for r in grids], axis=0)
            low, high = np.quantile(null, [0.025, 0.975], axis=0)
            for i, g in enumerate(GROUPS):
                value = actual[:, i].mean()
                flag_rows.append({
                    "beta": beta, "study": study, "group": f"L{g}", "contribution": value,
                    "reference_low": low[i], "reference_high": high[i],
                    "beyond_reference": bool(value < low[i] or value > high[i]),
                    "same_sign_all_grids": bool((actual[:, i] > 0).all()
                                                or (actual[:, i] < 0).all()),
                })
            if beta > 0:
                for r in grids:
                    diff = contrast(r, "truncated", "useful")
                    change = {k: diff[r["support"] == k, 0].mean() * len(diff)
                              for k in ("cut", "retained")}
                    truncation_rows.append({"beta": beta, "study": study, "grid": r["grid"],
                                            "cut": change["cut"], "retained": change["retained"],
                                            "cut_more_adverse": change["cut"] < change["retained"]})
    output.mkdir(parents=True, exist_ok=False)
    grid_table = pd.DataFrame(grid_rows)
    flag_table = pd.DataFrame(flag_rows)
    truncation = pd.DataFrame(truncation_rows)
    study_means = grid_table.groupby(["beta", "contrast", "study"]).ap_gain.agg(
        mean="mean", positive_grids=lambda v: int((v > 0).sum())).reset_index()
    ap_summary = grid_table.groupby(["beta", "contrast"]).ap_gain.agg(
        mean_pp=lambda v: 100 * v.mean(), q05_pp=lambda v: 100 * v.quantile(0.05),
        q95_pp=lambda v: 100 * v.quantile(0.95),
        positive_grid_share=lambda v: float((v > 0).mean())).reset_index()
    ap_summary = ap_summary.merge(
        study_means.groupby(["beta", "contrast"]).agg(
            studies_all_grids_positive=("positive_grids", lambda v: int((v == 5).sum())),
            studies=("study", "count")).reset_index(), on=["beta", "contrast"])
    flag_summary = flag_table.groupby(["beta", "group"]).agg(
        beyond_reference_rate=("beyond_reference", "mean"),
        same_sign_rate=("same_sign_all_grids", "mean"),
        mean_contribution_pp=("contribution", lambda v: 100 * v.mean())).reset_index()
    truncation_summary = truncation.groupby("beta").agg(
        cut_more_adverse_share=("cut_more_adverse", "mean"),
        cut_mean_pp=("cut", lambda v: 100 * v.mean()),
        retained_mean_pp=("retained", lambda v: 100 * v.mean())).reset_index()
    tables = {"grid_contrasts.csv": grid_table, "structural_flags.csv": flag_table,
              "truncation_grids.csv": truncation, "ap_summary.csv": ap_summary,
              "flag_summary.csv": flag_summary, "truncation_summary.csv": truncation_summary}
    for name, table in tables.items():
        table.to_csv(output / name, index=False)
    (output / "config.json").write_text(json.dumps(CONFIG, indent=2), encoding="utf-8")
    for name in ("ap_summary.csv", "flag_summary.csv", "truncation_summary.csv"):
        print(tables[name].to_string(index=False))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "generated/synthetic_pu_regime_20261029")
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--studies", type=int)
    parser.add_argument("--coefficients", type=float, nargs="+")
    args = parser.parse_args()
    if args.studies:
        CONFIG["studies"] = args.studies
    if args.coefficients:
        CONFIG["upstream_coefficients"] = args.coefficients
    tasks = [(study, grid, beta) for beta in CONFIG["upstream_coefficients"]
             for study in range(CONFIG["studies"]) for grid in range(CONFIG["grids_per_study"])]
    cache = args.output.with_name(args.output.name + "_cache")
    cache.mkdir(parents=True, exist_ok=True)
    pending = [t for t in tasks if not (cache / f"{t[2]}_{t[0]}_{t[1]}.pkl").is_file()]
    print(f"{len(tasks) - len(pending)} cached, {len(pending)} to run", flush=True)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for t, result in zip(pending, pool.map(run_grid, pending, chunksize=1), strict=True):
            path = cache / f"{t[2]}_{t[0]}_{t[1]}.pkl"
            partial = path.with_suffix(".part")
            partial.write_bytes(pickle.dumps(result))
            partial.replace(path)
            print(f"done beta={t[2]} study={t[0]} grid={t[1]}", flush=True)
    results = [pickle.loads((cache / f"{t[2]}_{t[0]}_{t[1]}.pkl").read_bytes()) for t in tasks]
    summarize(results, args.output)


if __name__ == "__main__":
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    main()
