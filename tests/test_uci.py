"""The engine as a chess program sees it: a separate process, talking UCI."""
import re
import subprocess
import sys

import chess
import pytest

from styleengine.names import ROOT

pytestmark = pytest.mark.skipif(not (ROOT / "models/maia3-23m/maia3-23m.pt").exists(), reason="weights not downloaded")


def run(*lines, end="quit", who="Base"):
    text = "\n".join(["uci", "setoption name Device value cpu", f"setoption name Personality value {who}", *lines, end]) + "\n"
    p = subprocess.run([sys.executable, "-m", "styleengine.uci"], input=text, capture_output=True, text=True, timeout=400)          # only to catch a hang: a laptop on battery needs over 100 s for the longest
    assert p.returncode == 0, p.stderr
    return p.stdout.splitlines()


def best(out):
    return [l.split()[1] for l in out if l.startswith("bestmove")]


@pytest.fixture(scope="module")
def session():
    promo = "n1n5/PPPk4/8/8/8/8/4Kppp/5N1N b - - 0 1"
    return run("isready", "ucinewgame",
               "position startpos moves e2e4 c7c5", "go wtime 1000 btime 1000 winc 10 binc 10",
               f"position fen {promo}", "go movetime 5",
               "position fen r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 3 9", "go searchmoves e8g8",
               "position fen rnbqkbnr/ppp1p1pp/8/3pPp2/8/8/PPPP1PPP/RNBQKBNR w KQkq f6 0 3", "go depth 20 searchmoves e5f6",
               "position fen 7k/5Q2/6K1/8/8/8/8/8 b - - 0 1", "go nodes 1",              # stalemate
               "position startpos moves e2e5", "go movetime 5",                          # illegal move in the list
               "position fen 8/8/8/8/8/8/8/8 w - - 0 1", "go movetime 5",                # no kings
               "position fen nonsense", "go movetime 5",
               "go", "bogus command", "", "position",
               "setoption name Temperature value nan", "setoption name Nothing value 1", "setoption name Personality value Nobody",
               "position startpos", "go")


def test_handshake(session):
    assert session.index("uciok") < session.index("readyok")
    assert any(l.startswith("option name Personality type combo default Base") for l in session)


def test_moves(session):
    b = best(session)
    assert len(b) == 10                     # exactly one answer for each go
    assert chess.Move.from_uci(b[0]) in chess.Board("rnbqkbnr/pp1ppppp/8/2p5/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2").legal_moves
    assert chess.Move.from_uci(b[1]) in chess.Board("n1n5/PPPk4/8/8/8/8/4Kppp/5N1N b - - 0 1").legal_moves
    assert b[2:4] == ["e8g8", "e5f6"]       # castling and en passant in standard notation
    assert b[4:9] == ["0000"] * 5           # no legal move, or no usable position
    assert chess.Move.from_uci(b[9]) in chess.Board().legal_moves


def test_bad_options_are_reported(session):
    assert sum("not changed" in l for l in session) == 3


def test_scores_are_sane(session):
    for l in session:
        if m := re.search(r"score cp (-?\d+) ", l):
            assert abs(int(m[1])) <= 1200


def test_infinite_waits_for_stop():
    out = run("isready", "position startpos", "go infinite", "isready", "stop", "go ponder", "isready", "ponderhit", "stop")
    ready = [i for i, l in enumerate(out) if l == "readyok"]
    moves = [i for i, l in enumerate(out) if l.startswith("bestmove")]
    assert len(moves) == 2 and ready[1] < moves[0] < ready[2] < moves[1]


def test_seed_repeats_and_temperature_zero_is_top_move():
    go = ["position startpos", "go"] * 12
    a, b, c = (run("setoption name Temperature value 1.5", f"setoption name Seed value {s}", *go) for s in (7, 7, 8))
    assert best(a) == best(b) != best(c) and len(set(best(a))) > 1
    z = run("setoption name Temperature value 0", *go)
    top = next(l.split()[-1] for l in z if "multipv 1 " in l)
    assert set(best(z)) == {top}


def test_input_ending_without_quit():
    assert len(best(run("position startpos", "go", end=""))) == 1


def test_short_of_time_he_drops_depth_then_moves_then_looks():
    from styleengine.uci import share
    inf = float("inf")
    assert share(2112, inf, 12, 64, (3, 512)) == (12, 64, (3, 512))             # everything, as in the tests of his style
    assert share(2112, 200, 12, 64, (3, 512)) == (12, 64, (3, 200))             # graphics card, short clock
    assert share(900, inf, 12, 64, (3, 512)) == (12, 64, (3, 108))
    assert share(384, inf, 12, 64, (3, 512)) == (6, 64, None)
    assert share(60, inf, 12, 64, (3, 512)) == (6, 10, None)
    assert share(0, inf, 12, 64, (3, 512))[1:] == (0, None) == share(2112, 0, 12, 64, (3, 512))[1:]
    assert share(384, inf, 6, 64, None) == (6, 64, None) and share(768, inf, 6, 64, None) == (6, 128, None)        # asked to think longer than his own setting
    assert share(4224, inf, 12, 64, (3, 512)) == (12, 128, (3, 1024))
    for w in range(0, 4000, 37):
        n, a, f = share(w, inf, 12, 64, (3, 512))
        assert n * a + (f[0] * (f[1] - a) if f else 0) <= w
