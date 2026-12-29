# When does a domain-informed graph outperform ordinary adjacency? A diagnostic framework for graph-based urban flood-record ranking

This directory links the [archived numerical inputs](data_manifest.csv) to each table and figure. The city analyses start from aggregate results. The two synthetic experiments can be run from generated observations. No network access is needed after installing the numerical dependencies.

## Start here

Run these commands from the ijgis directory in a Python 3.13 environment. The numerical scripts were checked on Python 3.13.5. The ArcMap commands below require a separate Esri installation. The output directory `generated/` can be recreated.

```sh
python -m pip install -r requirements.txt
python prepare_inputs.py
python rebuild.py
python scripts/replay_scores.py
python scripts/replay_chains.py
python plot_figures.py
```

The preparation step creates 25 input tables in the ignored data directory. It copies 24 existing tables and filters the redistribution estimates from the archived replicates. Running it again refreshes these local copies. The rebuild script reconstructs the table entries and 24 condition contrasts, verifies paired estimates, exports CSV files and runs the four-bank synthetic example. The score replay regenerates the 4,800 Gaussian test datasets. The chain replay fits one network to a synthetic grid as a short test. The plotting script draws Figures 3, 4 and 7 from saved summaries. Use `python plot_figures.py --all-formats` for SVG, 600 dpi PNG and TIFF in addition to the default PDFs. Fonts fall back from Times New Roman to Liberation Serif or DejaVu Serif. Running Python with optimisation disabled preserves the numerical assertions.

## Where each result comes from

| Item | Inputs and operation |
|---|---|
| Figure 1 | Use [the Figure 1 instructions](maps/fig01/README.md) to compose the elevation panels and locator. The ArcMap route can regenerate the locator. Its boundaries are spatial context only. |
| Figure 2 | The [original vector diagram](framework/framework.pdf) describes the method and has no experimental data. |
| Table 1 | `data/feature_operations.csv` lists source, unit, coverage and operation for all 18 attributes. Its order follows the feature ledger. |
| Table 2 and Figure 3a | `scripts/replay_scores.py` replays all three score-shift scenarios at four offsets and two group compositions. It uses 128-point Gaussian quadrature. `data/score.csv` supplies population and simulated summaries. `data/score_redistribution.csv` contains the plotted per-replicate subset. |
| Figure 3b and the edge-removal experiment | `data/grid_contrasts.csv` and `data/support_grid.csv` give grid-level outcomes. Each of ten replicates averages five grids. The code verifies the study means, ranges and signs against `chain.csv` and `cut.csv`. Zero-signal truncation was not run. |
| Table 3 and Figure 4 | `data/fit_contributions.csv` contains paired effects from 150 city, fold, draw and refit combinations. `data/local.csv` supplies fold statistics including background ranks. `rebuild.py` checks the five-fold means and paired intervals in `summary.csv`. |
| Spatial checks in Section 3.2 | `check_table3.py` and `check_spatial_groups.py` provide standard-library checks. `data/transition_matrix.csv`, `leave_one_fold_out.csv`, `group_definition_sensitivity.csv` and `full_graph_group_summary.csv` describe group migration and sensitivity to omitting a fold. |
| Figure 5 | `maps/fig05/` includes the long-path AP classes. For each recorded cell, average the 15 paired D8 minus Adj precision differences, multiply by 100, divide by that fold's number of recorded cells and by five, then sum over the reporting zone. |
| Table 4 and top-decile recall | `data/main_units.csv` gives model-wise fit summaries. `reference_direction_agreement.csv` counts the signs of the two comparisons after averaging the 15 paired changes for each record. `sites.csv` supplies marginal directions. |
| Figure 6 | `maps/fig06/` supplies the classes of mean gains, losses and reference ordering. The two magnitude maps average the positive and negative parts over **all** eligible cells in each zone, including zero for changes in the opposite direction. |
| Figure 7 | `data/unit_metrics.csv` contains 1,080 matched units. The 120 fold means in `fold_values.csv` yield the 24 conditions in `conditions.csv`. The export contains both D8 contrasts, of which the figure uses D8 minus Adj. |
| Table 5 | `main_units.csv` yields equal-weight AP, reweighted AP and sampled AP. `baseline.csv` and `paired.csv` provide comparison values. The output also includes the top-decile recall comparison. |
| Tables S1–S4 and Figure S1 | Run `python supplementary/build.py --pdf` to regenerate the [supplement](supplementary/Supplementary_Material.pdf) and [four CSV tables](supplementary/tables/) from the archived results. The [guide](supplementary/) explains the fold numbers, units and spatial checks. |

### Units and averaging

Own uses only focal attributes. Adj uses eight-cell adjacency. D8 uses direct upstream neighbours. Codes G0, G1 and G2 identify these three variants. FF denotes fixed aggregation and SAGE denotes GraphSAGE. Groups 0, 1 and 2 stand for zero, one and at least two upstream edges. Raw AP is a proportion. Columns marked `_pp` report percentage points.

Averaging takes place within a test fold before equally weighting the five folds. Paired resampling uses 10,000 common five-fold draws with seed 20261011. These intervals describe sensitivity to spatial holdouts. Reweighting gives all background cells combined ten times the positive weight. Sampling averages three shared banks of ten background cells per positive.

### Synthetic experiments

The score experiment uses independent random streams indexed by composition, scenario, shift and replicate. The shared seed is 2026110803 with phase 1 for test draws. The replay compares unrounded AP differences and group contributions at equal weights. Extra calibration fields in the source tables are retained for provenance.

For the chain experiment, `config/chain.json` records the frozen design. The two original CPU fitting modules under `scripts/` are called by `replay_chains.py`. The wrapper computes both evaluation weights directly from fitted threshold terms, without loading cache files. Its optional modes are computationally expensive.

```sh
python scripts/replay_chains.py --mode grid
python scripts/replay_chains.py --mode full
```

The grid check uses the first grid at signal 0.5. Full mode fits all 150 grids and compares each against the aggregate record. Set the BLAS thread count to one before starting to limit oversubscription. Refitting may vary across numerical libraries. The output in `generated/chains/` records absolute discrepancies in percentage points. The supplied results are never replaced. The original modules also contain an optional cache workflow. Only use cache files that you generated yourself.

### Optional demonstration of city-model fitting

With PyTorch 2.8 installed, run `python scripts/mock_city.py` on a CPU. Two artificial grids illustrate all 24 combinations of predictor family, feature count, label budget and grid. The script constructs separate training and test graphs, fits Own, Adj and D8 variants and checks contribution additivity at equal weights, at a 1:10 ratio and on three shared background samples. Its 72 fits use small generated grids, eight epochs, a single training/test split and a single draw. It intentionally omits the full inner selection and spatial validation cycle. The output `generated/mock_city.csv` is a programming example only. The empirical estimates in the article come from the five-fold aggregate evidence, never from this example.

### Zonal maps

Use Windows PowerShell with ArcGIS Desktop 10.8, its ArcObjects assemblies, a Desktop licence and the corresponding ArcGIS Python 2.7 interpreter. Run the following commands from the ijgis directory. Adjust the Python executable path to the local installation.

```powershell
& .\maps\fig05\build.ps1
& .\maps\fig06\build.ps1
& 'C:\Python27\ArcGIS10.8\python.exe' .\maps\export.py
```

The two outputs are `APpaper/Long_paths.pdf` and `Comparisons/Zonal_rank.pdf` under `%TEMP%/ranking_review_figures/`. The export checks all eight data frames, their projections, visible counts and layer connections. Beijing uses WGS 84 / UTM 50N and Zhengzhou uses 49N. The maps show 186 Beijing zones and 68 Zhengzhou zones. The detached Beijing zone 175 is hidden in the layout and retained in the analysis.

In Figure 5, class 0 means no long-path records. Classes 1 to 6 have lower cut points at negative infinity, −0.005, −0.001, 0, 0.001 and 0.005 pp. In Figure 6, six classes use cut points of 0.5, 1, 1.5, 2 and 2.5 pp. The four reference classes are D8 above both, D8 below both, Own < D8 < Adj and Adj < D8 < Own. The data expose the published classes only. Zone-level record counts and unrounded local contributions are excluded.

Boundary sources for Figures 5 and 6 are geoBoundaries (Runfola et al., cited in the paper) and [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright), from the October 2026 Geofabrik extract. The derived OpenStreetMap boundary database is provided under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The boundaries give a common reporting geography for both storms.

## Data access and limits

The [CrowdFlood v1 record](https://zenodo.org/records/19921295) has restricted source files. Access is subject to provider approval. Location privacy precludes distributing individual reports, text, record coordinates, linked cell labels or cell-level scores in this package. The illustrative CSV in `example/` contains only artificial rows. Its diagnostic uses a full-bank midpoint for the auxiliary ranking readout. The paper's background-relative rank is implemented in the chain experiment and is reported in the city aggregates.

The city evidence permits recalculation of fit-to-fold averages, contributions, recall contrasts, paired intervals and map displays. It cannot recover individual predictions, rerun the original city training, or reproduce the private spatial join from source observations. The city training software is in the repository root. This directory contains standalone analyses and generated-data examples. See the manuscript for the original data citations.

## Verify archived experimental evidence

Run these commands from the repository root in the [original Python 3.12 environment](../README_original.md#install).

```sh
python -I -S reproduction/final_audit/scripts/verify_aggregates.py
python -I -S reproduction/selection_alignment/verify_tables.py
python reproduction/adjacency_attribute_completion/verify_aggregates.py
python reproduction/controlled_validation/controlled_ranking/test_validation.py
python reproduction/controlled_validation/verify_published.py
```

## Refit with separately authorised city data

The [original data instructions](../README_original.md#data) list providers and versions. **CrowdFlood v1 files require separate access to the [Zenodo source record](https://zenodo.org/records/19921295)**. The public metadata do not grant file access. Keep reports, precise positions, original labels, predictions, credentials and data held under provider terms outside the repository. Do not commit temporary ArcMap products or fitted caches. New fits and aggregate checks answer different questions.

Follow the Python 3.12 setup, preparation, freeze, probe and training sequence in [REPRODUCE.md](../REPRODUCE.md#prepare-the-data) in a fresh working copy. For existing DSM and final-grid products, follow its post-DSM route and preserve existing locks. The full 18-attribute, 100-positive main run supplies the four city/predictor baselines. For the remaining conditions, run each series separately in the original training environment.

```sh
python scripts/run_independent_attribute_controls.py plan
python scripts/run_independent_attribute_controls.py plan --adjacency
```

For each series replace `plan` in sequence with `check-inputs`, `freeze`, `probe`, then `train`. Keep the `--adjacency` flag on every invocation of the second series. The expected plans have 130 blocks each, with 520 Own/D8 selections and 260 Adj selections. The latter uses the original frozen G1 configuration, a distinct run namespace and separate choices and epochs for each predictor. Both depend on the prepared inner and outer banks and the training environment. The historical GPU runs have not been repeated using this adapter. Refer to the validated exports for the exact published numbers.

The legacy [historical overview](../README_original.md) and [run notes](../REPRODUCE.md) preserve provider credits and the original experiment context. [OpenStreetMap terms](https://www.openstreetmap.org/copyright) apply to the map database. The MIT code licence does not supersede source data terms.
