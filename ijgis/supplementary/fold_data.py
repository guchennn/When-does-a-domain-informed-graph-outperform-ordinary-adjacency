"""Recalculate the supplementary fold tables from the versioned CSV archives."""

import csv
from math import isclose
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parents[1]
CITIES = ("beijing", "zhengzhou")
FOLDS = ("0", "1", "2", "3", "4")
GROUPS = ("0", "1", "2")
VARIANTS = ("FF-G0-1", "FF-G1-1", "FF-G2-1")
CONTRASTS = ("adjacency - own", "D8 - adjacency", "D8 - own")
PAIRS = [(str(t), f"NEURAL-{s}") for t in range(1, 6) for s in range(1, 4)]


def _read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def _index(path, *fields):
    index = {}
    for row in _read(path):
        if row.get("condition", "full_domain") != "full_domain":
            continue
        key = tuple(row[field] for field in fields)
        if key in index:
            raise ValueError(f"Duplicate key in {path.name}: {key}")
        index[key] = row
    return index


def _inputs():
    sources = {
        row["name"]: HERE.parent / row["source"]
        for row in _read(HERE / "data_manifest.csv")
        if row["selection"] == "all"
    }
    fold = ("city", "outer_fold")
    pair = (*fold, "trajectory", "seed")
    metric = ("contrast", "group", "metric")
    return {
        "units": _index(sources["main_units.csv"], *pair, "variant"),
        "baseline": _index(sources["baseline.csv"], "city", "variant"),
        "fits": _index(sources["fit_contributions.csv"], *pair, "contrast", "group"),
        "checks": _index(HERE / "checks/fold_contributions.csv", *fold, "contrast", "group"),
        "local": _index(sources["local.csv"], *fold, *metric),
        "full": _index(
            sources["local.csv"].with_name("full_graph_group_folds.csv"), *fold, *metric
        ),
        "summary": _index(sources["summary.csv"], "city", *metric),
        "full_summary": _index(sources["full_graph_group_summary.csv"], "city", *metric),
        "omit": _index(sources["leave_one_fold_out.csv"], "city", "omitted_fold", *metric),
        "matrix": _index(
            sources["transition_matrix.csv"], *fold, "population", "full_group", "heldout_group"
        ),
    }


def _check(actual, expected, key):
    if not isclose(actual, expected, abs_tol=1e-9, rel_tol=0):
        raise ValueError(f"Inconsistent values for {key}: {actual} versus {expected}")


def _percent(row, field="value"):
    return 100 * float(row[field])


def _differences(own, adjacency, d8):
    return [adjacency - own, d8 - adjacency, d8 - own]


def _paired_means(data, key, counts):
    """Check individual trajectory/seed pairs before averaging within a fold."""
    sizes: set[tuple[int, int]] = set()
    scores = []
    values: dict[tuple[str, str], list[float]] = {(k, g): [] for k in CONTRASTS for g in GROUPS}
    for trajectory, seed in PAIRS:
        pair = (*key, trajectory, seed)
        units = [data["units"][*pair, v] for v in VARIANTS]
        sizes.update((int(r["domain_count"]), int(r["positive_count"])) for r in units)
        ap = [_percent(r, "full_background_ap") for r in units]
        scores.append(ap)
        for k, delta in zip(CONTRASTS, _differences(*ap)):
            for g, count in zip(GROUPS, counts):
                fit = data["fits"][*pair, k, g]
                _check(int(fit["positive_cells"]), count, (*pair, k, g))
                values[k, g].append(_percent(fit, "ap_contribution"))
            _check(sum(values[k, g][-1] for g in GROUPS), delta, (*pair, k))
        for g in GROUPS:
            adj_own, d8_adj, d8_own = (values[k, g][-1] for k in CONTRASTS)
            _check(adj_own + d8_adj, d8_own, (*pair, g))
    if len(sizes) != 1:
        raise ValueError(f"Unmatched fold populations for {key}: {sizes}")
    ap = [mean(column) for column in zip(*scores)]
    contributions = [[mean(values[k, g]) for g in GROUPS] for k in CONTRASTS]
    return sizes.pop(), ap, contributions


def _transfers(data, key, counts, n):
    """Check full-graph rows and held-out columns of the positive-cell matrix."""
    matrix = data["matrix"]
    _check(int(matrix[*key, "all", "0", "0"]["population_n"]), n, key)
    rows = []
    for g in GROUPS:
        row = [int(matrix[*key, "positive", g, h]["count"]) for h in GROUPS]
        if any(x < 0 for x in row) or any(row[int(g) + 1 :]):
            raise ValueError(f"Invalid path transfer for {key}, group {g}: {row}")
        full = data["full"][*key, CONTRASTS[1], g, "ap_contribution"]
        _check(sum(row), int(full["positive_cells"]), (*key, g))
        rows.append(row)
    for g, column, count in zip(GROUPS, zip(*rows), counts):
        _check(sum(column), count, (*key, g))
    return [sum(rows[2]), *rows[2]]


def _fold(data, city, fold):
    key = (city, fold)
    counts = [int(data["checks"][*key, CONTRASTS[0], g]["positive_cells"]) for g in GROUPS]
    (n, m), ap, contributions = _paired_means(data, key, counts)
    _check(sum(counts), m, key)
    delta = _differences(*ap)
    precision = []
    for contrast, change, groups in zip(CONTRASTS, delta, contributions):
        prefix = (*key, contrast)
        _check(sum(groups), change, prefix)
        changes = []
        for g, count, value in zip((*GROUPS, "all"), [*counts, m], [*groups, change]):
            group = (*prefix, g)
            check = data["checks"][group]
            _check(int(check["positive_cells"]), count, group)
            _check(value, _percent(check), group)
            _check(value, _percent(data["local"][*group, "ap_contribution"]), group)
            dp = _percent(data["local"][*group, "mean_precision_change"])
            _check(value, count / m * dp, group)
            if g != "all":
                changes.append(dp)
        precision.append(changes)
        full = sum(_percent(data["full"][*prefix, g, "ap_contribution"]) for g in GROUPS)
        _check(full, change, prefix)

    long_path = (*key, CONTRASTS[1], "2", "ap_contribution")
    return {
        "n": n,
        "m": m,
        "ap": ap,
        "delta": delta,
        "M": counts,
        "C": contributions,
        "DP": precision,
        "transition": _transfers(data, key, counts, n),
        "spatial": [
            _percent(data["full"][long_path]),
            contributions[1][2],
            _percent(data["omit"][long_path], "mean"),
        ],
    }


def _check_summary(values, reference, key):
    _check(mean(values), float(reference["mean_pp"]), key)
    _check(sum(x < 0 for x in values), int(reference["negative_folds"]), key)
    _check(sum(x > 0 for x in values), int(reference["positive_folds"]), key)


def _check_city(data, city, rows):
    for i, variant in enumerate(VARIANTS):
        baseline = data["baseline"][city, variant]
        _check(
            mean(r["ap"][i] for r in rows),
            _percent(baseline, "full_background_ap"),
            (city, variant),
        )
    for i, contrast in enumerate(CONTRASTS):
        for j, g in enumerate((*GROUPS, "all")):
            key = (city, contrast, g, "ap_contribution")
            reference = data["summary"][key]
            values = [r["delta"][i] if g == "all" else r["C"][i][j] for r in rows]
            count = sum(r["m"] if g == "all" else r["M"][j] for r in rows)
            _check(count, int(reference["positive_cells_total"]), key)
            _check_summary(values, reference, key)
    long_path = (city, CONTRASTS[1], "2", "ap_contribution")
    _check_summary([r["spatial"][0] for r in rows], data["full_summary"][long_path], long_path)
    for i, row in enumerate(rows):
        remaining = [r["C"][1][2] for j, r in enumerate(rows) if i != j]
        _check(mean(remaining), row["spatial"][2], (city, "omitted", i))


def build_folds() -> dict:
    """Return folds 0–4 by city, with AP in percent and differences in percentage points.

    C and DP are indexed by contrast then held-out path group. Transition counts
    start with the full-graph long-path total, followed by destinations 0, 1, 2+.
    Spatial entries are full-graph, held-out, and leave-one-fold-out contributions.
    """
    data = _inputs()
    result = {}
    for city in CITIES:
        rows = [_fold(data, city, fold) for fold in FOLDS]
        _check_city(data, city, rows)
        result[city] = rows
    return result
