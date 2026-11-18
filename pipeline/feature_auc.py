#!/usr/bin/env python3
"""How much each single pair feature says about the documented influences, with no training.

Two measures per feature: AUC per later band (rank the earlier bands for one target) and AUC per earlier band (rank
the later bands for one source; a property of the source alone, such as its fame or the size of its catalogue,
cannot help there).

Usage: feature_auc.py [labels csv]        (reads dataset/pairs.parquet under the project root)
"""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

ROOT = Path(os.environ.get("LINEAGE_ROOT", str(Path.home() / "metal-lineage")))
lab_p = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "labels/influence_edges.csv"

p = pd.read_parquet(ROOT / "dataset/pairs.parquet")
print("pairs", len(p), "columns", len(p.columns))
print("id columns:", [c for c in p.columns if p[c].dtype == object][:6])
e = pd.read_csv(lab_p)
e = e[e["strong"].astype(str).isin(["True", "true", "1"])]
a_col, b_col = "a", "b"                      # row numbers of the two bands in dataset/bands.parquet
bands = pd.read_parquet(ROOT / "dataset/bands.parquet")
bidx = pd.Series(range(len(bands)), index=bands["band_id"])
e = e[e["source_id"].isin(bidx.index) & e["target_id"].isin(bidx.index)]
keys_pos = bidx[e["source_id"]].to_numpy(np.int64) * 100000 + bidx[e["target_id"]].to_numpy(np.int64)
p["y"] = np.isin(p["a"].to_numpy(np.int64) * 100000 + p["b"].to_numpy(np.int64), keys_pos)
targets = set(p.loc[p["y"], b_col])
q = p[p[b_col].isin(targets)]
print("positives", int(q["y"].sum()), "targets", len(targets), "rows", len(q))
src_n = q[q["y"]].groupby(a_col).size().sort_values(ascending=False)
top_src = list(src_n.index[:100])
feats = [c for c in p.columns if c not in (a_col, b_col, "y") and p[c].dtype != object]


def auc_by(df, key, col, keys=None):
    out = []
    for k, g in df.groupby(key):
        if keys is not None and k not in keys:
            continue
        v = g[col].to_numpy(float)
        y = g["y"].to_numpy()
        m = np.isfinite(v)
        if y[m].sum() == 0 or (~y[m]).sum() == 0:
            continue
        out.append(roc_auc_score(y[m], v[m]))
    return float(np.mean(out)) if out else float("nan")


rows = []
for c in feats:
    rows.append((c, auc_by(q, b_col, c), auc_by(q, a_col, c, set(top_src)), float(np.isfinite(q[c].to_numpy(float)).mean())))
r = pd.DataFrame(rows, columns=["feature", "auc_per_target", "auc_per_source", "coverage"]).sort_values("auc_per_source", ascending=False)
pd.set_option("display.width", 200)
pd.set_option("display.max_rows", 200)
print(r.round(3).to_string(index=False))
