"""Blunder guard: Stockfish vetoes only errors the player would hardly ever make.

It looks only at moves the policy itself found unlikely. The chance of accepting such a
move falls with the expected score it loses, by a table fitted so that the engine errs as
often as the player really did (calibrate.py). After a veto the next move is drawn from
the same policy without the vetoed move. Stockfish never suggests a move.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from queue import Queue

import chess
import chess.engine
import numpy as np

from .names import ROOT, cfg

BINS = [0, .02, .05, .10, .20, .35, .55, 1.01]


class Guard:
    def __init__(self, table: dict, engines=1, nodes=None, log=None):
        self.t, self.log, c = table, log, cfg()["stockfish"]
        self.nodes, self.pool = nodes or table["nodes"], Queue()
        self.engines = []
        for _ in range(engines):
            e = chess.engine.SimpleEngine.popen_uci(str(ROOT / c["path"]), timeout=30)
            e.configure({"Threads": 1, "Hash": 16, "UCI_ShowWDL": True})
            self.engines.append(e)
            self.pool.put(e)
        self.ex = ThreadPoolExecutor(engines)
        self.seen = self.checked = self.vetoes = 0

    def score(self, e, b, nodes) -> float:
        """Expected score of the side to move."""
        if b.is_checkmate():
            return 0.
        if b.is_stalemate() or b.is_insufficient_material():
            return .5
        i = e.analyse(b, chess.engine.Limit(nodes=nodes), game=1)       # same "game": otherwise it wipes its memory every time, which is slow
        return i["wdl"].pov(b.turn).expectation()

    def one(self, a):
        b, c, rng, nodes = a
        mv, p = c.dist
        p = p.copy()
        best, e = None, self.pool.get()
        try:
            for _ in range(4):                                   # after three vetoes the least bad is kept
                i = mv.index(c.move)
                if p[i] / p.sum() >= self.t["prob"]:
                    return
                self.checked += 1
                b = b.copy()
                if best is None:
                    best = self.score(e, b, nodes)
                b.push(c.move)
                loss = max(0., best - (1 - self.score(e, b, nodes)))
                b.pop()
                if len(c.vetoed) == 3:
                    k = min([*c.vetoed, (c.move, loss)], key=lambda x: x[1])
                    c.move = k[0]
                    return
                if rng.random() < self.t["accept"][np.searchsorted(BINS, loss, "right") - 1]:
                    return
                if (p > 0).sum() < 2:
                    return
                c.vetoed.append((c.move, loss))
                p[i] = 0
                c.move = mv[int(rng.choice(len(mv), p=p / p.sum()))]
        finally:
            self.pool.put(e)

    def __call__(self, boards, choices, rngs, nodes=None):
        jobs = [(b, c, r, nodes or self.nodes) for b, c, r in zip(boards, choices, rngs) if c.source == "policy"]
        list(self.ex.map(self.one, jobs))
        self.seen += len(choices)
        self.vetoes += sum(bool(c.vetoed) for c in choices)
        if self.log:
            for b, c in zip(boards, choices):
                for m, loss in c.vetoed:
                    self.log(f"{b.fen()} vetoed {m.uci()} (loss {loss:.2f}), played {c.move.uci()}")

    def close(self):
        for e in self.engines:
            e.close()
        self.ex.shutdown()
