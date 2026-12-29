# Supplementary material

[Read the two-page supplement](Supplementary_Material.pdf) or inspect the [fold-level tables](tables/).
The tables cover Beijing in 2023 and Zhengzhou in 2021. Each city has five spatial test folds numbered 0 to 4. The files contain aggregate counts and statistics. They contain no individual reports, coordinates or cell scores.

## Rebuild from a fresh checkout

From the repository root, run the following command with Python 3.12 or 3.13.

```sh
python ijgis/supplementary/build.py
```

The command needs only the Python standard library. It reads the archived results directly and writes four CSV files and a standalone `Supplementary_Material.tex` to `ijgis/generated/supplementary/`. Add `--pdf` to compile the two pages with pdfLaTeX. The TeX packages include Latin Modern, amsmath, array, booktabs, geometry and TikZ. The plot is a vector graphic embedded in the TeX source.

## Read the tables

| Material | Fold data | Calculation |
| --- | --- | --- |
| Table S1 | [Rankings](tables/S1_rankings.csv) | Full-fold average precision (AP) and paired differences for focal attributes alone (O), ordinary eight-cell adjacency (A) and direct upstream neighbours (D). |
| Table S2 | [Threshold precision](tables/S2_precision.csv) | Recorded-cell counts and mean paired changes in threshold precision for groups with zero, one or at least two upstream edges. |
| Table S3 | [Group contributions](tables/S3_contributions.csv) | Each group's mean change times its share of recorded cells. The three contributions sum to the matching difference in S1. |
| Table S4 and Figure S1 | [Spatial checks](tables/S4_boundaries.csv) | Counts of long-path cells before and after removing links across folds, both assignments of the D minus A contribution, and four-fold means after omitting each fold. |

`_pct` denotes percentages and `_pp` denotes percentage points. In differences, the second model is subtracted from the first. `Lge2` means a longest upstream path of at least two edges. The PDF rounds values for display. The CSV files retain the calculated precision.

## From fits to city summaries

[fold_data.py](fold_data.py) matches the three fixed aggregation models by city, fold, training sample and refit. It checks the contribution identities in each of the 150 matched sets. AP uses all eligible test cells with equal weights. The 15 fits in each fold receive equal weight. The five fold means then receive equal weight. Recorded-cell counts are summed once per fold.

For Zhengzhou, 233 of 791 recorded cells have long upstream paths. This gives the 29.5% share of records. Dividing the mean long-path contribution by the mean overall D minus A difference gives 71.9% of the net loss. The latter uses the unrounded entries in Tables S3 and S1.

For Table S4, start with the citywide long-path group. Sum the four count columns across folds, average the two contribution columns and count negative entries in each. In Figure S1 the point for fold `f` is the mean of the other four `within_D_A_pp` values. Predictions stay fixed. The two vertical coloured lines mark the five-fold means.

The [input manifest](../data_manifest.csv) maps the study tables to their source files. The additional checks use [fold contributions](../checks/fold_contributions.csv) and [groups traced on the city graph](../../reproduction/final_audit/local_references/full_graph_group_folds.csv). [build.py](build.py) fills the tables and Figure S1 in [the template](template.tex). Run `python -m pytest -q tests/test_supplementary_folds.py` to check the results.
