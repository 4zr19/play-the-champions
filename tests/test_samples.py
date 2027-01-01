"""The sample games: legal, marked as engine games, and no help for Guess the Player."""
import chess.pgn
import pytest

from styleengine.blind import NAMES, pack
from styleengine.names import ROOT


@pytest.mark.parametrize("player", list(NAMES))
def test_samples(player):
    name = NAMES[player].split()[-1]
    with open(ROOT / f"samples/{name}.pgn", encoding="utf-8") as f:
        games = list(iter(lambda: chess.pgn.read_game(f), None))
    quiz = {g["moves"] for g in pack()[player]["engine"]}
    assert len(games) == 3
    for g in games:
        h, end = g.headers, g.end().board()
        assert not g.errors and "not a real game" in h["Event"]
        assert all(h[c].endswith("(engine)") for c in ("White", "Black")) and [name in h[c] for c in ("White", "Black")].count(True) == 1
        assert " ".join(m.uci() for m in g.mainline_moves()) not in quiz
        assert not end.is_checkmate() or h["Result"] == ("0-1" if end.turn else "1-0")
    won = [(name in g.headers["White"], g.headers["Result"]) for g in games]
    assert won[0] == (True, "1-0") and won[1] == (False, "0-1") and won[2] not in ((True, "1-0"), (False, "0-1"))
