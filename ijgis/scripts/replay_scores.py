"""Regenerate the two-composition Gaussian experiment, Table 2 and Figure 3a.

This independent implementation follows the score equations, published random
stream convention and exact group counts. The shifts operate on both classes.
"""

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import ndtr, roots_hermitenorm

HOME = Path(__file__).resolve().parents[1]
OUT = HOME / "generated"
NODE, AREA = roots_hermitenorm(128)
AREA /= np.sqrt(2 * np.pi)
SIGMA = np.hypot(1, 0.25)


def theory(fraction, shift):
    # Integrate precision under the positive score law of each group.
    answer = []
    for j in range(3):
        a = (shift[None, :] - shift[j]) / SIGMA - NODE[:, None]
        p = ndtr(a) @ fraction
        b = ndtr(a - 1.5 / SIGMA) @ fraction
        answer.append(fraction[j] * np.dot(AREA, p / (p + 19 * b)))
    return np.array(answer)


def observed(scores, starts):
    positive, unlabelled = scores[:, :600], scores[:, 600:]
    terms = []
    for p, b in zip(positive, unlabelled):
        # A complete tied threshold is evaluated at every reported location.
        above = np.searchsorted(np.sort(-p), -p, side="right")
        background = np.searchsorted(np.sort(-b), -p, side="right")
        terms.append(np.add.reduceat(above / (above + background), starts) / 600)
    return np.array(terms)


def replay():
    expected = pd.read_csv(HOME / "data/score.csv").query(
        "weight_id == 0 and metric in ['allocation','global_ap']"
    )
    expected = expected.set_index(
        ["composition", "scenario", "offset", "reference_id", "metric", "group"]
    )
    dist = pd.read_csv(HOME / "data/score_redistribution.csv")
    reference = dist.pivot(
        index=["composition", "offset", "replicate"], columns="group", values="estimate"
    )
    result = []
    for k, share in enumerate((0.2, 0.4)):
        fractions = np.array([share, share, 1 - 2 * share])
        counts = np.rint(fractions * 600).astype(int)
        group_id = np.concatenate([np.repeat([0, 1, 2], counts * m) for m in (1, 19)])
        starts = np.array([0, counts[0], counts[:2].sum()])
        for scenario, name in enumerate(("shared", "specific", "redistribution")):
            for j, offset in enumerate([0, 0.25, 0.5, 1.0]):
                shifts = np.zeros((3, 3))
                if scenario == 2:
                    shifts[:2, 0] = shifts[2, 1] = offset
                else:
                    shifts[1 + scenario :, 0] = -offset
                population = np.stack([theory(fractions, s) for s in shifts])
                bank = shifts[:, group_id]
                draws = []
                for i in range(200):
                    stream = np.random.SeedSequence(
                        2026110803, spawn_key=(1, k, scenario, j, i)
                    )
                    rng = np.random.default_rng(stream)
                    latent = rng.standard_normal(12000)
                    latent[:600] += 1.5
                    models = latent + rng.normal(scale=0.25, size=(3, 12000))
                    draws.append(observed(models + bank, starts))
                draws = np.asarray(draws)
                if scenario == 2:
                    np.testing.assert_allclose(
                        draws[:, 2] - draws[:, 1],
                        reference.loc[k, offset].to_numpy(),
                        atol=2e-13,
                        rtol=0,
                    )
                for ref in (0, 1):
                    simulated = (draws[:, 2] - draws[:, ref]).mean(axis=0)
                    exact = population[2] - population[ref]
                    for g in (0, 1, 2, 3):
                        key = (
                            k,
                            name,
                            offset,
                            ref,
                            "allocation" if g < 3 else "global_ap",
                            g % 3,
                        )
                        original = expected.loc[key]
                        values = [
                            x[g] if g < 3 else x.sum() for x in (exact, simulated)
                        ]
                        np.testing.assert_allclose(
                            values,
                            [original.oracle, original["mean"]],
                            atol=2e-12,
                            rtol=0,
                        )
                        result.append([*key, *values])
    OUT.mkdir(exist_ok=True)
    pd.DataFrame(result, columns=[*expected.index.names, "oracle", "mean"]).to_csv(
        OUT / "score_replay.csv", index=False
    )
    print("Verified 4,800 simulated datasets and all 4,800 Figure 3a group estimates.")


if __name__ == "__main__":
    replay()
