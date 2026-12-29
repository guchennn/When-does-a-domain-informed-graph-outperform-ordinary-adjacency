"""Assemble the article's input tables from the existing aggregate archives."""

import csv
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent


def select_redistribution(source, target):
    """Extract the 4,800 Figure 3a estimates, preserving the archived precision."""
    with source.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        selected = [
            row
            for row in rows
            if row["scenario"] == "redistribution"
            and row["weight_id"] == "0"
            and row["reference_id"] == "1"
            and row["metric"] == "allocation"
        ]
    if len(selected) != 4800:
        raise ValueError(f"Expected 4800 estimates, got {len(selected)}")
    with target.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows.fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(selected)


def main():
    output = HERE / "data"
    output.mkdir(exist_ok=True)
    with (HERE / "data_manifest.csv").open(encoding="utf-8-sig", newline="") as f:
        inputs = list(csv.DictReader(f))
    for item in inputs:
        source = HERE.parent / item["source"]
        target = output / item["name"]
        if item["selection"] == "all":
            shutil.copyfile(source, target)
        elif item["name"] == "score_redistribution.csv":
            select_redistribution(source, target)
        else:
            raise ValueError(item)
    print(f"Prepared {len(inputs)} input tables in {output.name}/")


if __name__ == "__main__":
    main()
