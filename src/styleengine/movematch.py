"""How well a policy predicts the moves the players really made.

Skips the first 10 moves and forced moves. Uses the validation split unless
told otherwise; the test split is for final results only.
"""
from __future__ import annotations

import argparse
import json
from multiprocessing import Pool

import chess
import numpy as np
import pandas as pd
import torch

from .model import load
from .moves import N_MOVES, encode_move, planes, stack_planes
from .names import ROOT

SKIP = 20
WEIGHTS = ROOT / "models/maia3-23m/maia3-23m.pt"


def encode_game(a, view="mover") -> dict:
    """Inputs for one side's moves. view: 'mover' (each past board from its own mover), 'fixed' or 'none'."""
    moves, white = a
    b, hist, X, L, Y, ply = chess.Board(), [], [], [], [], []
    for t, u in enumerate(moves.split()):
        m = chess.Move.from_uci(u)
        hist.append(planes(b) if view != "fixed" else planes(b, white))
        if b.turn == white and t >= SKIP:
            legal = [encode_move(x, white) for x in b.legal_moves]
            if len(legal) > 1:
                X.append(np.packbits(stack_planes(hist if view != "none" else hist[-1:])))
                L.append(legal)
                Y.append(encode_move(m, white))
                ply.append(t)
        b.push(m)
    return dict(X=X, L=L, Y=Y, ply=ply)


def _enc(a):
    return encode_game(*a)


def dataset(games: list[tuple[str, bool]], view="mover", workers=6) -> dict:
    with Pool(workers) as p:
        R = p.map(_enc, [(g, view) for g in games], chunksize=8)
    n = [len(r["Y"]) for r in R]
    return dict(X=np.stack([x for r in R for x in r["X"]]), L=[x for r in R for x in r["L"]], Y=np.array([y for r in R for y in r["Y"]]),
                game=np.repeat(np.arange(len(R)), n), ply=np.array([p for r in R for p in r["ply"]]))


@torch.inference_mode()
def scores(net, d: dict, own, opp, temps=(1.0,), batch=1024, device="cuda") -> dict:
    """Rank of the played move and its log-probability at each temperature."""
    n = len(d["Y"])
    own, opp = np.broadcast_to(own, n), np.broadcast_to(opp, n)
    rank, lp = np.zeros(n, int), np.zeros((n, len(temps)))
    for i in range(0, n, batch):
        s = slice(i, min(n, i + batch))
        x = torch.from_numpy(np.unpackbits(d["X"][s], axis=1).reshape(-1, 64, 96)).to(device).float()
        with torch.autocast(device, enabled=False):      # full precision: rounded scores tie, and ties would count as hits
            p, _ = net(x, torch.tensor(own[s].copy(), device=device), torch.tensor(opp[s].copy(), device=device))
        mask = torch.zeros(len(x), N_MOVES, dtype=torch.bool)
        rows = np.repeat(np.arange(len(x)), [len(l) for l in d["L"][s]])
        mask[rows, np.concatenate(d["L"][s])] = True
        p = p.float().masked_fill(~mask.to(device), -torch.inf)
        y = torch.from_numpy(d["Y"][s]).to(device).unsqueeze(1)
        rank[s] = (p > p.gather(1, y)).sum(1).cpu().numpy()
        for k, t in enumerate(temps):
            lp[s, k] = torch.log_softmax(p / t, 1).gather(1, y).squeeze(1).cpu().numpy()
    return dict(rank=rank, lp=lp)


def ci(x: np.ndarray, game: np.ndarray, seed=0, n=1000):
    """Mean with a 95% interval from resampling whole games."""
    s, c = np.bincount(game, x), np.bincount(game)
    s, c = s[c > 0], c[c > 0]
    w = np.random.default_rng(seed).multinomial(len(s), np.full(len(s), 1 / len(s)), size=n)
    return x.mean(), *np.percentile(w @ s / (w @ c), [2.5, 97.5])


def player_games(split="val", era_only=False, max_games=None) -> pd.DataFrame:
    g = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["game_id", "moves", "online", "event_kind"])
    p = pd.read_parquet(ROOT / "data/processed/player_games.parquet").drop(columns="moves").merge(g, on="game_id")
    p = p[(p.split == split) & ~p.online & (p.event_kind == "normal") & (~pd.Series(era_only, p.index) | p.in_era)]
    return p.groupby("player").head(max_games).reset_index(drop=True) if max_games else p.reset_index(drop=True)
