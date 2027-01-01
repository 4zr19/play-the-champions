"""The page to play on: rules, results and who may talk to it."""
import http.client
import json
import threading

import chess
import pytest

from styleengine import web
from styleengine.names import ROOT


class Puppet:
    """Stands in for the engine and plays the moves it is given."""

    def __init__(self, *replies):
        self.replies, self.options, self.seen, self.games = list(replies), {}, [], 0
        self.lock, self.game = threading.RLock(), None

    def move(self, moves, clock=""):
        self.seen.append(moves)
        self.clock = clock
        r = self.replies.pop(0)
        r = dict(move=r) if isinstance(r, str) else r
        return dict(thoughts=[(r["move"], 90., "book")], score=.5, resigns=False, draw=False) | r

    def new_game(self):
        self.games += 1


def play(game, *mine):
    for u in mine:
        game.move(dict(move=u))
        game.reply({})


def test_moves_and_mate():
    g = web.Game(Puppet("e7e5", "b8c6", "g8f6"), "Tal")
    play(g, "e2e4", "d1h5", "f1c4", "h5f7")
    s = g.state()
    assert s["result"] == ("1-0", "Checkmate. You win.") and s["sans"][-1] == "Qxf7#" and s["checks"][-1] == "e8" and not s["legal"]
    assert g.player.seen[-1] == ["e2e4", "e7e5", "d1h5", "b8c6", "f1c4"]
    assert "Qxf7# 1-0" in g.pgn() and 'Black "Mikhail Tal (engine)"' in g.pgn() and g.player.games == 1


@pytest.mark.parametrize("bad", ["e2e5", "zz", "", None, "e7e5"])
def test_bad_moves_change_nothing(bad):
    g = web.Game(Puppet(), "Tal")
    with pytest.raises(ValueError):
        g.move(dict(move=bad))
    assert g.board == chess.Board()


def test_takeback_as_white_and_black():
    g = web.Game(Puppet("e7e5", "b8c6"), "Tal")
    with pytest.raises(ValueError):
        g.takeback({})
    play(g, "e2e4", "g1f3")
    g.takeback({})
    assert g.state()["sans"] == ["e4", "e5"]
    g = web.Game(Puppet("e2e4", "g1f3"), "Tal")
    g.new(dict(color="black"))
    g.reply({})
    with pytest.raises(ValueError):                     # only he has moved
        g.takeback({})
    play(g, "e7e5")
    g.takeback({})
    assert g.state()["sans"] == ["e4"] and g.state()["you"] == "b"


def test_clocks(monkeypatch):
    now = [100.]
    monkeypatch.setattr(web.time, "monotonic", lambda: now[0])

    class Slow(Puppet):
        def move(self, *a):
            now[0] += 4
            return super().move(*a)
    g = web.Game(Slow("e7e5", "b8c6", "g8f6"), "Tal")
    assert g.state()["clock"] is None
    g.new(dict(who="Tal", clock="5+3"))
    now[0] += 50                                        # the first move of each side is free
    play(g, "e2e4")
    assert g.state()["clock"] == dict(you=300., he=300., running=True)
    now[0] += 10
    play(g, "g1f3")
    assert g.state()["clock"] == dict(you=293., he=299., running=True) and g.player.clock == " wtime 293000 btime 300000 winc 3000 binc 3000"
    now[0] += 3
    g.takeback({})                                      # the time used is gone
    assert g.state()["clock"]["you"] == 290. and g.state()["sans"] == ["e4", "e5"]
    g.flag({})
    assert g.result is None                             # the page cannot end the game early
    now[0] += 291
    g.flag({})
    assert g.result == ("0-1", "Your time ran out. Tal wins.") and not g.state()["clock"]["running"]
    with pytest.raises(ValueError):
        g.takeback({})


def test_moving_after_the_time_is_up_loses_and_he_can_lose_on_time_too():
    g = web.Game(Puppet("e7e5"), "Tal")
    g.new(dict(who="Tal", clock="5+3"))
    play(g, "e2e4")
    g.since -= 301
    g.move(dict(move="g1f3"))
    assert g.result[0] == "0-1" and g.state()["sans"] == ["e4", "e5"]
    g = web.Game(Puppet("e7e5"), "Tal")
    g.new(dict(who="Tal", clock="5+3"))
    assert g.spend(False, 301, False) and g.result == ("1-0", "Tal ran out of time. You win.")
    g.board = chess.Board("4k3/8/8/8/8/8/8/K6Q b - - 0 1")
    g.left[True], g.result = 1., None                   # you have a queen, he has a bare king: your time runs out
    assert g.spend(True, 2, False) and g.result[0] == "1/2-1/2"


def test_start_screen_choices_reach_the_engine():
    g = web.Game(Puppet(), "Tal")
    assert not g.state()["begun"] and g.state()["theme"] == "tal"
    g.new(dict(who="Fischer", thinking="384", variety="0.5", book=False, guard=True))
    assert g.options == dict(Personality="Fischer", Era="Prime", SearchNodes="384", Temperature="0.5", OwnBook="false", BlunderGuard="true") and g.state()["changed"]
    g.new(dict(who="Base"))
    assert g.state()["theme"] == "neutral" and not g.state()["changed"] and g.options["SearchNodes"] == "own"
    for bad in (dict(clock="1+0"), dict(thinking="99999"), dict(variety="9")):
        with pytest.raises(ValueError):
            g.new(dict(who="Tal") | bad)


def test_two_games_share_one_engine():
    """The hidden opponent and the open board: each game keeps its own settings, and the engine is told when it changes games."""
    p = Puppet("e7e5", "d7d5", "b8c6", "a7a6")
    a, b = web.Game(p, "Tal"), web.Game(p, "Fischer")
    play(a, "e2e4")
    assert p.options["Personality"] == "Tal" and p.games == 1
    play(b, "d2d4")
    assert p.options["Personality"] == "Fischer" and p.games == 2
    play(a, "g1f3")
    assert p.options["Personality"] == "Tal" and p.games == 3 and p.seen[-1] == ["e2e4", "e7e5", "g1f3"]
    play(a, "a2a3")
    assert p.games == 3


def test_his_view_is_shown_only_when_he_thought():
    g = web.Game(Puppet("e7e5", dict(move="b8c6", thoughts=[("b8c6", 80., "policy")], score=.4)), "Tal")
    play(g, "e2e4")
    assert g.state()["chance"] is None                  # an opening move from his book
    play(g, "g1f3")
    assert g.state()["chance"] == .4
    g.takeback({})
    assert g.state()["chance"] is None


def test_he_resigns_and_it_can_be_taken_back():
    g = web.Game(Puppet(dict(move="e7e5", resigns=True)), "Tal")
    play(g, "e2e4")
    assert g.result == ("1-0", "Tal resigns. You win.") and len(g.board.move_stack) == 1
    g.takeback({})
    assert g.result is None and g.board == chess.Board()


def test_draws_and_resigning():
    g = web.Game(Puppet(dict(move="e7e5", draw=True)), "Tal")
    play(g, "e2e4")
    assert g.state()["offer"]
    g.draw({})
    assert g.result == ("1/2-1/2", "Draw agreed.")
    g = web.Game(Puppet(dict(move="e7e5", draw=True), "b8c6"), "Tal")
    play(g, "e2e4", "g1f3")                             # playing on declines his offer
    assert not g.offer
    g.draw({})
    assert g.said == "Tal declines the draw." and g.result is None
    g.draw({})
    assert "just declined" in g.said
    g.resign({})
    assert g.result == ("0-1", "You resigned. Tal wins.")


def test_threefold():
    g = web.Game(Puppet("g8f6", "f6g8", "g8f6", "f6g8"), "Tal")
    play(g, "g1f3", "f3g1", "g1f3", "f3g1")
    assert g.result == ("1/2-1/2", "Draw: the position came up three times.")


def ask(s, method, path, body=None, **head):
    c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=100)
    c.request(method, path, None if body is None else json.dumps(body), {"Content-Type": "application/json"} | {k.replace("_", "-"): v for k, v in head.items()})
    r = c.getresponse()
    return r.status, r.read().decode()


@pytest.fixture
def server(tmp_path):
    s, g = web.serve(0, "cpu", "Tal", tmp_path)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()
    s.server_close()
    g.player.close()


def test_page_and_who_may_use_it(server):
    port = server.server_address[1]
    for p in ("/", "/board.js", "/board.css", "/pieces/wK.svg", "/pieces/bP.svg", "/game.pgn", "/state", "/quiz", "/hidden", "/hidden/state", "/hidden/game.pgn", "/test", "/blind.js", "/blind.css"):
        assert ask(server, "GET", p)[0] == 200
    assert ask(server, "GET", "/../uci.py")[0] == 404 and ask(server, "GET", "/pieces/xx.svg")[0] == 404
    assert ask(server, "GET", "/nowhere/state")[0] == 404 and ask(server, "POST", "/nowhere/new", {})[0] == 404 and ask(server, "POST", "/guess", {})[0] == 404
    assert ask(server, "GET", "/state", Host="evil.example")[0] == 403
    assert ask(server, "POST", "/move", dict(move="e2e4"), Origin="http://evil.example")[0] == 403
    assert ask(server, "POST", "/move", dict(move="e2e4"), Content_Type="text/plain")[0] == 403
    assert ask(server, "POST", "/move", dict(move="e2e5"))[0] == 400 and ask(server, "POST", "/move", [1])[0] == 400
    code, out = ask(server, "POST", "/move", dict(move="e2e4"), Origin=f"http://127.0.0.1:{port}")
    assert code == 200 and json.loads(out)["sans"] == ["e4"]


@pytest.mark.skipif(not (ROOT / "models/tal/tal.pt").exists(), reason="Tal not built")
def test_real_tal_answers_and_survives_a_crash(server):
    ask(server, "POST", "/move", dict(move="e2e4"))
    s = json.loads(ask(server, "POST", "/reply", {})[1])
    assert len(s["sans"]) == 2 and s["thoughts"] and s["name"] == "Mikhail Tal"
    server.game.player.p.kill()                         # the engine dies: he is started again and the game goes on
    server.game.player.p.wait()
    ask(server, "POST", "/move", dict(move=s["legal"][0]))
    code, out = ask(server, "POST", "/reply", {})
    assert code == 200 and len(json.loads(out)["sans"]) == 4
