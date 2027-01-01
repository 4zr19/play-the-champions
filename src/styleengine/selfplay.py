"""Many games at once between two brains, ended the way real games ended."""
from __future__ import annotations

import chess
import numpy as np

from .evaluate import wait_for_power


def ended(b: chess.Board):
    """The result once the game is really over. A third repetition counts when it is on the board, not when it could be played next:
    until 31 December 2026 games stopped there although the player to move might have chosen something else."""
    if o := b.outcome():
        return o
    if b.is_repetition(3):
        return chess.Outcome(chess.Termination.THREEFOLD_REPETITION, None)
    if b.is_fifty_moves():
        return chess.Outcome(chess.Termination.FIFTY_MOVES, None)
    return None


def play(a, b, n: int, seed: int, behave=None, max_plies=300, log=print) -> list[dict]:
    """a plays White in the even games. `behave` is (a's behaviour, b's behaviour)."""
    rng = np.random.default_rng(seed)
    G = [dict(i=i, a_white=i % 2 == 0, board=chess.Board(), rng=np.random.default_rng([seed, i]), score={}, source=[], prob=[], vetoes=0) for i in range(n)]
    live, out = list(G), []

    def finish(g, result, how):
        bd = g["board"]
        out.append(dict(i=g["i"], a_white=g["a_white"], result=result, end=how, moves=" ".join(m.uci() for m in bd.move_stack), plies=bd.ply(),
                        source=" ".join(g["source"]), prob=g["prob"], vetoes=g["vetoes"]))
        live.remove(g)

    ply = 0
    while live:
        wait_for_power()
        for who, brain in ((True, a), (False, b)):
            S = [g for g in live if (g["board"].turn == g["a_white"]) == who]
            if not S:
                continue
            C = brain.choose([g["board"] for g in S], [g["rng"] for g in S])
            for g, c in zip(S, C):
                bd = g["board"]
                prev = g["score"].get(who, .5)
                g["score"][who] = c.score
                if behave and bd.ply() > 8:
                    h = behave[0 if who else 1]
                    if g["rng"].random() < h.resigns(c.score, prev, bd.ply()):
                        finish(g, "0-1" if bd.turn else "1-0", "resignation")
                        continue
                    if g["rng"].random() < h.draws(c.score, prev, bd):
                        finish(g, "1/2-1/2", "agreed draw")
                        continue
                if who:
                    g["source"].append(c.source[0])
                    g["prob"].append(round(c.prob, 3))
                    g["vetoes"] += bool(c.vetoed)
                bd.push(c.move)
                o = ended(bd)
                if o or bd.ply() >= max_plies:
                    finish(g, o.result() if o else "1/2-1/2", o.termination.name.lower() if o else "move limit")
        ply += 1
        if ply % 5 == 0:
            log(f"  about move {ply}: {len(live)} of {n} games still going", flush=True)
    return sorted(out, key=lambda g: g["i"])
