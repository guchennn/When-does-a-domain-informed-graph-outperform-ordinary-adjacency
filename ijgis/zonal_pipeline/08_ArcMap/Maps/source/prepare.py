"""Build local ArcMap tables from the frozen two-city study. Never writes to the study."""
from pathlib import Path
import argparse
import hashlib
import json
import tempfile
from itertools import product
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parents[3] / 'data'
CITIES = {'beijing': (32650, 61443, 296), 'zhengzhou': (32649, 25155, 791)}
PAIRS = {'D8 - adjacency': 'adj', 'D8 - own': 'own', 'adjacency - own': 'other'}


def get_grid(root, city, structure, cells):
    epsg, total, count = CITIES[city]
    folder = root / 'data/interim' / city
    raw = pq.ParquetFile(folder / 'final_scorable_grid.parquet')
    crs = json.loads(raw.schema_arrow.metadata[b'geo'])['columns']['geometry']['crs']['id']
    assert crs['authority'] == 'EPSG' and crs['code'] == epsg
    grid = raw.read(columns=['grid_id', 'center_x', 'center_y']).to_pandas()
    grid = grid.rename(columns={'center_x': 'x', 'center_y': 'y'}).set_index('grid_id')
    groups = structure.loc[structure.city == city].set_index('grid_id')
    grid = grid.join(groups[['outer_fold', 'L']], validate='1:1').rename(columns={'outer_fold': 'fold'})
    assert len(grid) == total and not grid.isna().any().any() and not grid.duplicated(['x', 'y']).any()
    folds = pd.read_parquet(folder / 'evaluation_design/outer_partitions.parquet',
                            columns=['grid_id', 'partition', 'outer_fold'])
    fold = folds.loc[folds.partition == 'test'].set_index('grid_id').outer_fold
    assert fold.index.is_unique and len(fold) == total
    np.testing.assert_array_equal(grid.fold, fold.loc[grid.index].astype(int))
    labels = pd.read_parquet(folder / 'final_label_ledger.parquet', columns=['grid_id', 'label_layer'])
    ids = labels.loc[labels.label_layer == 'STRICT-LOC', 'grid_id']
    grid['positive'] = grid.index.isin(ids).astype(int)
    pos = grid.loc[grid.positive == 1]
    rec = cells.loc[cells.city == city].set_index('grid_id')
    assert ids.nunique() == len(pos) == len(rec) == count and rec.index.is_unique
    rec = rec.loc[pos.index].copy()
    for col in ['x', 'y', 'fold', 'L']:
        np.testing.assert_array_equal(rec[col], pos[col])
    size = rec.groupby('fold').fold.transform('size')
    assert set(rec.fold) == set(range(5)) and set(rec.L) == {'0', '1', '2'}
    for key in ['own', 'adj']:
        rec[key] = 100 * rec['contribution_' + key] / 5
        np.testing.assert_allclose(rec[key], rec['precision_' + key + '_pp'] / (5 * size), atol=1e-13)
        rec[key + '_rank'] = rec['rank_' + key + '_pp'] / 100
    rec['other'] = rec.own - rec.adj
    rec['other_rank'] = rec.own_rank - rec.adj_rank
    return grid.join(rec[['adj', 'own']], validate='1:1'), rec


def audit(data, reports):
    positive = []
    for (city, fold), g in data.groupby(['city', 'fold']):
        for pair, col in PAIRS.items():
            for group in ['0', '1', '2', 'all']:
                v = g if group == 'all' else g[g.L == group]
                for key, val in [('ap_contribution', v[col].sum() / 20),
                                 ('mean_precision_change', v[col].mean() * len(g) / 20),
                                 ('background_mean_gain', v[col + '_rank'].mean())]:
                    positive.append([city, fold, pair, group, key, len(v), val])
    keys = ['city', 'contrast', 'group', 'metric']
    got = pd.DataFrame(positive, columns=['city', 'outer_fold', 'contrast', 'group', 'metric',
                                           'positive_cells', 'value'])
    for filename, vals, ks, measure in [
            ('local', got, keys + ['outer_fold'], 'value'),
            ('summary', got.groupby(keys, as_index=False).value.mean(), keys, 'mean')]:
        src = pd.read_csv(AUDIT / (filename + '.csv'))
        assert src.condition.eq('full_domain').all()
        joined = src.merge(vals, on=ks, validate='1:1', suffixes=('_ref', ''))
        assert len(src) == len(joined) == len(vals)
        if filename == 'local':
            assert joined.positive_cells.eq(joined.positive_cells_ref).all()
        error = (joined.value - joined[measure + ('_ref' if filename == 'local' else '')]).abs().max()
        assert error < 1e-12
        reports[filename] = {'rows': len(src), 'max_abs_error': float(error)}
    for filename in ['sites', 'reference_direction_agreement']:
        src = pd.read_csv(AUDIT / (filename + '.csv'))
        for row in src.itertuples():
            v = data[data.city == row.city]
            if row.group != 'all':
                v = v[v.L == row.group]
            assert len(v) == row.positive_cells
            suffix = '_rank' if row.metric == 'rank' else ''
            if filename == 'sites':
                x = v[PAIRS[row.contrast] + suffix]
                assert ((x > 0).sum(), (x < 0).sum(), (x == 0).sum()) == (
                    row.improved, row.worsened, row.unchanged)
            else:
                x, y = v['own' + suffix], v['adj' + suffix]
                assert (((x > 0) & (y > 0)).sum(), ((x < 0) & (y < 0)).sum(),
                        ((x > 0) & (y < 0)).sum(), ((x < 0) & (y > 0)).sum(),
                        ((x == 0) | (y == 0)).sum()) == (
                    row.both_positive, row.both_negative, row.own_positive_adj_negative,
                    row.own_negative_adj_positive, row.any_zero)
        reports[filename] = {'rows': len(src), 'mismatches': 0}


def verify_oof(root, grids, data, manifest):
    """Compare each archived record with its 15 paired test-fold fits, without retraining."""
    run = root/'artifacts/remote_runs/reviewer-revision-v1-0d119f16fcb9'
    hashes = json.loads(manifest.read_text('utf8')) if manifest else {}
    nfiles = 0
    max_pp = max_rank = 0.
    for (city, fold), pos in data.groupby(['city', 'fold']):
        grid = grids[city].query('fold == @fold').sort_index()
        mask = grid.positive.to_numpy() == 1
        pos = pos.loc[grid.index[mask]]
        paired = {'own': [], 'adj': []}
        for draw, seed in product(range(1, 6), range(1, 4)):
            meta = run/'selections'/f'{city}-f{fold}-b100-t{draw}.json'
            chosen = json.loads(meta.read_text('utf8'))['variants']
            vals = {}
            for g, name in enumerate(('own', 'adj', 'D8')):
                variant = f'FF-G{g}-1'
                task = dict(protocol_id='FloodGNN-CEUS-ZZ-BJ-v1.0', experiment_id='reviewer-revision-v1',
                            city=city, label_layer='STRICT-LOC', reveal_mechanism='uniform',
                            outer_fold=str(fold), budget='100', trajectory=str(draw), feature_set='FULL-COMMON',
                            model='Fixed-filter', graph_id=f'G{g}', realization_id=variant,
                            config=chosen[variant]['config'], seed=f'NEURAL-{seed}')
                encoded = json.dumps(task, separators=(',', ':')).encode('ascii')
                key = hashlib.sha256(encoded).hexdigest()[:24]
                src = run/f'outer/tasks/experiment=reviewer-revision-v1/city={city}/task={key}/oof.parquet'
                if hashes:
                    assert hashlib.sha256(src.read_bytes()).hexdigest() == hashes[src.relative_to(root).as_posix()]
                out = pq.ParquetFile(src).read(columns=['score', 'grid_id', 'bank_id', 'seed', 'status']).to_pandas()
                assert out.seed.eq(task['seed']).all() and out.status.eq('success').all()
                held = out.loc[out.bank_id == 'NA'].set_index('grid_id').sort_index()
                assert held.index.equals(grid.index)
                s = held.score.to_numpy()
                assert np.isfinite(s).all()
                fore, back = s[mask], np.sort(s[~mask])
                below = np.searchsorted(back, fore, 'left')
                precision = (len(fore) - np.searchsorted(np.sort(fore), fore, 'left')) / (
                    len(s) - np.searchsorted(np.sort(s), fore, 'left'))
                midrank = (below + np.searchsorted(back, fore, 'right')) / (2 * len(back))
                vals[name] = np.column_stack((precision, midrank))
                nfiles += 1
            for name in paired:
                paired[name].append(vals['D8'] - vals[name])
        for name, delta in paired.items():
            assert len(delta) == 15
            p, rank = np.mean(delta, axis=0).T
            max_pp = max(max_pp, float(abs(p * 100 / (5 * len(pos)) - pos[name]).max()))
            max_rank = max(max_rank, float(abs(rank - pos[name + '_rank']).max()))
        print(city, 'fold', fold, 'verified', nfiles, 'fits', flush=True)
    assert nfiles == 450 and max_pp < 1e-12 and max_rank < 1e-12
    return dict(paired_units=150, fits=nfiles, manifest_matches=nfiles if hashes else None,
                max_per_record_error_pp=max_pp, max_per_record_error_rank=max_rank)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=Path('.'))
    parser.add_argument('--output', type=Path, default=Path(tempfile.gettempdir())/'ijgis_arcmap/input')
    parser.add_argument('--verify-only', action='store_true', help='Recompute the 450 fits without rewriting the local CSVs')
    parser.add_argument('--manifest', type=Path, help='Optional published local_references_inputs.json')
    args = parser.parse_args()
    assert not args.output.resolve().is_relative_to(args.root.resolve())
    args.output.mkdir(parents=True, exist_ok=True)
    structure = pd.read_parquet(args.root/'artifacts/runtime/supp-mechanism-ab-20261007-r4/test_node_structure.parquet')
    cells = pd.read_parquet(args.root/'tmp/revision_20261112/map_cells.parquet')
    tables, records, reports = {}, [], {}
    for city, (epsg, length, n) in CITIES.items():
        grid, rec = get_grid(args.root, city, structure, cells)
        tables[city] = grid
        records.append(rec)
        reports[city] = {'EPSG': epsg, 'valid_cells': length, 'positive_cells': n,
                         'L_2_means': 'two or more edges',
                         'per_group_pp': rec.groupby('L')[['adj', 'own']].sum().to_dict(),
                         'city_pp': rec[['adj', 'own']].sum().to_dict()}
    data = pd.concat(records)
    audit(data, reports)
    if args.verify_only:
        reports['independent_oof'] = verify_oof(args.root, tables, data, args.manifest)
    for city, grid in tables.items():
        target = args.output/(city + '.csv')
        if not args.verify_only:
            grid.to_csv(target, index_label='grid_id', encoding='ascii', float_format='%.16g')
        restored = pd.read_csv(target, index_col='grid_id', dtype={'L': str}, float_precision='round_trip')
        pd.testing.assert_frame_equal(restored, grid, check_dtype=False, atol=1e-14, rtol=1e-14)
    (HERE/'checks.json').write_text(json.dumps(reports, indent=2), encoding='utf8')
    print(json.dumps(reports, indent=2))


if __name__ == '__main__':
    main()
