"""Recalculate Table 3 and the two percentages in the abstract from fold summaries."""
import csv
from pathlib import Path
from statistics import mean

root = Path(__file__).resolve().parent


def read_csv(relative_path):
    with (root / relative_path).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def check(first, second):
    if abs(first - second) > 1e-9:
        raise ValueError(f"Inconsistent totals: {first} versus {second}")


contrasts = ("adjacency - own", "D8 - adjacency", "D8 - own")
groups = ("0", "1", "2", "all")
folds = read_csv("checks/fold_contributions.csv")
summary = read_csv("data/summary.csv")
print("Table 3. Group contributions to differences in average precision (pp)")
print("City        Path      n       A-O       D-A       D-O   Agreement")
for city in ("beijing", "zhengzhou"):
    values = {}
    counts = {}
    for group in groups:
        for contrast in contrasts:
            rows = [r for r in folds if (r["city"], r["group"], r["contrast"]) == (city, group, contrast)]
            if sorted(int(r["outer_fold"]) for r in rows) != list(range(5)):
                raise ValueError("Expected one observation for each of five spatial folds.")
            five = [100 * float(r["value"]) for r in rows]
            total = sum(int(r["positive_cells"]) for r in rows)
            check(total, counts.setdefault(group, total))
            estimate = mean(five)
            values[group, contrast] = estimate
            reference, = [r for r in summary if r["condition"] == "full_domain"
                          and r["metric"] == "ap_contribution" and
                          (r["city"], r["group"], r["contrast"]) == (city, group, contrast)]
            check(estimate, float(reference["mean_pp"]))
            check(total, int(reference["positive_cells_total"]))
            if contrast == contrasts[1]:
                aligned = sum(x * estimate > 0 for x in five)
        a, b, c = (values[group, k] for k in contrasts)
        check(a + b, c)
        label = {"2": ">=2"}.get(group, group)
        print(f"{city.title():11} {label:4} {total:6} {a:+9.4f} {b:+9.4f} {c:+9.4f}      {aligned}/5")
    check(sum(counts[g] for g in groups[:3]), counts["all"])
    for comparison in contrasts:
        check(sum(values[g, comparison] for g in groups[:3]), values["all", comparison])
    if city == "zhengzhou":
        share = counts["2"] / counts["all"]
        effect = values["2", contrasts[1]] / values["all", contrasts[1]]
        print(f"Long paths in Zhengzhou: {share:.1%} of recorded cells and {effect:.1%} of net loss.")
