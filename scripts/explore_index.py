"""Look at the index: value distributions and every name that resembles a target."""
import collections
import pyarrow.compute as pc, pyarrow.dataset as ds, pandas as pd
from styleengine.names import match, norm
d = ds.dataset("data/interim/gigabase_index")
print("games", d.count_rows())
for c in ("TimeControl", "EventType", "Source", "SourceQuality", "IdentityEvidenceWhite", "FEN"):
    vc = collections.Counter()
    for b in d.to_batches(columns=[c]):
        for x in b.column(0).value_counts(): vc[x["values"].as_py()] += x["counts"].as_py()
    print("\n", c, len(vc), vc.most_common(14))
names = collections.Counter()
for col in ("White", "Black"):
    for b in d.to_batches(columns=[col]):
        for x in b.column(0).value_counts(): names[x["values"].as_py()] += x["counts"].as_py()
print("\nunique names", len(names))
import re
res = collections.defaultdict(list)
for n, c in names.items():
    m = match(n or "")
    if m: res[m].append((c, n))
    elif re.search(r"n[iey][zsj].{0,3}met|nejmet|n[ie]zmet|weinstein, g|vai?nshtein, g|kasparow|^fischer, ?r|bobby f", norm(n)): res["near-miss"].append((c, n))
for k, v in res.items(): print("\n", k, sum(c for c, _ in v), sorted(v, reverse=True)[:40])
