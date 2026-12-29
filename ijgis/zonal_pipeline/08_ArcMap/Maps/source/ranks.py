"""Compute full-domain held-out midranks for all scorable cells against their fold background."""
from pathlib import Path
from itertools import product
from concurrent.futures import ThreadPoolExecutor
import argparse
import hashlib
import json
import tempfile

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from prepare import HERE, CITIES, get_grid, audit

TEMP = Path(tempfile.gettempdir())
QUANTILES = [.01, .025, .05, .10, .25, .50, .75, .90, .95, .975, .99]
FIELDS = ['rank_own', 'rank_adj', 'rank_d8', 'delta_own', 'delta_adj']


def fit(root, run, hashes, grid, city, fold, draw, seed, graph, config):
    task = dict(protocol_id='FloodGNN-CEUS-ZZ-BJ-v1.0', experiment_id='reviewer-revision-v1',
                city=city, label_layer='STRICT-LOC', reveal_mechanism='uniform', outer_fold=str(fold),
                budget='100', trajectory=str(draw), feature_set='FULL-COMMON', model='Fixed-filter',
                graph_id=graph, realization_id=f'FF-{graph}-1', config=config, seed=f'NEURAL-{seed}')
    key = hashlib.sha256(json.dumps(task, separators=(',', ':')).encode('ascii')).hexdigest()[:24]
    path = run/f'outer/tasks/experiment=reviewer-revision-v1/city={city}/task={key}/oof.parquet'
    if hashes:
        assert hashlib.sha256(path.read_bytes()).hexdigest() == hashes[path.relative_to(root).as_posix()]
    out = pq.ParquetFile(path).read(columns=['score', 'grid_id', 'bank_id', 'seed', 'status'],
                                    use_threads=False).to_pandas()
    assert out.seed.eq(task['seed']).all() and out.status.eq('success').all()
    held = out.loc[out.bank_id == 'NA'].set_index('grid_id')
    assert held.index.is_unique and len(held) == len(grid)
    score = held.score.reindex(grid.index).to_numpy()
    assert np.isfinite(score).all()
    # One common background for every location, including a background cell itself.
    bg = grid.positive.to_numpy() == 0
    ordered = np.sort(score[bg])
    low = np.searchsorted(ordered, score, side='left')
    high = np.searchsorted(ordered, score, side='right')
    rank = 100 * (low + high) / (2 * len(ordered))
    assert rank.min() >= 0 and rank.max() <= 100
    assert abs(rank[bg].mean() - 50) < 1e-11
    return rank


def fold_ranks(root, run, hashes, grid, city, fold, pool):
    loops = []
    for draw, seed in product(range(1, 6), range(1, 4)):
        info = run/'selections'/f'{city}-f{fold}-b100-t{draw}.json'
        chosen = json.loads(info.read_text('utf8'))['variants']
        loops.append([pool.submit(fit, root, run, hashes, grid, city, fold, draw, seed, graph,
                                  chosen[f'FF-{graph}-1']['config']) for graph in ('G0', 'G1', 'G2')])
    rank = np.stack([[f.result() for f in unit] for unit in loops])
    assert rank.shape == (15, 3, len(grid))
    means = rank.mean(axis=0)
    delta = (rank[:, 2:3, :] - rank[:, :2, :]).mean(axis=0)
    np.testing.assert_allclose(delta, means[2] - means[:2], atol=1e-12, rtol=0)
    result = grid[['x', 'y', 'fold', 'L', 'positive']].copy()
    result[FIELDS] = np.vstack((means, delta)).T
    return result


def stats(df):
    return {col: {'percentiles': {str(round(q*100, 1)): float(v) for q, v in df[col].quantile(QUANTILES).items()},
                  'absolute_percentiles': {str(round(q*100, 1)): float(v) for q, v in df[col].abs().quantile(QUANTILES).items()},
                  'min': float(df[col].min()), 'max': float(df[col].max())}
            for col in FIELDS[-2:]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=Path('.'))
    parser.add_argument('--output', type=Path, default=TEMP/'ijgis_arcmap/input')
    parser.add_argument('--manifest', type=Path,
                        default=HERE.parents[4]/'reproduction/final_audit/provenance/local_references_inputs.json')
    args = parser.parse_args()
    assert not args.output.resolve().is_relative_to(args.root.resolve())
    args.output.mkdir(parents=True, exist_ok=True)
    run = args.root/'artifacts/remote_runs/reviewer-revision-v1-0d119f16fcb9'
    hashes = json.loads(args.manifest.read_text('utf8'))
    structure = pd.read_parquet(args.root/'artifacts/runtime/supp-mechanism-ab-20261007-r4/test_node_structure.parquet')
    archive = pd.read_parquet(args.root/'tmp/revision_20261112/map_cells.parquet')
    combined, records, checks = {}, [], {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for city, (epsg, count, n) in CITIES.items():
            grid, rec = get_grid(args.root, city, structure, archive)
            folds = []
            for fold, frame in grid.groupby('fold'):
                folds.append(fold_ranks(args.root, run, hashes, frame.sort_index(), city, fold, pool))
                print(city, fold, 'complete', flush=True)
            result = pd.concat(folds).loc[grid.index]
            assert len(result) == count and result.index.is_unique and result.positive.sum() == n
            assert not result.isna().any().any()
            err = {}
            for contrast in ['own', 'adj']:
                delta = result.loc[rec.index, 'delta_' + contrast]
                err[contrast] = float((delta - rec['rank_' + contrast + '_pp']).abs().max())
                assert err[contrast] < 1e-11
                rec[contrast + '_rank'] = delta / 100
            rec['other_rank'] = rec.own_rank - rec.adj_rank
            records.append(rec)
            combined[city] = result
            checks[city] = {'EPSG': epsg, 'cells': count, 'positives': n, 'max_archive_error_pp': err,
                            'delta_pp_all_cells': stats(result)}
    audit(pd.concat(records), checks)
    checks['pooled_all_cells'] = stats(pd.concat(combined.values()))
    checks['method'] = {'background': 'all unlabelled cells within test fold including self for background cells',
                        'tie_weight': 0.5, 'units': 'rank percent, delta percentage points',
                        'repeats_per_cell': 15, 'paired_units': 150, 'verified_fit_hashes': 450}
    for city, result in combined.items():
        dest = args.output/f'{city}_rank.csv'
        result.to_csv(dest, index_label='grid_id', encoding='ascii', float_format='%.16g')
        reread = pd.read_csv(dest, index_col='grid_id', dtype={'L': str}, float_precision='round_trip')
        pd.testing.assert_frame_equal(reread, result, check_dtype=False, atol=1e-12, rtol=0)
    (HERE/'rank_checks.json').write_text(json.dumps(checks, indent=2), encoding='utf8')
    for key in CITIES:
        print(key, checks[key]['max_archive_error_pp'], checks[key]['delta_pp_all_cells'])
    print('pooled', checks['pooled_all_cells'])


if __name__ == '__main__':
    main()
