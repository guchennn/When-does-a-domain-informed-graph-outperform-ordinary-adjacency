# -*- coding: utf-8 -*-
from __future__ import print_function
import os, json, sys, shutil, arcpy
from arcpy import mapping as m
root=open(os.path.join(os.path.dirname(__file__),'folder.txt'),'rb').read().decode('utf-8-sig')
base=os.path.join(os.environ['TEMP'],'ijgis_locator17','Locator','Locator')
mx=m.MapDocument(base+'.mxd')
mx.activeView='PAGE_LAYOUT'
if not mx.relativePaths:
    mx.relativePaths=True
    mx.save()
assert not m.ListBrokenDataSources(mx)
m.ExportToPDF(mx,base+'.pdf',resolution=600,image_quality='BEST',layers_attributes='NONE',georef_info=False,embed_fonts=True)
m.ExportToPNG(mx,base+'.png',resolution=450)
del mx
for ext in ('.mxd','.pdf','.png'):
    shutil.copy2(base+ext,os.path.join(root,'Locator'+ext))
mx=m.MapDocument(os.path.join(root,'Locator.mxd'))
assert mx.relativePaths and not m.ListBrokenDataSources(mx)
audit={'ArcGIS':arcpy.GetInstallInfo()['Version'],'broken':0,'relative_paths':True,'frames':{}}
for f in m.ListDataFrames(mx):
    km,expected={'China':(2000,88000)}[f.name]
    unit=f.extent.width/(f.elementWidth*10)
    print(f.name,f.spatialReference.name,unit,km*1000/unit)
    assert abs(unit-expected)<0.01
    assert abs(f.scale/1000-expected)<0.01
    for layer in m.ListLayers(mx,'',f):
        assert os.path.normcase(os.path.dirname(layer.dataSource))==os.path.normcase(os.path.join(root,'data'))
    audit['frames'][f.name]=dict(crs=f.spatialReference.name,scale=f.scale,bar_km=km,bar_mm=km*1000/unit)
assert len(audit['frames'])==1
with open(os.path.join(root,'ArcMap_check.json'),'w') as h:json.dump(audit,h,indent=2)
del mx
