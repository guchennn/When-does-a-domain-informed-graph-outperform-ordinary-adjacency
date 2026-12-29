# When does a domain-informed graph outperform ordinary adjacency? A diagnostic framework for graph-based urban flood-record ranking

This repository supports the Beijing (2023) and Zhengzhou (2021) flood-ranking experiments. It compares focal attributes alone (Own), eight-cell adjacency (Adj) and upstream flow connections (D8). The analysis separates changes in average precision (AP) by upstream path length and examines how those changes vary across neighbourhood definitions and evaluation conditions.

## Reproduce the paper

Run these commands from the repository root in a Python 3.13 environment.

```sh
python -m pip install -r ijgis/requirements.txt
python ijgis/prepare_inputs.py
python ijgis/rebuild.py
python ijgis/plot_figures.py
```

The [input manifest](ijgis/data_manifest.csv) maps 25 inputs to archived results. The scripts write five tables and the Figure 7 checks to `ijgis/generated/` and three plots to `ijgis/generated/figures/`. The [replication guide](ijgis/README.md) covers the simulations, checks, units and training commands.

| Paper item | Evidence and code |
| --- | --- |
| Figure 1 | [Study areas and locator](ijgis/maps/fig01/README.md). To assemble the map from the supplied panels, install `ijgis/maps/fig01/requirements.txt` with pip using `-r`, then run `python ijgis/maps/fig01/compose.py`. |
| Figure 2 | [Original framework diagram](ijgis/framework/framework.pdf) |
| Table 1 | [Operations for the 18 attributes](reproduction/final_audit/feature_operations.csv) |
| Table 2 and Figure 3 | [Controlled score shifts](ijgis/scripts/replay_scores.py) and [synthetic chains](ijgis/scripts/replay_chains.py) |
| Table 3 and Figure 4 | [Paired AP contributions by path length](ijgis/check_table3.py) and [spatial group checks](ijgis/check_spatial_groups.py) |
| Figures 5 and 6 | [ArcMap instructions](ijgis/README.md#zonal-maps), [long-path contributions](ijgis/maps/fig05/) and [zonal rank changes](ijgis/maps/fig06/) |
| Table 4 | [Agreement between the two reference comparisons](reproduction/final_audit/local_references/reference_direction_agreement.csv) |
| Table 5 | [AP under different background weights and sampling schemes](ijgis/rebuild.py) |
| Supplementary Tables S1–S4 and Figure S1 | [Two-page supplement](ijgis/supplementary/Supplementary_Material.pdf), [fold-level data](ijgis/supplementary/tables/) and [reproduction instructions](ijgis/supplementary/) |
| Figure 7 | [Independent model selection](reproduction/selection_alignment/Runner.md), [adjacency controls](reproduction/adjacency_attribute_completion/README.md) and [plotting code](ijgis/plot_figures.py) for 24 conditions |

## Data access

The public files support recalculation from aggregate city results and replay of synthetic experiments. The map layers contain boundaries and display classes. Individual reports, linked cell labels and cell-level predictions are excluded. Refitting the city models requires [provider approval for CrowdFlood v1](https://zenodo.org/records/19921295) and the [original training environment](REPRODUCE.md).

The [historical guide](README_original.md) preserves the earlier experiments and software attribution. Archived table and figure numbers follow the earlier manuscript. The [MIT licence](LICENSE) covers code. Source data and [map layers](ijgis/README.md#zonal-maps) retain their own terms.
