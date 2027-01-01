"""Look for leftover duplicates, false merges and wrong tags."""
import collections, itertools, random
import pandas as pd
from styleengine.dedup import bag_sim, lcp, parse_day
g = pd.read_parquet("data/processed/games.parquet"); pg = pd.read_parquet("data/processed/player_games.parquet")
t = g[g.w_target.notna() | g.b_target.notna()].copy()
for p, w in (("kasparov", "simul"), ("fischer", "simul"), ("tal", "simul"), ("carlsen", "blindfold")):
    x = t[(t.w_target.eq(p) | t.b_target.eq(p)) & t.event_kind.eq(w)]
    print("\n", p, w, collections.Counter(x.event).most_common(22))
for p in ("carlsen", "kasparov", "tal", "fischer", "nezhmetdinov"):
    x = t[(t.w_target.eq(p) | t.b_target.eq(p)) & t.time_class.eq("unknown") & t.event_kind.eq("normal") & ~t.online]
    print("\n", p, "unknown tc", len(x), collections.Counter(x.event).most_common(45 if p == "carlsen" else 14))
from styleengine.names import opponent_key
def key(n, tg): return tg if isinstance(tg, str) else opponent_key(n)
t["pk"] = [(key(a, x), key(b, y)) for a, b, x, y in zip(t.white, t.black, t.w_target, t.b_target)]
print("\nLEFTOVER near-duplicates (same pair and colours, similarity >= .55, >= 30 plies)")
c = collections.Counter(); ex = collections.defaultdict(list)
for k, d in t.groupby("pk"):
    r = [(m.split(), i) for m, i in zip(d.moves, d.index)]
    for (a, i), (b, j) in itertools.combinations(r, 2):
        if min(len(a), len(b)) >= 30 and bag_sim(a, b) >= .55 and lcp(a, b) >= 10:
            q = g.loc[[i, j]]; pl = k[0] if isinstance(q.w_target.iloc[0], str) else k[1]
            c[pl] += 1; ex[pl].append((round(bag_sim(a, b), 2), lcp(a, b), len(a), len(b), *[(x.date, x.event, x.white, x.black, x.result) for x in q.itertuples()]))
print(c)
for p, v in ex.items():
    print(p); [print("  ", e) for e in sorted(v, key=lambda e: -e[0])[:7]]
print("\nFALSE-MERGE check: clusters whose records differ most")
rc = pd.read_parquet("data/interim/record_clusters.parquet"); raw = pd.read_parquet("data/interim/raw_games.parquet", columns=["moves", "db", "offset", "Source"]).drop_duplicates(["db", "offset", "Source"]).set_index(["db", "offset", "Source"]).moves
rc = rc[rc.cluster.isin(t.cluster)]
rc["moves"] = [raw[(a, b, s)] for a, b, s in zip(rc.db, rc.offset, rc.Source)]
low = []; yr = 0
for k, d in rc.groupby("cluster"):
    if len(d) > 1:
        ms = [m.split() for m in d.moves]; s = min(bag_sim(ms[0], m) for m in ms[1:]); low.append((s, k))
        ys = {x[:4] for x in d.Date if x and x[:4].isdigit()}; yr += len(ys) > 1
low.sort(); print("multi-record clusters", len(low), "min-sim<.5:", sum(s < .5 for s, _ in low), "<.8:", sum(s < .8 for s, _ in low), "year disagreement:", yr)
for s, k in low[:8]:
    print(round(s, 2)); print(rc[rc.cluster == k][["White", "Black", "Date", "Event", "plies", "Source"]].to_string(header=False))
