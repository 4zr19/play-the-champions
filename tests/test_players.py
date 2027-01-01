"""Fischer, Kasparov, Carlsen and Nezhmetdinov as a chess program sees them."""
import re

import pandas as pd
import pytest

from styleengine.names import ROOT
from test_uci import best, run

NAMES = ("Fischer", "Kasparov", "Carlsen", "Nezhmetdinov")
file = lambda n: ROOT / f"models/{n.lower()}/{n.lower()}.pt"
each = pytest.mark.parametrize("name", [pytest.param(n, marks=pytest.mark.skipif(not file(n).exists(), reason=f"{n} not built")) for n in NAMES])


@each
def test_opens_like_himself_and_sees_mate(name):
    out = run("setoption name MultiPV value 6", "position startpos", "go",
              "setoption name OwnBook value false", "setoption name SearchNodes value 384", "setoption name Temperature value 0",
              "position fen 6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1", "go",
              "position startpos moves e2e4 e7e5 g1f3 d8h4", "go", who=name)       # with less calculation, or without the moves before, Fischer misses it: see reports/phase4.md
    assert best(out)[1:] == ["a1a8", "f3h4"]                    # mate in one; a free queen
    g = pd.read_parquet(ROOT / "data/processed/player_games.parquet")
    ids = g[(g.player == name.lower()) & g.in_era & (g.colour == "white") & (g.split == "train")].game_id
    g = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["game_id", "moves"]).set_index("game_id").moves[ids].str.slice(0, 4)
    for move in ("e2e4", "d2d4"):
        real = 100 * (g == move).mean()
        line = next((l for l in out if l.startswith(f"info string {move} chance")), "0%")
        assert abs(float(re.search(r"([\d.]+)%", line)[1]) - real) < 15, (move, real)


@each
def test_default_settings_come_from_his_own_file(name):
    """The personality is chosen, then every shown default is sent back, as Cute Chess does."""
    import torch
    z = torch.load(file(name), map_location="cpu", weights_only=True)
    assert z["looks"] == 64 and z["focus"][1] > 64 and 0 < z["temperature"] < 1 and z["guard"] and z["behaviour"]
    out = run("setoption name SearchNodes value own", "setoption name Temperature value own", "position startpos moves e2e4 c7c5 g1f3 d7d6", "go movetime 3000", who=name)
    assert len(best(out)) == 1 and not any("not changed" in l for l in out)


@each
def test_eras_exist(name):
    out = run("setoption name SearchNodes value 0", "setoption name Era value Career", "position startpos moves d2d4", "go", who=name)
    assert len(best(out)) == 1 and not any("not changed" in l for l in out)
