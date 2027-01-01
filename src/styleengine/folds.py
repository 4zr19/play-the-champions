"""A player with few games is judged by rotation, so that every game outside the test set is used and none is judged by a model that saw it.

  "nezhmetdinov@2"    him without the games of fold 2, which are his validation games
  "nezhmetdinov@all"  trained on every game outside the test set; no validation games
  "nezhmetdinov@cv"   every game outside the test set as validation: the five folds put together
  "nezhmetdinov"      the ordinary split
Test games are test games under every name.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np

from .names import ROOT

FOLDS = 5


def base(player: str) -> str:
    return player.split("@")[0]


@lru_cache
def _table(player: str) -> pd.DataFrame:
    import pandas as pd                                 # not needed to play
    pg = pd.read_parquet(ROOT / "data/processed/player_games.parquet", columns=["player", "game_id", "split"])
    d = pg[pg.player == player].drop_duplicates("game_id").sort_values("game_id").set_index("game_id")
    free = np.flatnonzero(d.split != "test")
    fold = np.full(len(d), -1)
    fold[np.random.default_rng(5).permutation(free)] = np.arange(len(free)) % FOLDS
    return d.assign(fold=fold)


def roles(player: str) -> pd.Series:
    """game_id -> train, val or test."""
    import pandas as pd
    d = _table(base(player))
    if "@" not in player:
        return d.split
    k = player.split("@")[1]
    if k in ("all", "cv"):
        r = np.full(len(d), "train" if k == "all" else "val", object)
    else:
        assert 0 <= int(k) < FOLDS
        r = np.where(d.fold == int(k), "val", "train").astype(object)
    r[(d.split == "test").to_numpy()] = "test"
    return pd.Series(r, index=d.index)


def fold_of(player: str) -> pd.Series:
    """game_id -> fold; -1 for test games."""
    return _table(base(player)).fold
