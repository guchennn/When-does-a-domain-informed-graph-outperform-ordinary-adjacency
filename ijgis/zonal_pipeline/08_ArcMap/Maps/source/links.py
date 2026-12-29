"""Verify and export the directed edges actually used in each outer test fold."""
from pathlib import Path
import json
import os
import tempfile

import numpy as np
import pandas as pd

ROOT = Path(os.environ.get("CEUS_ROOT", ".")) / "data/interim"
DEST = Path(tempfile.gettempdir()) / "ijgis_arcmap/input"
GRAPHS = {"G1": "Adj", "G2": "D8"}
KEYS = {"source_grid_id": "source", "target_grid_id": "target", "outer_fold": "fold"}
OFFSETS = np.array([(1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1), (0, 1), (1, 1)]) * 200


def pairs(frame, grid):
    src = grid.index.get_indexer(frame.source)
    dst = grid.index.get_indexer(frame.target)
    assert min(src.min(), dst.min()) >= 0
    return src, dst


def run(city):
    folder = ROOT / city
    grid = pd.read_csv(DEST / (city + "_rank.csv"), index_col="grid_id")
    assert grid.index.is_unique and not grid.duplicated(["x", "y"]).any()
    test = pd.read_parquet(folder / "evaluation_design/outer_partitions.parquet",
                           filters=[("partition", "=", "test")]).set_index("grid_id")
    assert len(test) == len(grid) and test.index.is_unique
    folds = grid.fold.to_numpy()
    assert np.array_equal(test.outer_fold.reindex(grid.index), folds)
    assert set(folds) == set(range(5))
    xy = grid[["x", "y"]].to_numpy()
    e = pd.read_parquet(folder / "graphs/outer_edges.parquet",
                        filters=[("partition", "=", "test"), ("graph_id", "in", list(GRAPHS))])
    e = e.rename(columns=KEYS)
    assert e.partition.eq("test").all() and e.realization_id.eq("NA").all()
    e["graph"] = e.graph_id.map(GRAPHS)
    assert e.graph.notna().all()
    u, v = pairs(e, grid)
    assert np.array_equal(folds[u], e.fold) and np.array_equal(folds[v], e.fold)
    delta = xy[v] - xy[u]
    assert np.all(np.max(abs(delta), axis=1) == 200)
    diag = np.min(abs(delta), axis=1)
    assert np.isin(diag, [0, 200]).all()
    assert np.array_equal(np.where(diag == 0, "rook", "diagonal"), e.distance_class)
    n = len(grid)
    idx = u * n + v
    is_adj = e.graph.eq("Adj").to_numpy()
    adj, flow = np.sort(idx[is_adj]), np.sort(idx[~is_adj])
    assert np.all(np.diff(adj) > 0) and np.all(np.diff(flow) > 0)
    assert np.array_equal(adj, np.sort((adj % n) * n + adj // n))
    assert np.isin(flow, adj).all()
    assert len(np.unique(flow // n)) == len(flow)

    # Independently generate every directed, same-fold queen neighbour pair.
    pos = pd.MultiIndex.from_arrays(xy.T)
    queen = []
    for offset in OFFSETS:
        neighbour = pos.get_indexer(pd.MultiIndex.from_arrays((xy + offset).T))
        keep = (neighbour >= 0) & (folds == folds[neighbour])
        queen.append(np.flatnonzero(keep) * n + neighbour[keep])
    assert np.array_equal(np.sort(np.concatenate(queen)), adj)

    # D8 must be the original oriented terrain edge with both ends in one test fold.
    raw = pd.read_parquet(folder / "d8_edges.parquet").rename(columns=KEYS)
    a, b = pairs(raw, grid)
    assert np.array_equal(xy[b] - xy[a], OFFSETS[raw.direction_code.to_numpy()])
    assert np.array_equal(np.sort((a * n + b)[folds[a] == folds[b]]), flow)
    # Recompute the two truncated path-length thresholds without changing any edges.
    has_parent = np.bincount(flow % n, minlength=n) > 0
    has_grandparent = np.bincount((flow % n)[has_parent[flow // n]], minlength=n) > 0
    assert np.array_equal(has_parent.astype(int) + has_grandparent, grid.L)

    export = e[["source", "target", "fold", "graph"]]
    file = DEST / (city + "_links.csv")
    export.to_csv(file, index=False, encoding="ascii")
    pd.testing.assert_frame_equal(export.reset_index(drop=True), pd.read_csv(file), check_dtype=False)
    result = {"cells": n, "directed_edges": len(export), "self_loops": 0,
              "duplicates_within_graph": 0, "cross_fold_edges": 0, "D8_not_in_Adj": 0,
              "direction": "source to target (upstream to downstream for D8)",
              "checks": ["test fold membership", "all directed queen pairs", "D8 direction and endpoints",
                         "200 m rook or 200*sqrt(2) m diagonal", "path classes", "CSV round trip"]}
    for graph in GRAPHS.values():
        t = e[e.graph == graph]
        result[graph] = {"total": len(t), "by_fold": t.groupby("fold").size().tolist(),
                         "distance_counts": t.distance_class.value_counts().to_dict()}
    print(city, result, flush=True)
    return result


if __name__ == "__main__":
    checks = {city: run(city) for city in ("beijing", "zhengzhou")}
    Path(__file__).with_name("links_check.json").write_text(json.dumps(checks, indent=2), encoding="utf8")
