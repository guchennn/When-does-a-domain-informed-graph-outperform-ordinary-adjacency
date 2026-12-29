"""Run a small fitting check or regenerate the synthetic chain experiment without private caches."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

import run_synthetic_pu_controls as control
import run_synthetic_pu_validation as experiment

ROOT = Path(__file__).resolve().parents[1]


def contributions(result):
    # Per-record fitted summaries contain threshold precision / M and background rank.
    m = result["positives"]
    groups = np.asarray(result["groups"])
    support = np.asarray(result["support"])
    for label, w in [("full", 1.0), ("1to10", 10 * m / (6144 - m))]:
        means = {}
        names = {x[0] for x in result["stats"]}
        for name in names:
            terms = np.stack(
                [result["stats"][name, t, i] for t in range(5) for i in range(3)]
            )
            p = m * terms[:, :, 0]
            adjusted = p / (w + (1 - w) * p)
            means[name] = np.column_stack((adjusted.mean(0), terms[:, :, 1].mean(0)))
        pairs = [("useful", "own"), ("wrong", "own"), ("useful", "wrong")]
        if "truncated" in means:
            pairs.append(("truncated", "useful"))
        for lhs, rhs in pairs:
            delta = (means[lhs] - means[rhs]) * 100
            for group in ("0", "1", "2", "total"):
                part = delta if group == "total" else delta[groups == group]
                yield (
                    label,
                    lhs + " - " + rhs,
                    group,
                    part[:, 0].sum() / m,
                    part[:, 1].mean(),
                )
            if lhs == "truncated":
                diff = delta[support == "cut"].mean(0) - delta[
                    support == "retained"
                ].mean(0)
                yield label, "cut", "threshold_precision", diff[0], np.nan
                yield label, "cut", "background_rank", diff[1], np.nan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["smoke", "grid", "full"], default="smoke")
    args = parser.parse_args()
    config = json.loads((ROOT / "config/chain.json").read_text())
    assert config == experiment.CONFIG
    if args.mode == "smoke":
        _, x, data, sample, labels, test, seed = next(
            control.draws_and_inputs(0, 0, 0.5, "useful")
        )
        score = experiment.fit_network(x, data, sample, labels, seed * 1000)
        terms = experiment.positive_terms(data["recorded"][test], score[test])
        assert len(test) == 6144 and len(sample) == 2100 and labels.sum() == 100
        assert np.isfinite(terms).all() and 0 <= terms[:, 0].sum() <= 1
        print("Synthetic training smoke check passed (one fit).")
        return
    out = ROOT / "generated" / "chains"
    out.mkdir(parents=True, exist_ok=True)
    original = pd.read_csv(ROOT / "data/grid_contrasts.csv").set_index(
        ["beta", "study", "grid", "evaluation", "contrast", "group"]
    )
    cuts = pd.read_csv(ROOT / "data/support_grid.csv").set_index(
        ["beta", "study", "grid", "evaluation", "metric"]
    )
    jobs = [(s, g, b) for b in (0.0, 0.5, 1.0) for s in range(10) for g in range(5)]
    deviations = []
    for study, grid, beta in jobs if args.mode == "full" else [(0, 0, 0.5)]:
        job = (study, grid, beta)
        result = experiment.run_grid(job)
        if not beta:
            result["stats"].update(control.fit_wrong(job))
        rows = []
        for evaluation, pair, group, value, rank in contributions(result):
            key = (beta, study, grid, evaluation)
            if pair == "cut":
                error = abs(value - cuts.loc[(*key, group), "cut_minus_retained_pp"])
            else:
                row = original.loc[(*key, pair, group)]
                error = max(
                    abs(value - row.ap_contribution_pp), abs(rank - row.rank_change_pp)
                )
            rows.append([*key, pair, group, value, rank, error])
            deviations.append(error)
        frame = pd.DataFrame(
            rows,
            columns=[
                "beta",
                "study",
                "grid",
                "evaluation",
                "contrast",
                "group_or_metric",
                "value_pp",
                "rank_pp",
                "max_abs_error_pp",
            ],
        )
        frame.to_csv(out / f"{beta}_{study}_{grid}.csv", index=False)
        print(
            f"beta {beta}, study {study}, grid {grid}, largest difference {max(deviations):.8g} pp",
            flush=True,
        )
    # Record platform-related drift rather than silently using the historical aggregates.
    if max(deviations) > 1e-8:
        raise ValueError(
            "Regenerated fits differ from the archived values. Inspect generated/chains."
        )


if __name__ == "__main__":
    main()
