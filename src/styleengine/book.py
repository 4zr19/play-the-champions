"""A player's real opening repertoire: every position met, with how often each move was chosen.

The engine mixes these counts with its policy: with n (weighted) games in a position,
p(move) = (count + k * policy) / (n + k). So familiar positions follow his real
frequencies and rare ones fade into the policy. Nothing else is added: no modern theory.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict

import chess
from chess.polyglot import zobrist_hash

from .folds import base, roles
from .names import ROOT, players

MAX_PLY = 40


def games(player: str, splits=("train",)) -> pd.DataFrame:
    import pandas as pd                                 # only to make a book, not to play from one
    pg = pd.read_parquet(ROOT / "data/processed/player_games.parquet").drop(columns="moves")
    g = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["game_id", "moves", "year", "online", "event_kind"])
    d = pg[pg.player == base(player)].merge(g, on="game_id")
    d["split"] = d.game_id.map(roles(player))
    return d[~d.online & (d.event_kind == "normal") & d.split.isin(splits) & (d.weight > 0)]


def walk(moves: str, white: bool, n=MAX_PLY):
    """(ply, position key, move) for one side's opening moves."""
    b = chess.Board()
    for t, u in enumerate(moves.split()[:n]):
        if b.turn == white:
            yield t, zobrist_hash(b), u
        b.push_uci(u)


def count(d: pd.DataFrame, era: str, player: str) -> dict:
    """era 'Prime' favours the chosen years as in training; 'Career' counts every game the same."""
    lo, hi = players()[base(player)]["era"]
    B = defaultdict(Counter)
    for r in d.itertuples():
        w = 1. if era == "Career" else 1. if lo <= r.year <= hi else .35
        for _, k, u in walk(r.moves, r.colour == "white"):
            B[k][u] += w
    return B


def save(player: str, splits, path):
    out = {}
    for era in ("Prime", "Career"):
        # Positions seen in a single game carry no frequencies, so they are left to the policy.
        out[era] = {f"{k:016x}": {u: round(v, 2) for u, v in c.items()} for k, c in count(games(player, splits), era, player).items()
                    if sum(c.values()) > 1.01}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(player=player, splits=list(splits), books=out)), "utf-8")
    return {e: len(b) for e, b in out.items()}


class Book:
    def __init__(self, path, era="Prime"):
        self.b = {int(k, 16): c for k, c in json.loads(path.read_text("utf-8"))["books"][era].items()}

    def get(self, board: chess.Board) -> dict:
        return self.b.get(zobrist_hash(board), {}) if board.ply() < MAX_PLY else {}
