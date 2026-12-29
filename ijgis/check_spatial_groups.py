"""Check the two spatial sensitivity results in Section 3.2 with Python 3."""
import csv
from pathlib import Path
from statistics import mean

root = Path(__file__).resolve().parent


def rows(filename):
    with (root / filename).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def summary(filename, city):
    record, = [r for r in rows("data/" + filename)
               if (r["city"], r["condition"], r["contrast"], r["metric"], r["group"])
               == (city, "full_domain", "D8 - adjacency", "ap_contribution", "2")]
    return record


for city in ("beijing", "zhengzhou"):
    local = summary("summary.csv", city)
    full = summary("full_graph_group_summary.csv", city)
    long, = [r for r in rows("checks/path_counts.csv") if r["city"] == city]
    before = int(long["whole_multihop"])
    within = int(long["heldout_multihop"])
    added = before - within
    assert within == int(local["positive_cells_total"])
    assert int(long["enter_multihop"]) == 0
    assert added == int(long["multihop_to_onehop"]) + int(long["multihop_to_zero"])
    folds = sorted((int(r["outer_fold"]), 100 * float(r["value"]))
                   for r in rows("checks/fold_contributions.csv")
                   if (r["city"], r["group"], r["contrast"]) == (city, "2", "D8 - adjacency"))
    assert [i for i, _ in folds] == list(range(5))
    assert abs(mean(x for _, x in folds) - float(local["mean_pp"])) < 1e-9
    leave_out = [mean(x for i, x in folds if i != omit) for omit in range(5)]
    print(city.title())
    print(f"  Omit one fold, groups fixed (pp): {min(leave_out):+.3f} to {max(leave_out):+.3f}")
    print(f"  Reclassify on full graph, scores fixed: {within} to {before} records (+{added})")
    print("  Full-graph contribution (pp): {:+.4f}. Negative in {}/5 folds.".format(
        float(full["mean_pp"]), full["negative_folds"]))
