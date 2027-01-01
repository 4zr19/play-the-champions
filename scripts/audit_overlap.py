"""Pairs of a player's games in different splits that share many late positions: hidden duplicates?"""
import collections
import pandas as pd
from styleengine.leakage import _keys
pg = pd.read_parquet("data/processed/player_games.parquet"); g = pd.read_parquet("data/processed/games.parquet").set_index("game_id")
for p in ("tal", "kasparov", "fischer", "nezhmetdinov"):
    d = pg[(pg.player == p) & ~g.loc[pg.game_id].online.values]
    K = {r.game_id: _keys((g.moves[r.game_id], r.colour == "white")) for r in d.itertuples() if r.split != "train" or True}
    inv = collections.defaultdict(list)
    for i, ks in K.items():
        for k in set(ks): inv[k].append(i)
    pair = collections.Counter()
    for v in inv.values():
        if 1 < len(v) < 30:
            for a in range(len(v)):
                for b in range(a): pair[tuple(sorted((v[a], v[b])))] += 1
    big = [(n, a, b) for (a, b), n in pair.most_common() if n >= 8 or n >= .5 * min(len(K[a]), len(K[b])) and n >= 5]
    print(f"\n{p}: pairs sharing >=8 late positions: {len(big)}; across splits: {sum(g.split[a] != g.split[b] for _, a, b in big)}")
    for n, a, b in big[:14]:
        x, y = g.loc[a], g.loc[b]
        print(f"  {n:3d} of {len(K[a])},{len(K[b])} | {x.white} - {x.black} {x.date} {x.event} | {y.white} - {y.black} {y.date} {y.event}")
