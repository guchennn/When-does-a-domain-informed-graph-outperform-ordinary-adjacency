"""ArcGIS Desktop 10.8 / Python 2.7. Build layouts first with the two PowerShell scripts."""
from __future__ import print_function
import os
import arcpy
from arcpy import mapping

for folder, layout, n in [('APpaper', 'Long_paths', 2), ('Comparisons', 'Zonal_rank', 6)]:
    root = os.path.join(os.environ['TEMP'], 'ranking_review_figures', folder)
    stem = os.path.join(root, layout)
    doc = mapping.MapDocument(stem + '.mxd')
    doc.activeView = 'PAGE_LAYOUT'
    frames = mapping.ListDataFrames(doc)
    assert len(frames) == n and not mapping.ListBrokenDataSources(doc)
    for frame in frames:
        code = frame.spatialReference.factoryCode
        assert code in (32650, 32649)
        zones = [layer for layer in mapping.ListLayers(doc, '', frame)
                 if layer.supports('DATASOURCE') and layer.dataSource.lower().endswith('_zones.shp')]
        assert len(zones) == 1
        count = int(arcpy.GetCount_management(zones[0]).getOutput(0))
        assert count == (186 if code == 32650 else 68)
        print(layout, frame.name, code, count)
    mapping.ExportToPDF(doc, stem + '.pdf', resolution=600, image_quality='BEST',
                        layers_attributes='NONE', georef_info=False, embed_fonts=True)
    del doc
