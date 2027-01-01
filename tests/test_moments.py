"""The moves shown after the quiz: only what was measured may be said."""
import chess

from styleengine.moments import LOOK, found, moments

QUIET = "e2e4 e7e5 g1f3 b8c6 f1b5 a7a6 b5a4 g8f6 e1g1 f8e7 f1e1 b7b5 a4b3 d7d6 c2c3 e8g8 h2h3 c6a5 b3c2 c7c5 d2d4 d8c7"


def level(moves, **at):
    """Every position level and every move the best one, except where told otherwise."""
    ev = [dict(ply=i, e1=.5, m1=m, e2=.48) for i, m in enumerate(moves + [None])]
    for k, v in at.items():
        ev[int(k[1:])] |= v
    return ev


def test_a_quiet_game_is_called_untypical():
    m = QUIET.split()
    for p in LOOK:
        r = moments(p, dict(moves=QUIET, white=True, score=.5), level(m))
        assert not r["typical"] and not r["moves"] and r["why"].startswith("Not typical of him.")


def test_the_only_good_move():
    m = QUIET.split()
    r = moments("carlsen", dict(moves=QUIET, white=True, score=.5), level(m, p18=dict(e2=.1)))
    assert [x["move"] for x in r["moves"]] == ["10. Bc2"] and "only good move" in r["moves"][0]["text"] and r["why"] is None
    assert not found(m, False, .5, level(m, p18=dict(e2=.1)))["precise"]                # it was not his move


def test_given_up_material_is_sound_risky_or_left_out():
    # White plays Bxh7+ at move 9 and never gets the piece back.
    m = "d2d4 d7d5 e2e3 e7e6 f1d3 g8f6 g1f3 f8e7 e1g1 e8g8 b1d2 b8d7 a2a3 a7a6 b2b3 b7b6 d3h7 f6h7 c2c3 c7c5 c1b2 c8b7 f1e1 f8e8 h2h3 d8c7 a3a4 a6a5".split()
    b = chess.Board()
    for u in m:
        b.push_uci(u)
    g = dict(moves=" ".join(m), white=True, score=1.)
    cost = lambda after: level(m, p16=dict(m1="h2h3"), p17=dict(e1=after))              # after: his opponent's chances
    assert "it is sound" in moments("tal", g, cost(.52))["moves"][0]["text"]
    assert "risky" in moments("tal", g, cost(.62))["moves"][0]["text"]
    assert not moments("tal", g, cost(.9))["typical"]                                   # a plain mistake is not shown as his style
