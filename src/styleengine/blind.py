"""Guess the Player, a game for fun (it began as the blind test of Phase 7). Round 1: which of two games did the champion really play? Round 2: which champion is this? Round 3, if wanted: play
a hidden opponent and guess who he was.

It is part of the app (styleengine.web, page /quiz). The questions are made on first use, and it resumes where it stopped.

  python -m styleengine.blind            the results of the first twenty questions

The games are drawn by chance and the choice is never printed. The rules were fixed before the first answer: reports/phase7_rules.md
"""
from __future__ import annotations

import datetime
import json
import math
import random
import threading
import time
from functools import lru_cache
from pathlib import Path

import chess
import yaml

from .names import ROOT
from .web import Game

DIR = ROOT / "data/processed/blind"
PACK = Path(__file__).parent / "quiz_games.json"
GAMES = {"tal": "tal@y", "nezhmetdinov": "nezhmetdinov", "fischer": "fischer@x", "kasparov": "kasparov@x", "carlsen": "carlsen@x"}       # the full games of the versions now in use
NAMES = {"tal": "Tal", "nezhmetdinov": "Nezhmetdinov", "fischer": "Fischer", "kasparov": "Kasparov", "carlsen": "Carlsen"}
PLIES, APART = (50, 120), 16


@lru_cache
def pack() -> dict:
    """The games the quiz draws from, with what is said about each at the end. Made by quizpack.py."""
    return json.loads(PACK.read_text("utf-8"))


def pools(player: str) -> tuple[list[dict], list[dict]]:
    """Real games nothing was trained on and the engine's games, as he saw them: moves, his colour, his score."""
    return tuple([{k: g[k] for k in ("moves", "white", "score", "plies", "source")} for g in pack()[player][kind]] for kind in ("real", "engine"))


def make(seed=None, pairs=2, skip=frozenset()) -> dict:
    """Round 1: `pairs` pairs per player, alike in colour, result and length. Round 2: one real and one engine game per player, none seen before."""
    rng = random.Random(seed) if seed is not None else random.SystemRandom()
    one, two = [], []
    for p in GAMES:
        real, engine = (rng.sample(x, len(x)) for x in ([g for g in pool if g["source"] not in skip] for pool in pools(p)))
        for _ in range(pairs):
            e, r = next((e, r) for e in engine for r in real if e["white"] == r["white"] and e["score"] == r["score"] and abs(e["plies"] - r["plies"]) <= APART)
            engine.remove(e), real.remove(r)
            games = [r | dict(real=True), e | dict(real=False)]
            rng.shuffle(games)
            one.append(dict(round=1, player=p, games=games))
        two += [dict(round=2, player=p, games=[x | dict(real=k)]) for x, k in ((real[0], True), (engine[0], False))]
    rng.shuffle(one), rng.shuffle(two)
    return dict(made=datetime.datetime.now().isoformat(timespec="seconds"), trials=one + two)


def shown(g: dict) -> dict:
    b = chess.Board()
    rows, sans, checks, moves = [b.board_fen()], [], [None], g["moves"].split()
    for u in moves:
        m = chess.Move.from_uci(u)
        sans.append(b.san(m))
        b.push(m)
        rows.append(b.board_fen())
        checks.append(chess.square_name(b.king(b.turn)) if b.is_check() else None)
    return dict(you="w" if g["white"] else "b", positions=rows, sans=sans, moves=moves, checks=checks, score=g["score"])


def chance(k: int, n: int, p: float) -> float:
    """Probability of at least k right by guessing."""
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))


def cards() -> list[dict]:
    """A short style card per player. Every claim in it is measured: reports/*_style.json"""
    c = yaml.safe_load((ROOT / "configs/engine.yaml").read_text("utf-8"))["personalities"]
    return [dict(id=k, name=c[n]["name"], years=c[n]["years"], about=c[n]["about"], look=c[n]["look"]) for k, n in NAMES.items()]


class Test:
    """Keeps the secret. The page only ever gets the games and, once every question is answered, the truth."""

    def __init__(self, folder=DIR, first=False):
        """Opens the newest set of questions. Later sets lie in set2, set3, ... beside the first one, which stays as it was."""
        self.top, self.lock = folder, threading.RLock()
        sets = [folder] + sorted(folder.glob("set*"), key=lambda p: int(p.name[3:]))
        rows = self.open(sets[0])
        self.played = [r for r in rows if r["round"] == 3]
        if len(sets) > 1 and not first:
            self.open(sets[-1])

    def open(self, folder, skip=frozenset()) -> list[dict]:
        f = folder / "secret.json"
        if not f.exists():
            for n in range(20):                                 # an unlucky draw can leave a game without a partner: draw again
                try:
                    new = make(skip=skip)
                    break
                except (StopIteration, IndexError):
                    if n == 19:
                        raise ValueError("there are not enough unused games left for another set") from None
            folder.mkdir(parents=True, exist_ok=True)           # only now: running out must not leave an empty set behind
            f.write_text(json.dumps(new), "utf-8")
        secret = json.loads(f.read_text("utf-8"))
        self.folder, self.trials, self.made = folder, secret["trials"], secret.get("made", "")
        self.log = folder / "answers.jsonl"
        rows = [json.loads(l) for l in self.log.read_text("utf-8").splitlines()] if self.log.exists() else []
        self.answers, self.hinted = [r for r in rows if r["round"] < 3], False
        return rows

    def again(self, a: dict):
        """Twenty new questions, from games not used before."""
        if len(self.answers) < len(self.trials):
            raise ValueError("finish these questions first")
        sets = [self.top] + list(self.top.glob("set*"))
        seen = {g["source"] for s in sets for t in json.loads((s / "secret.json").read_text("utf-8"))["trials"] for g in t["games"]}
        self.open(self.top / f"set{len(sets) + 1}", seen)

    def hint(self, a: dict) -> dict:
        """Round 1: what sets him apart. Round 2: two names it is not, the same two however often the page is loaded."""
        n = len(self.answers)
        if n == len(self.trials) or a.get("number") != n:
            raise ValueError("this question has already been answered")
        t, self.hinted = self.trials[n], True
        if t["round"] == 1:
            return dict(hint=next(c["look"] for c in cards() if c["id"] == t["player"]))
        x, y = random.Random(f"{self.made} {n}").sample([p for p in NAMES if p != t["player"]], 2)
        return dict(hint=f"It is not {NAMES[x]}, and it is not {NAMES[y]}.", out=[x, y])

    def explain(self):
        """The telling moves of these games, or None if they are not known."""
        f = self.folder / "notes.json"                          # the very first set was made before there was a pack
        if f.exists():
            return json.loads(f.read_text("utf-8"))
        known = {g["source"]: g["note"] for p in pack().values() for kind in p.values() for g in kind}
        try:
            return [[known[g["source"]] for g in t["games"]] for t in self.trials]
        except KeyError:
            return None

    def show(self) -> dict:
        with self.lock:
            return self.state()

    def answers_to(self) -> dict:
        """What the quiz page may ask for."""
        def locked(f, shows):
            def g(a):
                with self.lock:
                    r = f(a)
                    return self.state() if shows else r
            return g
        return {"/answer": locked(self.answer, True), "/hint": locked(self.hint, False), "/again": locked(self.again, True)}

    def save(self, row: dict):
        row["at"] = datetime.datetime.now().isoformat(timespec="seconds")
        with open(self.top / "answers.jsonl" if row["round"] == 3 else self.log, "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")

    def state(self) -> dict:
        n, one = len(self.answers), sum(t["round"] == 1 for t in self.trials)
        out = dict(number=n, one=one, total=len(self.trials), names=NAMES, done=n == len(self.trials), played=len(self.played), cards=cards())
        if out["done"]:
            return out | dict(results=self.results() | dict(games=[[shown(g) | dict(real=g["real"]) for g in t["games"]] for t in self.trials], notes=self.explain()))
        t = self.trials[n]
        return out | dict(round=t["round"], who=NAMES[t["player"]] if t["round"] == 1 else None, games=[shown(g) for g in t["games"]])

    def answer(self, a: dict):
        n = len(self.answers)
        if n == len(self.trials) or a.get("number") != n:
            raise ValueError("this question has already been answered")
        t, x = self.trials[n], a.get("answer")
        if (x not in (0, 1) or isinstance(x, bool)) if t["round"] == 1 else x not in NAMES:
            raise ValueError("unknown answer")
        right = t["games"][x]["real"] if t["round"] == 1 else x == t["player"]
        row = dict(round=t["round"], number=n, answer=x, right=bool(right), known=a.get("known") is True, seconds=min(36000, max(0, int(a.get("seconds") or 0))), hint=self.hinted)
        self.save(row)
        self.answers.append(row)
        self.hinted = False

    def results(self) -> dict:
        rows = []
        for t, a in zip(self.trials, self.answers):
            g = t["games"]
            rows.append(dict(round=t["round"], who=NAMES[t["player"]], right=a["right"], known=a["known"], said="AB"[a["answer"]] if t["round"] == 1 else NAMES[a["answer"]],
                             truth="AB"[[x["real"] for x in g].index(True)] if t["round"] == 1 else NAMES[t["player"]], real=None if t["round"] == 1 else g[0]["real"]))
        use = [r for r in rows if not r["known"]]
        part = lambda k: [r for r in use if k(r)]
        s = lambda x, p: dict(right=sum(r["right"] for r in x), of=len(x), luck=chance(sum(r["right"] for r in x), len(x), p) if x else 1.)
        return dict(rows=rows, one=s(part(lambda r: r["round"] == 1), .5), two=s(part(lambda r: r["round"] == 2), .2),
                    real=s(part(lambda r: r["real"] is True), .2), engine=s(part(lambda r: r["real"] is False), .2), play=s(self.played, .2), known=len(rows) - len(use))


class Hidden(Game):
    """Round 3. The ordinary game, but nothing that reaches the page says who it is, not even how long he thinks."""
    WAIT = (12., 7.)                                    # seconds for his first move (loading him takes time) and for the others: more than any of them needs

    def __init__(self, player, test: Test):
        self.test, self.open = test, True               # open: this opponent has not been guessed yet
        super().__init__(player, NAMES[random.SystemRandom().choice(list(NAMES))])
        self.begun = True

    def new(self, a: dict):
        if not self.open:
            self.who, self.open = NAMES[random.SystemRandom().choice(list(NAMES))], True
        super().new(dict(who=a.get("who") if a.get("who") in self.cfg else self.who, color=a.get("color", "white")))

    def choose(self, a: dict):
        """From the page: only the colour counts."""
        self.new(dict(color=a.get("color", "white")))

    @property
    def short(self):
        return "Your opponent"

    def reply(self, a: dict):
        wait, t = self.WAIT[not self.switch()], time.perf_counter()
        super().reply(a)
        time.sleep(max(0., wait - (time.perf_counter() - t)))

    def state(self) -> dict:
        s = super().state()
        keep = ("short", "you", "turn", "positions", "moves", "sans", "checks", "legal", "result", "offer", "said", "begun")      # anything new stays out until it is added here
        return {k: s[k] for k in keep} | dict(who="hidden", name="Hidden opponent" if self.open else s["name"], era="Prime", thoughts=[], players=[], chance=None, clock=None, changed=False, eraname="" if self.open else s["eraname"],
                                              theme="neutral" if self.open else s["theme"],
                                              blind=dict(open=self.open, names=NAMES, moves=len(self.board.move_stack), truth=None if self.open else self.who))

    def pgn(self) -> str:
        return super().pgn().replace(self.cfg[self.who].get("name", self.who) + " (engine)", "Hidden opponent")

    def actions(self) -> dict:
        return super().actions() | dict(new=self.choose, guess=self.guess)

    def guess(self, a: dict):
        x = a.get("answer")
        if not self.open or not self.result or len(self.board.move_stack) < 20:
            raise ValueError("finish a game of at least ten moves first")
        if x not in NAMES:
            raise ValueError("unknown answer")
        row = dict(round=3, answer=x, truth=self.who, right=NAMES[x] == self.who, known=False, moves=" ".join(m.uci() for m in self.board.move_stack), result=self.result[0])
        self.test.save(row)
        self.test.played.append(row)
        self.open = False


def report():
    t = Test(first=True)
    if len(t.answers) < len(t.trials):
        raise SystemExit(f"{len(t.answers)} of {len(t.trials)} questions answered. The results come when all are.")
    r = t.results()
    for k, name in (("one", "Round 1, real or engine"), ("two", "Round 2, who is it"), ("real", "  his real games"), ("engine", "  the engine's games"), ("play", "Round 3, played")):
        print(f"{name:26s} {r[k]['right']} of {r[k]['of']} right; at least as many by guessing: {100 * r[k]['luck']:.0f}%")
    for x in r["rows"]:
        print(x)


if __name__ == "__main__":
    report()
