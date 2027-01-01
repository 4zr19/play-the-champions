"""Rotation of a small player's games: nothing is judged by a model that saw it, and the test games stay out."""
import numpy as np
import pytest

from styleengine.folds import FOLDS, _table, roles
from styleengine.names import ROOT

pytestmark = pytest.mark.skipif(not (ROOT / "data/processed/player_games.parquet").exists(), reason="no data")
P = "nezhmetdinov"


def test_every_free_game_is_judged_exactly_once():
    plain, R = roles(P), [roles(f"{P}@{k}") for k in range(FOLDS)]
    test = plain == "test"
    assert sum((r == "val").astype(int) for r in R)[~test].eq(1).all()
    for r in R + [roles(P + "@all"), roles(P + "@cv")]:
        assert (r[test] == "test").all() and (r[~test] != "test").all()
    sizes = [int((r == "val").sum()) for r in R]
    assert max(sizes) - min(sizes) <= 1


def test_other_names():
    assert set(roles(P + "@all")) == {"train", "test"} and set(roles(P + "@cv")) == {"val", "test"}
    assert (_table(P).fold == _table(P).fold).all() and np.array_equal(roles("tal"), _table("tal").split)
