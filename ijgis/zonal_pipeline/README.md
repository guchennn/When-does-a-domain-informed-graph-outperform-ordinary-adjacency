# Rebuild the reporting zones from authorised historical inputs

For reproduction of the published layouts alone, use the reduced public layers in [the map guide](../README.md#zonal-maps). The scripts here document the preceding aggregation stage. They use the historical run namespace and will fail on incompatible or missing inputs.

The original preparation requires a separate, protected research directory containing the final cell and label ledgers, outer partitions and graph edges, terrain-derived D8 edges, the historical test-node structure and map-cell parquet products, the archived prediction receipts and files listed in the local-reference manifest, and the October 2026 Geofabrik administrative layers. The original municipal masks use geoBoundaries. The scripts use Python 3, NumPy, pandas, PyArrow, GeoPandas, Shapely and Pyogrio. Run in an isolated, private working copy with a private temporary folder. Cell-level output must remain there.

Run `python ../prepare_inputs.py` first. Set `CEUS_ROOT` to that authorised input directory in PowerShell. Run from this directory.

```powershell
$src = '08_ArcMap/Maps/source'
python "$src/prepare.py" --root "$env:CEUS_ROOT"
python "$src/ranks.py" --root "$env:CEUS_ROOT"
python "$src/links.py"
python "$src/zones.py"
New-Item -ItemType Directory -Force -Path '08_ArcMap/Maps/data' | Out-Null
Copy-Item -Path "$env:TEMP/ijgis_arcmap/Comparisons/data/*_zones.*" -Destination '08_ArcMap/Maps/data'
python 09_IJGIS_AP_map/source/aggregate.py
python 10_ArcMap_AP/source/classify.py
```

The historical pipeline first checks the order of score thresholds and links each cell centre to the clipped township or subdistrict. Uncovered cells use county remainders. For Figure 5 the mapped fields are uid and class2. For Figure 6 they are uid, gaincode, losscode and kind. Only those fields and the display outlines are shared for cartography. Always exclude the interim per-cell files, raw reference layers and detailed small-area counts. The aggregated classes provided for Figures 5 and 6 have already been staged in `../maps/`. The detached north-western zone remains in the analysis.

The administrative database derives from [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright), via the October 2026 Geofabrik extract under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
