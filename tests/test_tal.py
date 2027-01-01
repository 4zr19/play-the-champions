"""Tal as a chess program sees him."""
import re

import chess
import pytest

from styleengine.names import ROOT
from test_uci import best, run

pytestmark = pytest.mark.skipif(not (ROOT / "models/tal/tal.pt").exists(), reason="Tal not built")


def tal(*lines):
    return run(*lines, who="Tal")


def test_book_era_and_options():
    out = tal("setoption name Seed value 3", "setoption name MultiPV value 5", "position startpos", "go",
              "setoption name OwnBook value false", "go", "setoption name Era value Career", "go", "setoption name Era value Future")
    src = [l for l in out if l.startswith("info string e2e4 chance")]
    share = [float(re.search(r"([\d.]+)%", l)[1]) for l in src]
    assert "(book)" in src[0] and "(policy)" in src[1] and "(policy)" in src[2]
    assert 55 < share[0] < 85                                   # he opened 1.e4 in about 70% of his White games
    assert len(best(out)) == 3 and any("not changed" in l and "Prime or Career" in l for l in out)
    assert any(l.startswith("option name Era type combo default Prime") for l in out)


def test_finds_mate_and_takes_back_queen():
    out = tal("setoption name Temperature value 0", "position fen r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4", "go",
              "position fen rnbqkbnr/ppppp1pp/8/5p2/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2", "go", "position fen 6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1", "go")
    b = best(out)
    assert b[0] == "h5f7" and b[2] == "a1a8"


def test_whole_game_is_legal():
    b, moves = chess.Board(), []
    for _ in range(1):
        cmds = []
        r = chess.Board()
        for u in "e2e4 c7c5 g1f3 d7d6 d2d4 c5d4 f3d4 g8f6 b1c3 a7a6 c1g5 e7e6 f2f4 f8e7 d1f3 d8c7 e1c1 b8d7".split():
            r.push_uci(u)
            cmds += ["position startpos moves " + " ".join(m.uci() for m in r.move_stack), "go wtime 60000 btime 60000"]
            moves.append(r.copy())
        out = best(tal(*cmds))
        assert len(out) == 18
        for m, p in zip(out, moves[-18:]):
            assert chess.Move.from_uci(m) in p.legal_moves


def test_resigns_a_lost_ending_or_says_nothing_silly():
    out = tal("position startpos moves e2e4 e7e5", "go", "position fen 4k3/8/8/8/8/8/PPPPPPPP/RNBQKBNR w - - 0 40", "go")
    assert not any("would resign" in l for l in out)


def test_chess_program_sending_every_default_back_changes_nothing():
    """Cute Chess lists the options before Tal is chosen, then sends all the values it was shown, in alphabetical order."""
    shown = sorted(re.match(r"option name (\w+) type \w+ default (\S+)", l).groups() for l in run() if l.startswith("option name"))
    echo = [f"setoption name {k} value {v}" for k, v in shown if k not in ("Personality", "Device")]
    go = ["setoption name OwnBook value false", "setoption name SearchNodes value 0", "position startpos moves e2e4 c7c5", "go"]
    a, b = ([l for l in tal(*x, *go) if " chance " in l] for x in ([], echo))
    assert len(echo) >= 8 and a and a == b
