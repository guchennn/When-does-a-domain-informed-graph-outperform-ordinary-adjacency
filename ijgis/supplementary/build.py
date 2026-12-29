"""Write four numerical tables and a standalone LaTeX supplement from paired folds."""

import argparse
import csv
import io
import subprocess
import tempfile
from pathlib import Path
from statistics import mean
from typing import TYPE_CHECKING

if TYPE_CHECKING or __package__:
    from ijgis.supplementary.fold_data import build_folds
else:
    from fold_data import build_folds

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parent / "generated" / "supplementary"
STEM = "Supplementary_Material"
GROUPS = ("L0", "L1", "Lge2")
CONTRASTS = ("A_O", "D_A", "D_O")
HEADINGS = {
    "S1_rankings": [
        "eligible",
        "recorded",
        "O_pct",
        "A_pct",
        "D_pct",
        *(f"{c}_pp" for c in CONTRASTS),
    ],
    "S2_precision": [
        *(f"recorded_{g}" for g in GROUPS),
        *(f"mean_change_{c}_{g}_pp" for c in ("D_O", "D_A") for g in GROUPS),
    ],
    "S3_contributions": [f"contribution_{c}_{g}_pp" for c in CONTRASTS for g in GROUPS],
    "S4_boundaries": [
        "full_Lge2",
        "to_L0",
        "to_L1",
        "retained_Lge2",
        "full_D_A_pp",
        "within_D_A_pp",
        "omit_D_A_pp",
    ],
}


def items(fold):
    return {
        "S1_rankings": [fold["n"], fold["m"], *fold["ap"], *fold["delta"]],
        "S2_precision": [*fold["M"], *fold["DP"][2], *fold["DP"][1]],
        "S3_contributions": [v for row in fold["C"] for v in row],
        "S4_boundaries": [*fold["transition"], *fold["spatial"]],
    }


def typeset(field, value):
    if field.endswith("_pp"):
        return f"${value:+.4f}$"
    if field.endswith("_pct"):
        return f"${value:.4f}$"
    return format(value, ",d").replace(",", r"\,")


def spatial_block(folds):
    """Pool path counts, weight contributions equally and plot leave-one-out means."""
    rows = []
    means = {}
    for city, data in folds.items():
        totals = [sum(column) for column in zip(*(r["transition"] for r in data))]
        citywide, within, _ = zip(*(r["spatial"] for r in data))
        means[city] = mean(within)
        values = [typeset("c_pp", mean(values)) for values in (citywide, within)]
        negatives = [f"{sum(v < 0 for v in column)}/{len(data)}" for column in (citywide, within)]
        rows.append(" & ".join([city.title(), *map(str, totals), *values, *negatives]) + r" \\")
    coords = []
    for i, (zz, bj) in enumerate(zip(folds["zhengzhou"], folds["beijing"], strict=True)):
        coords.append(f"{i}/{zz['spatial'][2]:.7f}/{bj['spatial'][2]:.7f}")
    return {
        "%S4%": "\n".join(rows),
        "%PLOT%": ",".join(coords),
        "%ZMEAN%": f"{means['zhengzhou']:.7f}",
        "%BMEAN%": f"{means['beijing']:.7f}",
    }


def render(folds):
    """Retain full precision in CSV. Round only the typeset cells."""
    tex = (HERE / "template.tex").read_text(encoding="utf-8")
    files = {}
    replacements = spatial_block(folds)
    for key, fields in HEADINGS.items():
        out = io.StringIO()
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["city", "outer_fold", *fields])
        lines: list[str] = []
        for city, rows in folds.items():
            if lines:
                lines.append(r"\midrule")
            for number, row in enumerate(rows):
                values = items(row)[key]
                writer.writerow([city, number, *values])
                if key == "S4_boundaries":
                    continue
                labels = [city.title() if number == 0 else "", str(number)]
                labels.extend(typeset(k, v) for k, v in zip(fields, values, strict=True))
                lines.append(" & ".join(labels) + r" \\")
        files[key + ".csv"] = out.getvalue()
        if lines:
            replacements["%" + key.split("_")[0] + "%"] = "\n".join(lines)
    for token, content in replacements.items():
        if tex.count(token) != 1:
            raise ValueError(f"Expected exactly one {token} in the TeX template")
        tex = tex.replace(token, content)
    files[STEM + ".tex"] = tex
    return files


def compile_pdf(folder):
    with tempfile.TemporaryDirectory() as tmp:
        command = [
            "pdflatex",
            "-no-shell-escape",
            "-interaction=nonstopmode",
            "-halt-on-error",
            "-output-directory=" + tmp,
            STEM + ".tex",
        ]
        subprocess.run(command, cwd=folder, check=True)
        log = (Path(tmp) / (STEM + ".log")).read_text(encoding="utf-8", errors="replace")
        if "(2 pages," not in log or "Overfull " in log or "Missing character:" in log:
            raise ValueError("Check the page count, fonts and table widths in the LaTeX log.")
        (folder / (STEM + ".pdf")).write_bytes((Path(tmp) / (STEM + ".pdf")).read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", action="store_true", help="Also typeset both pages with pdfLaTeX.")
    args = parser.parse_args()
    files = render(build_folds())
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (OUTPUT / name).write_text(content, encoding="utf-8", newline="\n")
    if args.pdf:
        compile_pdf(OUTPUT)
    print(f"Supplementary tables S1 to S4 written to {OUTPUT}")


if __name__ == "__main__":
    main()
