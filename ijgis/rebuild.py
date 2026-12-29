"""Recompute the article's numerical tables, paired intervals and checks from non-spatial aggregates."""

from pathlib import Path
import subprocess
import sys
import json
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "generated"
DRAW = np.random.default_rng(20261011).integers(0, 5, (10000, 5))


def read(name):
    return pd.read_csv(ROOT / "data" / (name + ".csv"), keep_default_na=False)


def same(observed, expected):
    np.testing.assert_allclose(observed, expected, atol=1e-9, rtol=0)


def stats(values):
    a = np.asarray(values, float)
    assert a.shape == (5,) and np.isfinite(a).all()
    return [a.mean(), *np.quantile(a[DRAW].mean(axis=1), [0.025, 0.975])]


def checked_folds(values, ref, fields=("mean", "resampling_q025", "resampling_q975")):
    triple = stats(values)
    same(triple, [float(ref[f]) for f in fields])
    return triple


def save(rows, cols, name):
    frame = pd.DataFrame(rows, columns=cols.split())
    frame.to_csv(OUT / (name + ".csv"), index=False)
    print(f"{name}: {len(frame)} rows")


def score_shifts():
    df = read("score").query("composition == 0 and offset == 0.5 and weight_id == 0")
    results = []
    for scenario, series in df.groupby("scenario", sort=False):
        by_ref = series.query("metric == 'global_ap'").sort_values("reference_id")
        parts = series.query(
            "metric == 'allocation' and reference_id == 1"
        ).sort_values("group")
        for quantity in ("oracle", "mean"):
            same(parts[quantity].sum(), by_ref[quantity].iloc[1])
            results.append(
                [
                    scenario,
                    quantity,
                    *(by_ref[quantity] * 100),
                    *(parts[quantity] * 100),
                ]
            )
    save(results, "shift summary D_minus_O_pp D_minus_R_pp A_pp B_pp C_pp", "table2")


def chain_results():
    for raw, studies, final, contrast, value in [
        (
            "grid_contrasts",
            "study_contrasts",
            "chain",
            ["contrast", "group"],
            "ap_contribution_pp",
        ),
        ("support_grid", "support_study", "cut", ["metric"], "cut_minus_retained_pp"),
    ]:
        keys = ["beta", "evaluation", *contrast]
        by_study = [*keys, "study"]
        source = read(raw)
        assert source.groupby(by_study).size().eq(5).all()
        means = source.groupby(by_study)[value].mean().sort_index()
        archived = read(studies).set_index(by_study).sort_index()[value]
        assert means.index.equals(archived.index)
        same(means, archived)
        for key, frame in means.reset_index().groupby(keys):
            vals = frame[value]
            assert len(vals) == 10
            rec = read(final).set_index(keys).loc[key]
            same(
                [
                    vals.mean(),
                    vals.min(),
                    vals.max(),
                    (vals > 0).sum(),
                    (vals < 0).sum(),
                ],
                [
                    float(rec[k])
                    for k in (
                        "mean_pp",
                        "min_study_pp",
                        "max_study_pp",
                        "positive_studies",
                        "negative_studies",
                    )
                ],
            )
    print("Figure 3b and cut-edge control: grid, study and summary checks passed.")


def path_groups():
    fit = read("fit_contributions")
    fit["group"] = fit["group"].astype(str)
    by = ["city", "outer_fold", "contrast", "group"]
    assert len(fit) == 1350 and fit.groupby(by).size().eq(15).all()
    fold = fit.groupby(by).ap_contribution.mean()
    local = read("local").query("condition == 'full_domain'")
    tab = (
        local.query("metric == 'ap_contribution' and group != 'all'")
        .set_index(by)
        .sort_index()
    )
    assert tab.index.equals(fold.index)
    same(tab.value, fold)
    groups = ["city", "condition", "contrast", "group", "metric"]
    ref = read("summary").set_index(groups)
    for key, data in read("local").groupby(groups):
        checked_folds(data.sort_values("outer_fold").value, ref.loc[key])
    output = []
    for (city, group), sub in local.query("metric == 'ap_contribution'").groupby(
        ["city", "group"]
    ):
        vals = sub.pivot(index="outer_fold", columns="contrast", values="value")
        same(vals["adjacency - own"] + vals["D8 - adjacency"], vals["D8 - own"])
        a, b, c = [
            100 * vals[key].mean()
            for key in ("adjacency - own", "D8 - adjacency", "D8 - own")
        ]
        n = sub[sub.contrast == "D8 - adjacency"].positive_cells.sum()
        agree = int((vals["D8 - adjacency"] * b > 0).sum())
        output.append([city, group, n, a, b, c, agree])
    save(
        output,
        "city group n A_minus_O_pp D_minus_A_pp D_minus_O_pp agreement",
        "table3",
    )


def reference_weights():
    units = read("main_units")
    temp = ["city", "outer_fold", "variant"]
    metrics = [
        "full_background_ap",
        "full_weighted_1to10_ap",
        "sampled_pb_ap",
        "recall_top_10pct",
    ]
    assert units.groupby(temp).size().eq(15).all()
    fold = units.groupby(temp)[metrics].mean()
    base = read("baseline").set_index(["city", "variant"]).sort_index()
    same(fold.groupby(["city", "variant"]).mean(), base[metrics])
    ref = read("paired").set_index(["city", "contrast", "metric"])
    counts = (
        read("reference_direction_agreement")
        .query("metric=='precision' and group=='all'")
        .set_index("city")
    )
    t4, t5 = [], []
    for city in ("beijing", "zhengzhou"):
        g = counts.loc[city]
        x, y = g.own_positive_adj_negative, g.own_negative_adj_positive
        aps = [100 * base.loc[(city, f"FF-G{k}-1"), metrics[0]] for k in range(3)]
        t4.append([city, *aps, x, y, 100 * (x + y) / g.positive_cells])
        for model, depth in [("FF", 1), ("SAGE", 2)]:
            first, second = [f"{model}-G{j}-{depth}" for j in [2, 1]]
            values = fold.loc[city].xs(first, level="variant") - fold.loc[city].xs(
                second, level="variant"
            )
            limits = []
            for metric in metrics:
                row = ref.loc[city, first + " - " + second, metric]
                est = checked_folds(values[metric], row)
                limits.extend(100 * np.array(est if metric in metrics[:2] else est[:1]))
            t5.append([city, model, *limits])
    save(
        t4,
        "city own_pct adj_pct d8_pct own_lt_D_lt_A A_lt_D_lt_own combined_pct",
        "table4",
    )
    save(
        t5,
        "city model equal_pp equal_lo equal_hi weighted_pp weighted_lo weighted_hi sampled_pp recall_delta_pp",
        "table5",
    )


def conditions():
    fields = ["city", "predictor", "feature_set", "budget"]
    metrics = ["own", "adjacency", "d8", "d8_minus_own", "d8_minus_adjacency"]
    fit = read("unit_metrics")
    assert len(fit) == 1080
    for base in ["own", "adjacency"]:
        same(fit.d8 - fit[base], fit["d8_minus_" + base])
    key = fields + ["outer_fold"]
    folds = fit.groupby(key)[metrics].mean().sort_index()
    known = read("fold_values").set_index(key).sort_index()
    assert folds.index.equals(known.index) and len(folds) == 120
    same(folds, known[metrics])
    table = read("conditions").set_index(fields)
    result = []
    for ix, sub in folds.groupby(level=fields):
        s = table.loc[ix]
        for model in metrics[:3]:
            same(100 * sub[model].mean(), s[model + "_ap_percent"])
        for c in metrics[3:]:
            tri = checked_folds(
                100 * sub[c], s, (c + "_pp", c + "_low_pp", c + "_high_pp")
            )
            same((sub[c] > 0).sum(), s[c + "_positive_folds"])
            result.append([*ix, c, *tri])
    save(
        result,
        "city predictor attributes budget contrast mean_pp lo_pp hi_pp",
        "figure7_checks",
    )


def main():
    if not __debug__:
        raise RuntimeError("Run without -O to enable validation.")
    OUT.mkdir(exist_ok=True)
    features = read("feature_operations")
    assert features.name.nunique() == len(features) == 18
    features.to_csv(OUT / "table1_operations.csv", index=False)
    score_shifts()
    chain_results()
    path_groups()
    reference_weights()
    conditions()
    for script in ["check_table3.py", "check_spatial_groups.py"]:
        subprocess.run([sys.executable, "-B", str(ROOT / script)], check=True)
    with TemporaryDirectory() as tmp:
        demo = Path(tmp) / "example.json"
        subprocess.run(
            [
                sys.executable,
                "-B",
                str(ROOT / "example/diagnose_graph_ranking.py"),
                str(ROOT / "example/synthetic.csv"),
                "--output",
                str(demo),
            ],
            check=True,
        )
        assert json.loads(demo.read_text()) == json.loads(
            (ROOT / "example/expected.json").read_text()
        )
    print("All checks passed.")


if __name__ == "__main__":
    main()
