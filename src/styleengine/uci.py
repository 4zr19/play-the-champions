"""UCI front end. The brain chooses the move; Stockfish may only veto implausible blunders."""
from __future__ import annotations

import math
import os
import sys
import time

import chess
import yaml

from .names import ROOT


def say(s: str):
    sys.stdout.write(s + "\n")
    sys.stdout.flush()


def share(want: float, rounds: float, shortlist: int, looks: int, focus):
    """Divide the looks he may take over this move: (moves weighed, looks at each, (keep, deep) or None). With little time the deep looks go first,
    then the moves beyond the six likeliest, and only then the looks at each move: a dozen looks are too few to trust a free queen."""
    n = shortlist if want >= shortlist * looks else min(shortlist, 6)
    each = int(min(looks * max(1, want / (shortlist * looks + (focus[0] * (focus[1] - looks) if focus else 0))) if looks else 0, want / n, rounds))
    deep = int(min(focus[1] * max(1, each / looks), each + (want - n * each) / focus[0], rounds)) if focus and each else 0
    return n, each, (focus[0], deep) if deep > each else None


class Engine:
    def __init__(self):
        self.cfg = yaml.safe_load((ROOT / "configs/engine.yaml").read_text("utf-8"))
        self.board, self.brain, self.held, self.guard, self.last = chess.Board(), None, None, None, {}
        self.opt = dict(MultiPV=3, Seed=0, SearchNodes="own", Device="auto", Era="Prime", OwnBook=True, BlunderGuard=True, GameEnd=True,
                        Temperature="own")            # chess programs send every shown default back, so it must suit every personality
        self.select(self.cfg["default"])
        self.rng = None

    def select(self, name: str):
        if self.opt.get("Personality") != name:
            self.brain = None
        self.opt["Personality"] = name

    # -- commands ---------------------------------------------------------
    def uci(self):
        o = self.opt
        say("id name StyleEngine 0.2")
        say("id author StyleEngine project, on Maia-3 by CSSLab")
        say(f"option name Personality type combo default {o['Personality']} " + " ".join(f"var {n}" for n in self.cfg["personalities"]))
        say(f"option name Era type combo default {o['Era']} var Prime var Career")
        say(f"option name Temperature type string default {o['Temperature']}")
        say(f"option name SearchNodes type string default {o['SearchNodes']}")
        for k in ("OwnBook", "BlunderGuard", "GameEnd"):
            say(f"option name {k} type check default {str(o[k]).lower()}")
        say(f"option name MultiPV type spin default {o['MultiPV']} min 1 max 20")
        say(f"option name Seed type spin default {o['Seed']} min 0 max 2147483647")
        say(f"option name Device type combo default {o['Device']} var auto var cuda var cpu")
        say("uciok")

    def setoption(self, line: str):
        name, _, value = line.partition("name")[2].partition(" value ")
        name, value = name.strip().lower(), value.strip()
        key = next((k for k in self.opt if k.lower() == name), None)
        try:
            if key is None:
                raise ValueError("unknown option")
            if key == "Personality":
                self.select(next(n for n in self.cfg["personalities"] if n.lower() == value.lower()))
            elif key == "Device":
                if value not in ("auto", "cuda", "cpu"):
                    raise ValueError("use auto, cuda or cpu")
                self.opt[key], self.brain = value, None
            elif key == "Era":
                e = value.capitalize()
                if e not in ("Prime", "Career"):
                    raise ValueError("use Prime or Career")
                self.opt[key], self.brain = e, None
            elif isinstance(self.opt[key], bool):
                if value.lower() not in ("true", "false"):
                    raise ValueError("use true or false")
                self.opt[key], self.brain = value.lower() == "true", None
            elif key in ("Temperature", "SearchNodes") and value.lower() == "own":
                self.opt[key] = "own"
            elif key == "Temperature":
                t = float(value)
                if not 0 <= t <= 5:                     # also rejects nan
                    raise ValueError("use 0 to 5")
                self.opt[key] = t
            else:
                lo, hi = {"MultiPV": (1, 20), "Seed": (0, 2**31 - 1), "SearchNodes": (0, 20000)}[key]
                self.opt[key] = min(hi, max(lo, int(value)))
                if key == "Seed":
                    self.rng = None
        except (ValueError, StopIteration) as e:
            say(f"info string option {name!r} not changed: {e or 'unknown value'}")

    def position(self, words: list[str]):
        i = words.index("moves") if "moves" in words else len(words)
        try:
            if words[1] == "startpos":
                b = chess.Board()
            elif words[1] == "fen":
                b = chess.Board(" ".join(words[2:i]))
                if any(len(b.pieces(chess.KING, c)) != 1 for c in chess.COLORS) or b.status() & chess.STATUS_OPPOSITE_CHECK:
                    raise ValueError("impossible position")
            else:
                raise ValueError("expected startpos or fen")
            for u in words[i + 1:]:
                b.push_uci(u)                           # raises on an illegal move
        except (ValueError, IndexError) as e:
            say(f"info string bad position, no move will be given: {e}")
            b = None
        self.board = b

    def load(self, device: str):
        import torch                                    # slow import, so not before it is needed

        from .behaviour import Behaviour
        from .evaluate import full_speed
        from .brain import Brain
        from .guard import Guard
        from .personality import base_spec
        p = self.cfg["personalities"][self.opt["Personality"]]
        full_speed(os.getpid())                         # Windows would otherwise put a background engine on its slowest cores
        z = base_spec(ROOT / p["weights"]) if "weights" in p else torch.load(ROOT / p["file"], map_location="cpu", weights_only=True)
        dev = ("cuda" if torch.cuda.is_available() else "cpu") if device == "auto" else device
        b = Brain(z, dev, era=self.opt["Era"], book=self.opt["OwnBook"])
        h = z.get("behaviour") if self.opt["GameEnd"] else None
        self.ends = Behaviour(h["resign me"], h["draw both"]) if h else None
        if self.guard:
            self.guard.close()
        self.guard = None
        if self.opt["BlunderGuard"] and z.get("guard"):
            try:
                self.guard = Guard(z["guard"], log=lambda m: say("info string guard: " + m))
            except (OSError, RuntimeError) as e:        # no Stockfish: play on without the guard and say so
                say(f"info string blunder guard off, Stockfish did not start: {e}")
        book, own, focus, b.focus = b.book, b.looks, b.focus, None
        b.book, b.looks = None, min(b.looks, 4)
        b.choose([chess.Board()], [self.rng])           # warm-up, so the first real move is fast
        spent, looks = [], b.looks
        for b.looks in (0, looks):                      # how long a move takes here, without and with calculating
            t = time.perf_counter()
            b.choose([chess.Board()], [self.rng])
            spent.append(time.perf_counter() - t)
        self.glance, self.pace, self.depth, self.looks = spent[0], max(1e-4, (spent[1] - spent[0]) / max(looks, 1)) * 1.3, b.depth, own
        self.focus = b.focus = focus
        self.nodes = b.shortlist * own + (focus[0] * (focus[1] - own) if focus else 0)     # looks he takes over a move when there is time
        self.shortlist = b.shortlist
        b.book = book
        self.brain = b

    def ready(self):
        if self.rng is None:
            import numpy as np
            self.rng = np.random.default_rng(self.opt["Seed"] or None)
        if self.brain is None:
            try:
                self.load(self.opt["Device"])
            except RuntimeError as e:
                if self.opt["Device"] == "cpu":
                    raise
                say(f"info string GPU not usable, using the CPU: {str(e).splitlines()[0]}")
                self.load("cpu")

    def budget(self, words: list[str]) -> float:
        """Milliseconds for this move: a small share of the clock."""
        w = {a: int(b) for a, b in zip(words, words[1:]) if b.lstrip("-").isdigit()}
        me, inc = ("wtime", "winc") if self.board.turn else ("btime", "binc")
        ms = w.get("movetime", math.inf) * .5 if "movetime" in w else w[me] / 60 + w.get(inc, 0) / 3 if me in w else math.inf
        return ms

    def think(self, words: list[str], only: list[chess.Move]) -> str:
        self.ready()
        if self.board is None or not any(self.board.legal_moves):
            return "0000"
        t, b = time.perf_counter(), self.board
        T, ms = None if self.opt["Temperature"] == "own" else self.opt["Temperature"], self.budget(words)
        left = .8 * ms / 1000 - self.glance                                     # short of time he plays on instinct
        self.brain.depth = self.depth if left > 0 else 0
        want = self.nodes if self.opt["SearchNodes"] == "own" else self.opt["SearchNodes"]
        rounds = max(0., left) / self.pace                      # pace: seconds per look at the whole shortlist
        if self.brain.dev.type != "cuda":                       # a graphics card takes as long for two moves as for all, a processor does not
            want, rounds = min(want, rounds * self.shortlist), math.inf
        self.brain.shortlist, self.brain.looks, self.brain.focus = share(want if self.brain.calc else 0, rounds, self.shortlist, self.looks, self.focus)
        try:
            c = self.brain.choose([b], [self.rng], T)[0]
        except (RuntimeError, FloatingPointError) as e:
            if self.brain.dev.type == "cpu":
                raise
            say(f"info string GPU error, continuing on the CPU: {str(e).splitlines()[0]}")
            self.load("cpu")
            c = self.brain.choose([b], [self.rng], T)[0]
        mv, p = c.dist
        keep = [i for i, m in enumerate(mv) if m in only] if only else []
        if keep:
            q = p[keep] + 1e-12
            c.dist = mv, p = [mv[i] for i in keep], q / q.sum()
            c.move = mv[int(self.rng.choice(len(mv), p=p))]
        n = int(min(self.guard.nodes, ms * 30)) if self.guard else 0            # slow processors search 60 nodes a millisecond, two searches
        if n >= 1000:
            try:
                self.guard([b], [c], [self.rng], n)
            except Exception as e:                      # Stockfish died: the move already chosen stands
                say(f"info string blunder guard off: {type(e).__name__}")
                self.guard = None
        ms = int((time.perf_counter() - t) * 1000)
        s = min(.999, max(.001, c.score))
        cp = round(400 * math.log10(s / (1 - s)))
        for k, i in enumerate((-p).argsort()[: self.opt["MultiPV"]], 1):
            say(f"info depth 1 multipv {k} score cp {cp} nodes 1 time {ms} pv {mv[i].uci()}")
            say(f"info string {mv[i].uci()} chance {100 * p[i]:.1f}% ({c.source})")
        if self.ends and b.ply() > 8:
            prev = self.last.get(b.turn, .5)
            if self.rng.random() < self.ends.resigns(c.score, prev, b.ply()):
                say("info string would resign here")
            elif self.rng.random() < self.ends.draws(c.score, prev, b):
                say("info string offers a draw")
        self.last[b.turn] = c.score
        return c.move.uci()

    def go(self, words: list[str]):
        only = []
        if "searchmoves" in words:
            for u in words[words.index("searchmoves") + 1:]:
                try:
                    only.append(chess.Move.from_uci(u))
                except ValueError:
                    break
        best = self.think(words, only)
        if "infinite" in words or "ponder" in words:    # the protocol forbids answering before stop or ponderhit
            self.held = best
        else:
            say(f"bestmove {best}")

    def release(self):
        if self.held:
            say(f"bestmove {self.held}")
            self.held = None

    def handle(self, line: str) -> bool:
        w = line.split()
        if not w:
            return True
        c = w[0]
        if c == "quit":
            return False
        if c == "uci":
            self.uci()
        elif c == "isready":
            self.ready()
            say("readyok")
        elif c == "ucinewgame":
            self.board, self.held, self.last = chess.Board(), None, {}
        elif c == "setoption":
            self.setoption(line)
        elif c == "position":
            self.position(w)
        elif c == "go":
            self.go(w)
        elif c in ("stop", "ponderhit"):
            self.release()
        return True


def main():
    e = Engine()
    for line in sys.stdin:
        if not e.handle(line.strip()):
            break
    if e.guard:
        e.guard.close()


if __name__ == "__main__":
    main()
