"""How many held-out positions were already seen in the player's training games?"""
from __future__ import annotations

import json
from collections import defaultdict
from multiprocessing import Pool

import chess
import pandas as pd

from .names import ROOT


def _keys(a, plies=False):
    moves, me = a
    b, out = chess.Board(), []
    for t, u in enumerate(moves.split()):
        if t >= 20 and b.turn == me:
            k = hash((b.pawns, b.knights, b.bishops, b.rooks, b.queens, b.kings, b.occupied_co[True], b.turn, b.castling_rights))
            out.append((t, k) if plies else k)
        b.push_uci(u)
    return out


def run(workers=4) -> dict:
    pg = pd.read_parquet(ROOT / "data/processed/player_games.parquet")
    g = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["game_id", "moves", "online"])
    m = pg.merge(g, on="game_id", suffixes=("_n", ""))
    m = m[~m.online]
    with Pool(workers) as p:
        keys = p.map(_keys, list(zip(m.moves, m.colour == "white")), chunksize=100)
    train, res = defaultdict(set), {}
    for pl, s, k in zip(m.player, m.split, keys):
        if s == "train":
            train[pl].update(k)
    for pl in sorted(m.player.unique()):
        t = [x for q, s, k in zip(m.player, m.split, keys) if q == pl and s == "test" for x in k]
        res[pl] = dict(test_positions=len(t), seen=sum(x in train[pl] for x in t))
        res[pl]["seen_pct"] = round(100 * res[pl]["seen"] / len(t), 2)
    (ROOT / "reports/leakage.json").write_text(json.dumps(res, indent=1), "utf-8")
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1))
