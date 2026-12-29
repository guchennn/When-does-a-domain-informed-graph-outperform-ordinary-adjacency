"""Synthetic location check against a relationship control (extends run_synthetic_pu_validation).

The base study fitted the degree-preserving wrong-edge graph only for positive upstream
coefficients. This script also fits it without upstream signal, reusing the base study's grids,
revelation draws and seeds, and then compares upstream-support group contributions of useful chains
with own attributes and with the wrong-edge control. Each comparison uses the base study's
variance-matched own-versus-own refit reference. A location diagnosis is calibrated against a
control if a graph without signal is rarely flagged against that control.
"""

from __future__ import annotations

import argparse
import json
import os
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_synthetic_pu_validation as base  # noqa: E402

BASE_CACHE = ROOT / "generated/synthetic_pu_regime_20261029_cache"
CACHE = ROOT / "generated/synthetic_pu_regime_20261029_controls_cache"
COEFFICIENTS = (0.0, 0.5, 1.0)
CONTRASTS = (("useful", "own"), ("wrong", "own"), ("useful", "wrong"))
GROUPS = (*base.GROUPS, "total")


def draws_and_inputs(study: int, grid: int, beta: float, model: str):
    """Regenerate one grid and yield the base run's revelation samples and fit seeds."""
    config = base.CONFIG
    seed = config["base_seed"] + 1000 * study + grid
    data = base.generate(seed, beta)
    split, recorded = data["split"], data["recorded"]
    rng = np.random.default_rng(seed + 17)
    train = np.flatnonzero(split == 0)
    test = np.flatnonzero(split == 2)
    x = base.propagate(data["features"], data["edges"][model])
    for trajectory in range(config["trajectories"]):
        train_positive = train[recorded[train] == 1]
        revealed = rng.choice(train_positive, config["revealed_positives"], replace=False)
        unlabelled = rng.choice(np.setdiff1d(train, revealed), config["unlabelled_cells"],
                                replace=False)
        sample = np.concatenate([revealed, unlabelled])
        labels = np.r_[np.ones(len(revealed)), np.zeros(len(unlabelled))]
        yield trajectory, x, data, sample, labels, test, seed


def fit_wrong(task: tuple[int, int, float]) -> dict:
    """Wrong-edge fits for one grid, with the base run's draws and seeds."""
    study, grid, beta = task
    stats = {}
    for trajectory, x, data, sample, labels, test, seed in draws_and_inputs(study, grid, beta,
                                                                            "wrong"):
        for s in range(base.CONFIG["graph_seeds"]):
            score = base.fit_network(x, data, sample, labels, seed * 1000 + 100 * trajectory + s)
            stats[("wrong", trajectory, s)] = base.positive_terms(data["recorded"][test],
                                                                  score[test])
    return stats


def verify() -> float:
    """Refit one cached useful-chain fit and return the largest per-positive difference."""
    cached = pickle.loads((BASE_CACHE / "0.0_0_0.pkl").read_bytes())["stats"]
    for trajectory, x, data, sample, labels, test, seed in draws_and_inputs(0, 0, 0.0, "useful"):
        score = base.fit_network(x, data, sample, labels, seed * 1000 + 100 * trajectory)
        terms = base.positive_terms(data["recorded"][test], score[test])
        return float(np.abs(terms - cached[("useful", trajectory, 0)]).max())
    raise RuntimeError("no trajectory generated")


def load(beta: float, study: int, grid: int) -> dict:
    result = pickle.loads((BASE_CACHE / f"{beta}_{study}_{grid}.pkl").read_bytes())
    if beta == 0.0:
        result["stats"].update(pickle.loads((CACHE / f"{beta}_{study}_{grid}.pkl").read_bytes()))
    return result


def with_total(sums: np.ndarray) -> np.ndarray:
    return np.append(sums, sums.sum())


def summarize(output: Path, draws: int) -> None:
    rng = np.random.default_rng(base.CONFIG["base_seed"] + 1)
    flag_rows, ap_rows = [], []
    for beta in COEFFICIENTS:
        for study in range(base.CONFIG["studies"]):
            grids = [load(beta, study, g) for g in range(base.CONFIG["grids_per_study"])]
            null = np.empty((draws, len(GROUPS)))
            for d in range(draws):
                null[d] = np.mean([with_total(base.group_sums(base.null_contrast(r, rng),
                                                              r["groups"])) for r in grids], axis=0)
            low, high = np.quantile(null, [0.025, 0.975], axis=0)
            for a, b in CONTRASTS:
                actual = np.array([with_total(base.group_sums(base.contrast(r, a, b), r["groups"]))
                                   for r in grids])
                for i, group in enumerate(GROUPS):
                    value = actual[:, i].mean()
                    flag_rows.append({
                        "beta": beta, "study": study, "contrast": f"{a} - {b}",
                        "group": group if group == "total" else f"L{group}",
                        "contribution": value, "reference_low": low[i], "reference_high": high[i],
                        "beyond_reference": bool(value < low[i] or value > high[i]),
                        "same_sign_all_grids": bool((actual[:, i] > 0).all()
                                                    or (actual[:, i] < 0).all()),
                    })
                for r in grids:
                    ap_rows.append({"beta": beta, "study": study, "grid": r["grid"],
                                    "contrast": f"{a} - {b}",
                                    "ap_gain": base.contrast(r, a, b)[:, 0].sum()})
    output.mkdir(parents=True, exist_ok=False)
    flags, ap = pd.DataFrame(flag_rows), pd.DataFrame(ap_rows)
    flag_summary = flags.groupby(["beta", "contrast", "group"]).agg(
        beyond_reference_rate=("beyond_reference", "mean"),
        same_sign_rate=("same_sign_all_grids", "mean"),
        mean_contribution_pp=("contribution", lambda v: 100 * v.mean()),
        reference_half_width_pp=("reference_high", lambda v: 100 * v.mean())).reset_index()
    ap_summary = ap.groupby(["beta", "contrast"]).ap_gain.agg(
        mean_pp=lambda v: 100 * v.mean(), q05_pp=lambda v: 100 * v.quantile(0.05),
        q95_pp=lambda v: 100 * v.quantile(0.95),
        positive_grid_share=lambda v: float((v > 0).mean())).reset_index()
    tables = {"location_flags.csv": flags, "location_summary.csv": flag_summary,
              "ap_grids.csv": ap, "ap_summary.csv": ap_summary}
    for name, table in tables.items():
        table.to_csv(output / name, index=False)
    (output / "config.json").write_text(json.dumps(
        {"base": base.CONFIG, "coefficients": COEFFICIENTS, "null_draws": draws}, indent=2),
        encoding="utf-8")
    print(flag_summary.to_string(index=False))
    print(ap_summary.to_string(index=False))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("verify", "fit", "summarize"))
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--draws", type=int, default=2000)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "generated/synthetic_pu_regime_20261029_controls")
    args = parser.parse_args()
    if args.action == "verify":
        print(json.dumps({"max_abs_difference": verify()}))
        return
    if args.action == "summarize":
        summarize(args.output, args.draws)
        return
    tasks = [(study, grid, 0.0) for study in range(base.CONFIG["studies"])
             for grid in range(base.CONFIG["grids_per_study"])]
    CACHE.mkdir(parents=True, exist_ok=True)
    pending = [t for t in tasks if not (CACHE / f"{t[2]}_{t[0]}_{t[1]}.pkl").is_file()]
    print(f"{len(tasks) - len(pending)} cached, {len(pending)} to run", flush=True)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for t, stats in zip(pending, pool.map(fit_wrong, pending, chunksize=1), strict=True):
            path = CACHE / f"{t[2]}_{t[0]}_{t[1]}.pkl"
            partial = path.with_suffix(".part")
            partial.write_bytes(pickle.dumps(stats))
            partial.replace(path)
            print(f"done beta={t[2]} study={t[0]} grid={t[1]}", flush=True)


if __name__ == "__main__":
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    main()
