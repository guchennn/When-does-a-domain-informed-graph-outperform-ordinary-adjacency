"""Recover the Table 3 contrast from paired predictions and join positive cells to zones."""
from pathlib import Path
import os, tempfile, shutil
import geopandas as gp
import numpy as np
import pandas as pd

home = Path(__file__).resolve().parents[1]
zone_dir = home.parent / '08_ArcMap/Maps/data'
base = Path(tempfile.gettempdir()) / 'ijgis_arcmap'
raw = Path(os.environ.get('IJGIS_INPUTS', str(base / 'input')))
tab = pd.read_csv(home.parents[1] / 'data/summary.csv')
ref = tab.query("condition=='full_domain' and contrast=='D8 - adjacency' and metric=='ap_contribution'").set_index(['city','group']).mean_pp
out = home / 'data'
out.mkdir(exist_ok=True)
rows = []
for city, k, crs in [('beijing','bj',32650),('zhengzhou','zz',32649)]:
    a = pd.read_csv(raw / (city + '.csv'),float_precision='round_trip')
    a = a.loc[a.positive == 1].copy()
    assert a.grid_id.is_unique and a.adj.notna().all() and set(a.L)=={0,1,2}
    z = gp.read_file(zone_dir / (k + '_zones.shp'))[['uid','level','geometry']]
    assert z.crs.to_epsg() == crs and z.uid.is_unique
    g = gp.GeoDataFrame(a,geometry=gp.points_from_xy(a.x,a.y),crs=crs)
    y = gp.sjoin(g,z[['uid','geometry']],how='left',predicate='within')
    assert len(y)==len(g) and not y.uid.isna().any() and y.grid_id.is_unique
    assert abs(y.adj.sum()-ref[city,'all']) < 1e-9
    for L, suffix in enumerate(('0','1','2')):
        q = y.loc[y.L==L].groupby('uid').adj.agg(['size','sum'])
        v = q['sum']
        assert v.ne(0).all()
        mean_pp = ref[city,suffix]
        assert abs(v.sum()-mean_pp) < 1e-9
        z['n'+suffix] = z.uid.map(q['size']).fillna(0).astype('int32')
        z['ap'+suffix] = z.uid.map(v).fillna(0.)
        rows.append([k, L, v[v<0].sum(), v[v>0].sum(),v.sum(),int(q['size'].sum()),
                     len(q),int((v<0).sum()),int((v>0).sum()),mean_pp])
    z['grade'] = np.where(z.n2>0, np.searchsorted([-.005,-.001,0,.001,.005],z.ap2,side='right')+1,0).astype('int32')
    z['uid'] = z.uid.astype('int32')
    shp = out / (k + '_zones.shp')
    z.to_file(shp,driver='ESRI Shapefile',index=False,encoding='utf-8',engine='pyogrio')
    test = gp.read_file(shp)
    assert (test.grade==z.grade).all() and test.crs.to_epsg()==crs
    for suffix in ('0','1','2'):
        assert abs(test['ap'+suffix].sum() - ref[city,suffix]) < 1e-9
    print(city, 'classes',z.grade.value_counts().sort_index().to_dict())
    if k=='bj':
        print(z.loc[z.uid==175].drop(columns='geometry').to_string(index=False))
    print('zones',z.level.value_counts())
stats = pd.DataFrame(rows,columns='city group negative positive net n zones neg_zones pos_zones table_pp'.split())
stats.to_csv(out/'bars.tsv',sep='\t',float_format='%.16g',index=False)
print(stats.to_string(index=False))
