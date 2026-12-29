"""Generate geometry only. No posts, coordinates of reports, or model outputs are read."""
import sys,json,hashlib
from pathlib import Path
import geopandas as gp, shapely as sh
from pyproj import CRS
here=Path(__file__).resolve().parent
out=here/'data'
out.mkdir(exist_ok=True)
if len(sys.argv) not in (3,4): raise SystemExit("python prepare.py DATA_ROOT GMT_FOLDER")
root,gmt=map(Path,sys.argv[1:3])
crs=CRS.from_proj4('+proj=aea +lat_1=25 +lat_2=47 +lon_0=105 +lat_0=0 +datum=WGS84 +units=m')
def readgmt(code):
    f=gmt/f'CN-border-{code}.gmt'
    print(code,hashlib.sha256(f.read_bytes()).hexdigest())
    parts=[]; a=[]
    for row in f.read_text(encoding='utf8').splitlines():
        if row.startswith('>'):
            if len(a)>1: parts.append(sh.LineString(a))
            a=[]
        elif row and not row.startswith('#'): a.append(tuple(map(float,row.split()[:2])))
    if len(a)>1: parts.append(sh.LineString(a))
    return gp.GeoSeries(parts,crs=4326).to_crs(crs)
stats={}
def save(name,g):
    geom=gp.GeoDataFrame({'fidkey':range(len(g))},geometry=g.reset_index(drop=True),crs=g.crs)
    geom.to_file(out/(name+'.shp'),index=False,encoding='UTF-8')
    prj=out/(name+'.prj')
    prj.write_text(prj.read_text().replace('PROJCS["unknown"','PROJCS["China_Albers_Equal_Area"'))
    stats[name]={'bounds' :list(g.total_bounds),'n':len(g)}
    print(name,stats[name],flush=True)
for code,n in [('L1','nation'),('La','province')]:
    if '--reuse' in sys.argv:
        continue
    lines=readgmt(code)
    save(n,lines.simplify(650,preserve_topology=True))

locations=[]
for city in ['beijing','zhengzhou']:
    admin=gp.read_file(root/'raw'/'cartographic_reference_20261011'/(city+'_boundary.geojson'))
    body=admin.geometry.to_crs(crs).union_all().simplify(300)
    locations.append(body)
    print(city,body.bounds,body.centroid,29+(body.centroid.x+210000)/88000,45+(3190000-body.centroid.y)/88000)
save('locations',gp.GeoSeries(locations,crs=crs))
for n in ['nation','province']:
    frame=gp.read_file(out/(n+'.shp'))
    stats[n]=dict(bounds=list(frame.total_bounds),n=len(frame))
(here/'geometry.json').write_text(json.dumps(stats,indent=2))
