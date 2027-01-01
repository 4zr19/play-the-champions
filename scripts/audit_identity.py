"""Clusters where sources disagree about who the target player's side was."""
import pandas as pd
from styleengine.names import match
raw = pd.read_parquet("data/interim/record_clusters.parquet"); raw = raw[~raw.drop_orientation]
def tgt(n, db):
    m = match(n or "", "pgnmentor" if db == "pgnmentor" else "gigabase"); return m[0] if m else None
n = 0
for side in ("White", "Black"):
    raw[side + "T"] = [tgt(a, d) for a, d in zip(raw[side], raw.db)]
multi = raw[raw.groupby("cluster").cluster.transform("size") > 1]
for k, d in multi.groupby("cluster"):
    for side in ("White", "Black"):
        s = d[side + "T"]
        if s.notna().any() and s.isna().any():
            n += 1; print(k, side); print(d[["White", "Black", "Date", "Event", "plies", "Source"]].to_string(header=False)); break
print("conflicts", n)
