# Figure 1. Beijing and Zhengzhou

The left panel locates the two cities on a blank map of China. The panels on the right reproduce the original city maps. Grey shading on the right marks the study extent. The red polygons on the national map indicate the cities, not observations. All three scales are independent.

## Rebuild the figure

Use a writable copy of this directory. Python 3 with PyMuPDF is sufficient to assemble the two PDF inputs.

```powershell
python -B compose.py
```

The output is Study_areas.pdf (144 mm wide) and a 450 dpi preview. The script inserts the two PDF pages at their original aspect ratios. It checks the compressed bytes of the two elevation images against City_terrain.pdf. The vector text, scale bars, graticule labels and markers scale together. City_terrain.pdf is the original two-panel cartographic artwork supplied for the article. It is a fixed input to the layout, not a reconstruction from a screenshot. The underlying elevation model is not redistributed here.

To regenerate Locator.pdf from the included shapefiles on Windows, use ArcGIS Desktop 10.8, its licensed ArcObjects assemblies, .NET Framework and the ArcGIS Python 2.7 interpreter. Check the interpreter path in Build.ps1. Run one build at a time.

```powershell
& .\Build.ps1
```

Build.ps1 compiles Locator.cs and builds Locator.mxd with relative paths. The two leader lines refer to the right-hand panels of the assembled figure. The ArcMap document contains only the national panel. The export script checks the data links and projected scale before invoking the separate PDF layout step. The map uses a WGS 84 Albers equal-area projection with a central meridian of 105° E and standard parallels at 25° N and 47° N. The north arrow indicates grid north. Black, white and black sections span 0–500, 500–1,000 and 1,000–2,000 km respectively, matching the quarter, quarter and half divisions in the two original city maps. The 2,000 km scale bar measures 22.73 mm at the original locator scale of 1:88,000,000. The two city scale bars each represent 100 km at different magnifications.

## Geometry sources

- National and provincial lines from [GMT China, China Geospatial Data v0.4.0](https://github.com/gmt-china/china-geospatial-data/tree/v0.4.0), CN-border-L1.gmt and CN-border-La.gmt. Source credit as specified in the [CN-border documentation](https://docs.gmt-china.org/latest/dataset/CN-border/). 引自全国地理信息资源目录服务系统 www.webmap.cn。The original 1:1,000,000 national database is the 2021 edition. The locator uses generalised linework, including the offshore islands and maritime lines. It is a research illustration, not an officially approved standard map.
- City locator polygons © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/), based on the project’s October 2026 extracts. No flood report coordinates are included.
- To regenerate the three layers from their upstream files, use Python 3 with GeoPandas, Shapely and pyproj. Run `python prepare.py DATA_ROOT GMT_FOLDER`. DATA_ROOT must contain raw/cartographic_reference_20261011/beijing_boundary.geojson and zhengzhou_boundary.geojson in that subdirectory. GMT_FOLDER must contain the two .gmt files named above. This step is unnecessary for plotting from the provided shapefiles.
