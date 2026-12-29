"""Build the two classification layers from the audited Table 3 zone sums."""
from pathlib import Path
import geopandas as gpd
import numpy as np
import pandas as pd
import json
folder = Path(__file__).resolve().parents[1]
source = folder.parent/'09_IJGIS_AP_map/data'
data = folder/'data'
data.mkdir(exist_ok=True)
table = pd.read_csv(source/'bars.tsv', sep='\t').set_index(['city','group'])
report = {}
for city in ('bj','zz'):
    frame = gpd.read_file(source/(city+'_zones.shp'))
    shown = (frame.uid!=175) if city=='bj' else frame.uid.notna()
    assert int(shown.sum()) == (186 if city=='bj' else 68)
    report[city] = {}
    for k in range(3):
        n = frame['n'+str(k)]
        delta = frame['ap'+str(k)]
        assert (delta[n==0]==0).all() and (delta[n>0]!=0).all()
        assert (n>=0).all()
        expected = table.loc[(city,k)]
        assert abs(delta.sum()-expected.table_pp)<1e-11 and n.sum()==expected.n
        code = np.where(n>0, np.searchsorted([-.005,-.001,0,.001,.005],delta,side='right')+1,0)
        if k==2: assert (code==frame.grade).all()
        frame['class'+str(k)] = code.astype('int32')
        stats = dict(displayed_coloured=int(((n>0)&shown).sum()),displayed_zones=int(shown.sum()),
                     total_active=int((n>0).sum()), negative_zones=int((delta<0).sum()),
                     positive_zones=int((delta>0).sum()), n=int(n.sum()), net_pp=float(delta.sum()),
                     table_pp=float(expected.table_pp))
        report[city][k]=stats
        print(city,k,stats['displayed_coloured'],stats['net_pp'],np.bincount(code))
    frame = frame.drop(columns='grade')
    frame.to_file(data/(city+'_zones.shp'),index=False,encoding='utf8')
    study = frame.geometry[shown].union_all()
    outer = gpd.GeoDataFrame({'outline':[1]},geometry=[study.boundary],crs=frame.crs)
    outer.to_file(data/(city+'_outline.shp'),index=False,encoding='utf8')
    print(city,study.bounds,study.geom_type)
    restored = gpd.read_file(data/(city+'_zones.shp'))
    assert restored.crs==frame.crs
    for k in range(3):
        assert (restored['class'+str(k)]==frame['class'+str(k)]).all()
        assert abs(restored['ap'+str(k)].sum()-table.loc[(city,k)].table_pp)<1e-11
(folder/'source/checks.json').write_text(json.dumps(report,indent=2),encoding='utf8')
