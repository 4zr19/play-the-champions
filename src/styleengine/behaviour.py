"""When games really ended by resignation or agreed draw, as two small fitted formulas.

resign: chance that the side to move gives up now. draw: chance that the players agree
a draw now. Both depend on the expected score from the network's value head and on how
far the game has gone. Fitted on real games, checked on held-out ones.
"""
from __future__ import annotations

import chess
import numpy as np

SHAPE = {"resign": 5, "draw": 8}


def logit(s):
    s = np.clip(s, .005, .995)
    return np.log(s / (1 - s))


def x_resign(s, prev, ply):
    """s: expected score of the side to move now; prev: at its previous move."""
    a, b, t = -logit(s), -logit(prev), np.minimum(np.asarray(ply, float), 160) / 40
    return np.stack([np.ones_like(a), a, np.minimum(a, b), t, a * a], -1)


def x_draw(s, prev, ply, pieces):
    """pieces: men on the board, kings and pawns included."""
    a, b, t = np.abs(logit(s)), np.abs(logit(prev)), np.minimum(np.asarray(ply, float), 160) / 40
    return np.stack([np.ones_like(a), a, np.maximum(a, b), t, t * t, np.asarray(pieces, float) / 16, (np.asarray(ply) < 20) * 1., (np.asarray(ply) < 50) * 1.], -1)


def chance(w, x):
    return 1 / (1 + np.exp(-(x[..., :len(w)] @ np.asarray(w))))          # rules fitted before the last feature was added lack its weight


class Behaviour:
    def __init__(self, resign, draw):
        self.w = dict(resign=resign, draw=draw)

    def resigns(self, s, prev, ply) -> float:
        return float(chance(self.w["resign"], x_resign(np.float64(s), np.float64(prev), ply))) if s < .35 else 0.

    def draws(self, s, prev, b: chess.Board) -> float:
        return float(chance(self.w["draw"], x_draw(np.float64(s), np.float64(prev), b.ply(), chess.popcount(b.occupied)))) if .2 < s < .8 else 0.
