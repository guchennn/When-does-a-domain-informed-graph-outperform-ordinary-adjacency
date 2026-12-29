"""Build comparison zones and undirected counts for ArcMap. Uses archived geometry and held-out ranks."""
from pathlib import Path
import os,json
import numpy as np
import pandas as pd
import geopandas as gp
import shapely as sh
from shapely.geometry import Point,LineString
T=Path(os.environ['TEMP'])/'ijgis_arcmap'
DATA=Path(os.getenv("CEUS_ROOT","."))/'data'
OUT=T/'Comparisons'/'data'
OUT.mkdir(parents=True,exist_ok=True)
RES={}
for city,short,province,epsg in [('beijing','bj','hebei',32650),('zhengzhou','zz','henan',32649)]:
    root=DATA/'interim'/city
    a=gp.read_parquet(root/'admin_aoi.parquet').to_crs(epsg)
    region=a.geometry.iloc[0]
    places=gp.read_file(DATA/'raw/cartographic_reference_20261011'/(province+'.gpkg'),layer='gis_osm_adminareas_a_free',bbox=tuple(a.to_crs(4326).total_bounds),engine='pyogrio').to_crs(epsg)
    t=places[places.fclass=='admin_level8'].copy()
    d=places[places.fclass=='admin_level6'].copy()
    t['level']=8;d['level']=6
    # Only the uncovered portion of each intersecting county contributes to the fallback.
    d.geometry=d.geometry.difference(sh.union_all(t.geometry))
    zones=pd.concat([t,d],ignore_index=True)
    zones.geometry=zones.geometry.intersection(region)
    zones=zones[zones.area>1].copy().reset_index(drop=True)
    zones['uid']=zones.index.astype('int32')+1
    p=pd.read_csv(T/'input'/(city+'_rank.csv'))
    coords=gp.GeoDataFrame(p,geometry=gp.points_from_xy(p.x,p.y),crs=epsg)
    cell=gp.sjoin(coords,zones[['uid','level','geometry']],how='left',predicate='within')
    assert len(cell)==len(p) and cell.uid.notna().all() and cell.grid_id.is_unique
    cell['gain']=cell.delta_adj.clip(lower=0)
    cell['loss']=(-cell.delta_adj).clip(lower=0)
    tab=cell.groupby('uid').agg(n=('x','size'),x=('x','mean'),y=('y','mean'),gain=('gain','mean'),loss=('loss','mean'),own=('delta_own','mean'),adj=('delta_adj','mean'))
    assert np.allclose(tab.gain-tab.loss,tab.adj)
    assert not (tab.own*tab.adj==0).any()
    tab['kind']=np.select([(tab.own>0)&(tab.adj>0),(tab.own<0)&(tab.adj<0),(tab.own>0)&(tab.adj<0)],[1,2,3],default=4)
    print(city,len(tab),tab.kind.value_counts().to_dict(),tab[['gain','loss']].quantile([0,.10,.25,.50,.65,.8,.90,1]),flush=True)
    for name in ('gain','loss'):
        tab[name+'code']=1+np.digitize(tab[name],[.5,1.,1.5,2.,2.5])
    def write(df,name):
        for key in df.select_dtypes(include='integer').columns:
            df[key]=df[key].astype('int32')
        df.to_file(OUT/(short+'_'+name+'.shp'),index=False,encoding='UTF-8',engine='pyogrio')
    def gdata(row,geom):
        return gp.GeoDataFrame(row,geometry=geom,crs=epsg)
    aij=zones[['uid','level','geometry']].merge(tab.reset_index(),on='uid',how='inner')
    def poly(g):
        if g.geom_type in ('Polygon','MultiPolygon'):return g
        return sh.union_all([v for v in sh.get_parts(g) if v.geom_type in ('Polygon','MultiPolygon')])
    aij.geometry=aij.geometry.apply(poly)
    assert aij.is_valid.all()
    print(city,aij.total_bounds,'min/max',tab.n.min(),tab.n.max(),flush=True)
    write(aij.drop(columns=['x','y']),'zones')
    write(gdata({'id':[1]},[region.boundary]),'outline')
    # Unique representative of each region: the actual evaluation cell nearest to the mean location.
    xy=cell.join(tab[['x','y']],on='uid',rsuffix='_mean')
    xy['dist']=(xy.x-xy.x_mean)**2+(xy.y-xy.y_mean)**2
    xy=xy.sort_values(['uid','dist','grid_id']).drop_duplicates('uid').set_index('uid')
    edges=pd.read_csv(T/'input'/(city+'_links.csv'))
    mapping=cell.set_index('grid_id').uid
    u,v=edges.source.map(mapping),edges.target.map(mapping)
    assert u.notna().all() and v.notna().all()
    edges['i']=np.minimum(u,v);edges['j']=np.maximum(u,v)
    cross=edges[edges.i!=edges.j]
    groups=cross.groupby(['i','j','graph']).size().unstack(fill_value=0)
    assert (groups.Adj%2==0).all()
    groups.Adj=groups.Adj//2
    assert (groups.D8<=groups.Adj).all()
    details={'total_cells':len(cell),'number_of_zones':len(tab),'level8_cells':int((cell.level==8).sum()),'coarser_cells':int((cell.level==6).sum()),'zone_levels':aij.level.value_counts().to_dict(),'directions':tab.kind.value_counts().to_dict(),'zone_sizes':list(map(int,[tab.n.min(),tab.n.median(),tab.n.max()]))}
    for name in ['Adj','D8']:
        q=groups[groups[name]>0].reset_index()
        q['count']=q[name].astype(int)
        print(city,name,len(q),int(q['count'].sum()),q['count'].quantile([0,.1,.25,.4,.5,.65,.8,.95,1]).tolist(),flush=True)
        classes=[5,10,20,40,80]
        q['grade']=1+np.digitize(q['count'],classes)
        lines=[LineString([xy.geometry.loc[i],xy.geometry.loc[j]]) for i,j in zip(q.i,q.j)]
        write(gdata(q[['i','j','count','grade']].copy(),lines),name.lower())
        ids=np.unique(q[['i','j']].values.ravel())
        write(xy.loc[ids,['geometry']].reset_index(),'nodes'+name.lower())
        details[name]={'interregional_contacts':int(q['count'].sum()),'edges_drawn':len(q),'nodes':len(ids),'by_class':q.grade.value_counts().to_dict(),'total_contacts':int((edges.graph==name).sum())//(2 if name=='Adj' else 1)}
    RES[city]=details
(Path(__file__).parent/'zone_checks.json').write_text(json.dumps(RES,indent=2),'utf8')
