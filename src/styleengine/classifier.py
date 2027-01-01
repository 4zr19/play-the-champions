"""Independent judge: trained only on real games, asked whether games look like the player's.

It sees measurements of a whole game (sacrifices, checks, king attack, pawn storms, trades,
errors...), never the network's own probabilities, openings or the game's result or length.
One game says little, so it is used on sets of games.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

RATES = [("captures", "late_moves"), ("checks", "late_moves"), ("storm", "late_moves"), ("pawn_moves", "late_moves"), ("attackers", "mid_moves"),
         ("activity", "mid_moves"), ("opp_activity", "mid_moves"), ("sac_n", "own_moves"), ("loss_mid", "n_mid"), ("loss_equal", "n_equal"), ("top1", "ev_moves"),
         ("only_move", "ev_moves"), ("tense", "ev_moves"), ("mistake", "ev_moves"), ("blunder", "ev_moves"), ("esac_sound", "own_moves"), ("esac_risky", "own_moves"),
         ("esac_piece_sound", "own_moves")]
FLAGS = ["opp_castling", "own_long", "queens_off_25", "iso20", "dbl20", "sac_exchange", "sac_piece"]


def table(d: pd.DataFrame) -> np.ndarray:
    X = [d[a] / d[b].clip(lower=1) for a, b in RATES] + [d[f] for f in FLAGS]
    return np.nan_to_num(np.stack([np.asarray(x, float) for x in X], 1))


def model():
    return make_pipeline(StandardScaler(), LogisticRegression(alpha=10, class_weight="balanced", max_iter=2000))


def honest_scores(X, y, groups, seed=0):
    """Log-odds for every real game from a model that never saw that game."""
    p = cross_val_predict(model(), X, y, groups=groups, cv=GroupKFold(10, shuffle=True, random_state=seed), method="decision_function")
    return p


def set_power(a, b, n=50, draws=4000, seed=0):
    """How often a set of n games by A scores above a set of n games by B."""
    r = np.random.default_rng(seed)
    return float((r.choice(a, (draws, n)).mean(1) > r.choice(b, (draws, n)).mean(1)).mean())
