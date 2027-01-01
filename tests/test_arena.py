"""The referee must catch every kind of failure, or a clean 200-game result means nothing."""
import sys

import pytest

from styleengine.arena import Fault, Player, play, schedule

FAKE = """
import sys, time, chess
kind, n, b = sys.argv[1], 0, None
for line in sys.stdin:
    w = line.split()
    if w[0] == "uci": print("uciok", flush=True)
    elif w[0] == "isready": print("readyok", flush=True)
    elif w[0] == "position":
        i = w.index("moves") if "moves" in w else len(w)
        b = chess.Board() if w[1] == "startpos" else chess.Board(" ".join(w[2:i]))
        [b.push_uci(u) for u in w[i + 1:]]
    elif w[0] == "go":
        n += 1
        if n == 3:
            if kind == "illegal": print("bestmove a1h8", flush=True); continue
            if kind == "garbage": print("bestmove", flush=True); continue
            if kind == "crash": sys.exit(3)
            if kind == "slow": time.sleep(0.6)
        print("bestmove", next(iter(b.legal_moves)).uci(), flush=True)
    elif w[0] == "quit": break
"""


def fake(kind):
    return Player([sys.executable, "-c", FAKE, kind], {}, kind)


@pytest.mark.parametrize("kind,fault", [("illegal", "illegal move"), ("garbage", "unreadable"), ("crash", "crash"), ("slow", "time loss")])
def test_faults_are_caught(kind, fault):
    good, bad = fake("good"), fake(kind)
    g = play(good, bad, [], 0.5, 0.05)
    assert g["fault"].startswith(fault) and g["faulty"] == kind and g["result"] == "1-0" and g["plies"] == 5
    good.close()
    bad.close()


def test_clean_game_has_no_fault():
    a, b = fake("good"), fake("good")
    g = play(a, b, "k7/8/1K6/8/8/8/8/7R w - - 0 1", 5, 0.1, max_plies=30)
    assert g["fault"] is None and g["plies"] > 0
    a.close()
    b.close()


def test_schedule_is_balanced():
    s = schedule(200, 1)
    assert len(s) == 200 and sum(j["engine_white"] for j in s) == 100 and sum(j["foe"] == "self" for j in s) == 100
    assert all(a["opening"] == b["opening"] and a["foe"] == b["foe"] for a, b in zip(s[::2], s[1::2]))      # each start played with both colours
    assert len({j["base"] for j in s if j["foe"] != "self"}) >= 2 and sum(isinstance(j["opening"], str) for j in s) >= 40
