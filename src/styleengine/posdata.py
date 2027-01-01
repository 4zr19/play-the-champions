"""Every offline position as compact arrays, and batches built from them on the GPU.

boards.npy  (N, 96) uint8   12 piece planes seen by the side to move
legal.npy   (M,) uint16     legal move indices, back to back; legal_end.npy gives the ends
pos.npz                     move, game number, ply and game start per position
games.parquet               one row per game, in the same order
"""
from __future__ import annotations

from multiprocessing import Pool

import chess
import numpy as np
import pandas as pd
import torch

from .extract import cfg
from .moves import HISTORY, N_MOVES, encode_move, planes
from .names import ROOT

DIR = ROOT / "data/processed/positions"
SPLITS = {"train": 0, "val": 1, "test": 2}


def _game(moves: str):
    b, B, L, n, Y = chess.Board(), [], [], [], []
    for u in moves.split():
        m = chess.Move.from_uci(u)
        B.append(np.packbits(planes(b).T, axis=1, bitorder="little").reshape(96))
        l = [encode_move(x, b.turn) for x in b.legal_moves]
        L += l
        n.append(len(l))
        Y.append(encode_move(m, b.turn))
        b.push(m)
    return np.array(B), np.array(L, np.uint16), np.array(n, np.uint8), np.array(Y, np.uint16)


def weight(g: pd.DataFrame, w: dict) -> np.ndarray:
    return (g.time_class.map(w["time_class"]).fillna(.9) * g.event_kind.map(w["event_kind"]).fillna(1)
            * np.where(g.versus_computer, w["versus_computer"], 1)).to_numpy(np.float32)


def build(workers=8):
    DIR.mkdir(parents=True, exist_ok=True)
    g = pd.read_parquet(ROOT / "data/processed/games.parquet")
    g = g[~g.online & ~g.parse_error].sort_values("game_id").reset_index(drop=True)
    # Who made each move: a target player, a named control master, or anyone else. Unsure target names are kept apart.
    for s in "wb":
        g[f"{s}_who"] = g[f"{s}_target"].fillna(g[f"{s}_control"]).fillna("").where(g[f"{s}_unconfirmed"].isna() & ~g[f"{s}_out_of_career"], "?")
    g["weight"] = weight(g, cfg()["weights"])
    with Pool(workers) as p:
        R = p.map(_game, g.moves, chunksize=100)
    n = np.array([len(r[3]) for r in R])
    start = np.concatenate([[0], np.cumsum(n)[:-1]])
    np.save(DIR / "boards.npy", np.concatenate([r[0] for r in R]))
    np.save(DIR / "legal.npy", np.concatenate([r[1] for r in R]))
    np.save(DIR / "legal_end.npy", np.cumsum(np.concatenate([r[2] for r in R]).astype(np.int64)))
    game = np.repeat(np.arange(len(g)), n).astype(np.int32)
    np.savez(DIR / "pos.npz", move=np.concatenate([r[3] for r in R]), game=game, start=start[game].astype(np.int32),
             ply=(np.arange(n.sum()) - start[game]).astype(np.int16))
    g["first"], g["n"] = start, n
    g.drop(columns=["sources", "moves"]).to_parquet(DIR / "games.parquet")
    print(f"{len(g):,} games, {n.sum():,} positions")


class Positions:
    """All positions on one device. `take` turns position numbers into network inputs."""

    def __init__(self, device="cuda"):
        z = np.load(DIR / "pos.npz")
        self.move, self.game, self.start, self.ply = (z[k] for k in ("move", "game", "start", "ply"))
        self.games = pd.read_parquet(DIR / "games.parquet")
        self.device = device
        t = lambda a: torch.from_numpy(a).to(device)
        self.B, self.L = t(np.load(DIR / "boards.npy")), t(np.load(DIR / "legal.npy").astype(np.int16))
        end = np.load(DIR / "legal_end.npy")
        self.n_legal = np.diff(end, prepend=0)
        self.E, self.N = t(end), t(self.n_legal)
        self.S, self.Y = t(self.start), t(self.move.astype(np.int64))
        self.bits = torch.arange(8, device=device, dtype=torch.uint8)
        who = self.games[["w_who", "b_who"]].to_numpy()
        self.white = self.ply % 2 == 0
        self.who = who[self.game, (~self.white).astype(int)]
        self.split = self.games.split.map(SPLITS).to_numpy(np.int8)[self.game]

    def unpack(self, b):
        """(..., 96) bytes to (..., 12, 64) floats."""
        return ((b.unsqueeze(-1) >> self.bits) & 1).view(*b.shape[:-1], 12, 64).float()

    def planes(self, i):
        k = torch.arange(HISTORY - 1, -1, -1, device=self.device)
        h = torch.maximum(i.unsqueeze(1) - k, self.S[i].unsqueeze(1).long())
        return self.unpack(self.B[h]).flatten(1, 2).transpose(1, 2)

    def mask(self, i):
        """True where a move is illegal."""
        n, e = self.N[i], self.E[i]
        row = torch.repeat_interleave(torch.arange(len(i), device=self.device), n)
        first = torch.repeat_interleave(torch.cumsum(n, 0) - n, n)
        col = self.L[torch.repeat_interleave(e - n, n) + torch.arange(len(row), device=self.device) - first].long()
        m = torch.ones(len(i), N_MOVES, dtype=torch.bool, device=self.device)
        m[row, col] = False
        return m

    def take(self, i):
        i = torch.as_tensor(i, device=self.device)
        return self.planes(i), self.mask(i), self.Y[i]


if __name__ == "__main__":
    build()
