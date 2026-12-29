"""Check the supplementary calculations against independent archived totals."""

import csv
import unittest
from pathlib import Path
from statistics import mean
from unittest.mock import patch

from ijgis.supplementary import build, fold_data

ROOT = Path(__file__).resolve().parents[1]


class SupplementaryFoldTests(unittest.TestCase):
    def test_published_tables_and_figure_match_the_folds(self):
        data = fold_data.build_folds()
        files = build.render(data)
        for name in build.HEADINGS:
            path = build.HERE / "tables" / (name + ".csv")
            self.assertEqual(files[path.name], path.read_text(encoding="utf-8"))

        tex = files["Supplementary_Material.tex"]
        self.assertEqual(tex.count(r"\tabtitle{"), 4)
        self.assertIn(r"\textbf{Figure S1.}", tex)
        for i, bj in enumerate(data["beijing"]):
            zz = data["zhengzhou"][i]
            self.assertIn(f"{i}/{zz['spatial'][2]:.7f}/{bj['spatial'][2]:.7f}", tex)
        rows = data["zhengzhou"]
        count_share = sum(r["M"][2] for r in rows) / sum(r["m"] for r in rows)
        loss_share = mean(r["C"][1][2] for r in rows) / mean(r["delta"][1] for r in rows)
        for share in (count_share, loss_share):
            self.assertIn(f"{100 * share:.1f}" + r"\%", tex)
        for value in (rows[1]["DP"][1][2], rows[1]["C"][1][2], rows[1]["delta"][1]):
            self.assertIn(f"{value:.4f}", tex)

    def test_fold_order_units_and_spatial_totals(self):
        result = fold_data.build_folds()
        self.assertEqual(list(result), ["beijing", "zhengzhou"])
        with (ROOT / "results/performance/main_folds.csv").open(encoding="utf-8-sig") as stream:
            scores = {
                (r["city"], int(r["outer_fold"]), r["variant"]): r for r in csv.DictReader(stream)
            }
        with (ROOT / "ijgis/checks/path_counts.csv").open(encoding="utf-8-sig") as stream:
            paths = {r["city"]: r for r in csv.DictReader(stream)}

        for city, rows in result.items():
            self.assertEqual(len(rows), 5)
            for i, row in enumerate(rows):
                self.assertEqual(
                    set(row), {"n", "m", "ap", "delta", "M", "C", "DP", "transition", "spatial"}
                )
                for j, variant in enumerate(("FF-G0-1", "FF-G1-1", "FF-G2-1")):
                    reference = scores[city, i, variant]
                    self.assertEqual(row["n"], int(reference["domain_count"]))
                    self.assertEqual(row["m"], int(reference["positive_count"]))
                    self.assertAlmostEqual(
                        row["ap"][j], 100 * float(reference["full_background_ap"])
                    )
                self.assertEqual(sum(row["M"]), row["m"])
                for j, (a, b) in enumerate(((1, 0), (2, 1), (2, 0))):
                    self.assertAlmostEqual(row["delta"][j], row["ap"][a] - row["ap"][b])
                    self.assertAlmostEqual(sum(row["C"][j]), row["delta"][j])
                    for g in range(3):
                        weighted = row["M"][g] / row["m"] * row["DP"][j][g]
                        self.assertAlmostEqual(row["C"][j][g], weighted)
                self.assertEqual(row["transition"][0], sum(row["transition"][1:]))
                self.assertEqual(row["transition"][3], row["M"][2])
                self.assertEqual(row["spatial"][1], row["C"][1][2])
                remaining = [other["C"][1][2] for j, other in enumerate(rows) if i != j]
                self.assertAlmostEqual(row["spatial"][2], mean(remaining))
            fields = (
                "whole_multihop",
                "multihop_to_zero",
                "multihop_to_onehop",
                "heldout_multihop",
            )
            self.assertEqual(
                [sum(column) for column in zip(*(r["transition"] for r in rows))],
                [int(paths[city][field]) for field in fields],
            )

    def test_duplicate_units_are_rejected(self):
        with (
            patch.object(fold_data, "_read", return_value=[{"id": "a"}, {"id": "a"}]),
            self.assertRaisesRegex(ValueError, "Duplicate key"),
        ):
            fold_data._index(Path("units.csv"), "id")

    def test_inconsistent_archives_are_rejected(self):
        data = fold_data._inputs()
        group = ("beijing", "0", "D8 - adjacency", "2", "ap_contribution")
        fit = data["fits"]["beijing", "0", "1", "NEURAL-1", "D8 - adjacency", "2"]
        cases = [
            (fit, "ap_contribution", str(-float(fit["ap_contribution"]))),
            (data["matrix"]["beijing", "0", "positive", "1", "2"], "count", "1"),
            (data["omit"][group], "mean", "nan"),
            (data["summary"]["beijing", *group[2:]], "negative_folds", "-1"),
        ]
        with patch.object(fold_data, "_inputs", return_value=data):
            for row, field, value in cases:
                with (
                    self.subTest(field=field),
                    patch.dict(row, {field: value}),
                    self.assertRaises(ValueError),
                ):
                    fold_data.build_folds()
