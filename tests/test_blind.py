"""Guess the Player: fair questions, and nothing that reaches the page gives an answer away."""
import http.client
import json
import threading
from collections import Counter

import pytest

from styleengine import blind, web
from styleengine.names import ROOT
from test_web import Puppet

GAME = "e2e4 e7e5 g1f3 b8c6 f1b5 a7a6 b5a4 g8f6 e1g1 f8e7 f1e1 b7b5 a4b3 d7d6 c2c3 e8g8 h2h3 c6a5 b3c2 c7c5 d2d4 d8c7"
WORDS = ["nezhmetdinov", "fischer", "kasparov", "carlsen", "tal", "real", "source", "master", "@"]


def trials():
    g = lambda real: dict(moves=GAME, white=True, score=1., source="tal@y 7", plies=22, real=real)
    return [dict(round=1, player="tal", games=[g(False), g(True)]), dict(round=1, player="carlsen", games=[g(True), g(False)]),
            dict(round=2, player="fischer", games=[g(True)]), dict(round=2, player="kasparov", games=[g(False)])]


@pytest.fixture
def small(tmp_path, monkeypatch):
    monkeypatch.setattr(blind, "make", lambda skip=(): dict(made="x", trials=trials()))
    monkeypatch.setattr(blind.Test, "explain", lambda self: None)
    monkeypatch.setattr(blind.Hidden, "WAIT", (0., 0.))
    return tmp_path


def test_answers_are_kept_secret_saved_and_counted(small):
    t = blind.Test(small)
    for n, x in enumerate([1, 1, "fischer", "tal"]):
        s = t.state()
        assert s["number"] == n and not s["done"] and "results" not in s
        assert all(set(g) == {"you", "positions", "sans", "moves", "checks", "score"} for g in s["games"])
        assert s["who"] == (None if n > 1 else ("Tal", "Carlsen")[n])
        if n == 2:
            t = blind.Test(small)                               # closed and opened again: goes on where it stopped
            assert t.state() == s
        t.answer(dict(number=n, answer=x, known=n == 3))
    r = t.state()["results"]
    assert (r["one"]["right"], r["one"]["of"], r["two"]["right"], r["two"]["of"], r["real"]["of"], r["engine"]["of"], r["known"]) == (1, 2, 1, 1, 1, 0, 1)
    assert [x["right"] for x in r["rows"]] == [True, False, True, False] and abs(r["one"]["luck"] - .75) < 1e-9


@pytest.mark.parametrize("bad", [dict(number=0, answer=2), dict(number=0, answer=True), dict(number=0, answer="tal"), dict(number=1, answer=0), dict(answer=0), dict(number=0)])
def test_bad_answers_change_nothing(small, bad):
    t = blind.Test(small)
    with pytest.raises(ValueError):
        t.answer(bad)
    assert not t.answers and not (small / "answers.jsonl").exists()


def test_hints_are_true_steady_and_noted(small):
    t = blind.Test(small)
    assert "check" in t.hint(dict(number=0))["hint"] and t.answers == []
    t.answer(dict(number=0, answer=0)), t.answer(dict(number=1, answer=0))
    h = t.hint(dict(number=2))
    assert len(set(h["out"])) == 2 and "fischer" not in h["out"] and blind.Test(small).hint(dict(number=2)) == h     # loading again tells no more
    t.answer(dict(number=2, answer="tal")), t.answer(dict(number=3, answer="tal"))
    assert [a["hint"] for a in t.answers] == [True, False, True, False]
    with pytest.raises(ValueError):
        t.hint(dict(number=4))


def test_new_questions_leave_the_first_answers_alone(small):
    t = blind.Test(small)
    with pytest.raises(ValueError):
        t.again({})
    for n, x in enumerate([1, 1, "fischer", "tal"]):
        t.answer(dict(number=n, answer=x))
    old = (small / "answers.jsonl").read_bytes(), (small / "secret.json").read_bytes()
    t.again({})
    assert not t.answers and not t.state()["done"]
    t.answer(dict(number=0, answer=0))
    assert old == ((small / "answers.jsonl").read_bytes(), (small / "secret.json").read_bytes())
    assert len(blind.Test(small).answers) == 1 and len(blind.Test(small, first=True).answers) == 4


def test_page_never_names_the_hidden_opponent(small, monkeypatch):
    s, _ = web.serve(0, "cpu", "Tal", small)
    game, test = s.hidden, s.test
    threading.Thread(target=s.serve_forever, daemon=True).start()
    port = s.server_address[1]

    def ask(path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.request("POST" if body is not None else "GET", path, json.dumps(body) if body is not None else None, {"Content-Type": "application/json"} if body is not None else {})
        r = c.getresponse()
        return r.status, r.read().decode()

    try:
        game.player = Puppet(*GAME.split()[1::2])
        game.choose({})
        secret = game.who
        for _, m in enumerate(GAME.split()[::2]):
            for path, body in (("/hidden/move", dict(move=m)), ("/hidden/reply", {})):
                code, text = ask(path, body)
                d = json.loads(text)
                names = d["blind"].pop("names")
                assert code == 200 and d["blind"]["truth"] is None and not d["thoughts"] and set(names.values()) == set(blind.NAMES.values())
                assert d["theme"] == "neutral" and d["chance"] is None
                assert not any(w in json.dumps(d).lower() for w in WORDS)
        assert not any(w in ask("/hidden/game.pgn")[1].lower() for w in WORDS)
        assert ask("/hidden/guess", dict(answer="tal"))[0] == 400          # not before the game is over
        ask("/hidden/resign", {})
        assert not any(w in ask("/hidden/game.pgn")[1].lower() for w in WORDS)
        d = json.loads(ask("/hidden/guess", dict(answer="tal"))[1])
        assert d["theme"] == secret.lower() and d["blind"]["truth"] == secret and test.played[0]["right"] == (secret == "Tal")
        assert ask("/hidden/guess", dict(answer="tal"))[0] == 400 and len(blind.Test(small).played) == 1
        text = ask("/test")[1]
        assert "results" not in json.loads(text) and "title" not in text
        assert "player" not in json.loads(text) and '"real"' not in text and "source" not in text
        assert ask("/hidden/new", dict(color="black", who="Tal"))[0] == 200 and game.open and not game.you
        for path in ("/quiz", "/hidden", "/blind.js", "/blind.css", "/board.js", "/board.css"):
            assert ask(path)[0] == 200
        assert ask("/secret.json")[0] == 404 == ask("/../secret.json")[0]
        assert ask("/answer", dict(number=0, answer=0))[0] == 200 and len(test.answers) == 1
    finally:
        s.shutdown()


def test_hidden_opponents_are_drawn_anew(small):
    g = blind.Hidden(Puppet(), blind.Test(small))
    seen = Counter()
    for _ in range(200):
        g.open = False
        g.choose({})
        seen[g.who] += 1
    first = g.who
    for _ in range(20):
        g.choose({})                                                # a new start before the guess keeps the opponent
    assert len(seen) == 5 and min(seen.values()) > 15 and g.who == first


def test_every_game_in_the_pack_can_be_explained(tmp_path):
    t = blind.Test(tmp_path)
    sets = 0
    while True:                                                     # play until the games run out
        for n in range(20):
            t.answer(dict(number=n, answer=0 if t.trials[n]["round"] == 1 else "tal"))
        sets += 1
        r = t.state()["results"]
        assert [len(x) for x in r["notes"]] == [len(x) for x in r["games"]]
        for games, notes in zip(r["games"], r["notes"]):
            for g, x in zip(games, notes):
                assert bool(x["title"]) == g["real"] and x["typical"] == bool(x["moves"]) and (x["typical"] or x["why"])
                assert all(m["ply"] < len(g["moves"]) for m in x["moves"])
        try:
            t.again({})
        except ValueError:
            break
    used = [g["source"] for f in tmp_path.glob("**/secret.json") for x in json.loads(f.read_text("utf-8"))["trials"] for g in x["games"]]
    assert sets >= 4 and len(used) == len(set(used)) == 30 * sets       # several sets, and no game twice
    assert len(t.answers) == 20 == len(blind.Test(tmp_path).answers)                                     # running out leaves the last set as it was


@pytest.mark.skipif(not (ROOT / "data/processed/gate/tal@y").exists(), reason="games not built")
def test_real_questions_are_fair():
    import pandas as pd
    t = blind.make(seed=5)["trials"]
    assert [x["round"] for x in t] == [1] * 10 + [2] * 10
    assert set(Counter((x["round"], x["player"]) for x in t).values()) == {2}
    games = [g for x in t for g in x["games"]]
    assert len({g["source"] for g in games}) == 30 and all(50 <= g["plies"] <= 120 for g in games)
    for x in t[:10]:
        a, b = x["games"]
        assert a["real"] != b["real"] and a["white"] == b["white"] and a["score"] == b["score"] and abs(a["plies"] - b["plies"]) <= 16
    assert Counter(x["games"][0]["real"] for x in t[10:]) == {True: 5, False: 5}
    pg = pd.read_parquet(ROOT / "data/processed/player_games.parquet").set_index(["player", "game_id"])
    for x in t:
        for g in x["games"]:
            assert not g["real"] or set(pg.loc[[(x["player"], g["source"])]].split) == {"test"}
