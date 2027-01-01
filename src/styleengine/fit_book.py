"""How much should his real opening counts outweigh his policy? Fitted on validation games, book from training games."""
from __future__ import annotations

import json
import sys

import chess
import numpy as np

from .book import MAX_PLY, Book, games, save
from .brain import Brain
from .movematch import ci
from .names import ROOT
from .policy import softmax

KS = (.25, .5, 1, 2, 4, 8, 16, 32)


def main(player, brain: Brain, T=1.):
    f = ROOT / f"models/{player}/book_train.json"
    print("positions in the book:", save(player, ("train",), f))
    bk, boards, played, gid, w = Book(f, "Prime"), [], [], [], []
    for r in games(player, ("val",)).itertuples():
        b = chess.Board()
        for u in r.moves.split()[:MAX_PLY]:
            if b.turn == (r.colour == "white"):
                boards.append(b.copy()), played.append(u), gid.append(r.game_id), w.append(1. if r.in_era else .35)
            b.push_uci(u)
    L, _ = brain.logits(boards)
    g, w = np.unique(gid, return_inverse=True)[1], np.array(w)
    C = [bk.get(b) for b in boards]
    inside = np.array([bool(c) for c in C])
    move = np.array([b.fullmove_number for b in boards])

    def lp(k):
        out, top = [], []
        for (mv, l), c, u in zip(L, C, played):
            p, U = softmax(l, T), [m.uci() for m in mv]
            if c and k is not None:
                n = np.array([c.get(m, 0.) for m in U])
                p = (n + k * p) / (n.sum() + k)
            i = U.index(u)
            out.append(np.log(p[i])), top.append((p > p[i]).sum() == 0)
        return np.array(out), np.array(top)
    a, ta = lp(None)
    res = {}
    print(f"{len(boards):,} opening positions, {100 * inside.mean():.0f}% in the book; policy alone in book: first choice right {100 * ta[inside].mean():.1f}%, perplexity {np.exp(-np.average(a[inside], weights=w[inside])):.3f}")
    for k in KS:
        x, tx = lp(k)
        res[k] = float(np.average(x[inside], weights=w[inside]))
        d = ci((x - a)[inside], np.unique(g[inside], return_inverse=True)[1])
        print(f"  k={k:<5} first choice right {100 * tx[inside].mean():.1f}%, perplexity {np.exp(-res[k]):.3f}, log-likelihood gain {d[0]:+.3f} [{d[1]:+.3f}, {d[2]:+.3f}]")
    k = max(res, key=res.get)
    cover = {int(m): round(100 * float(inside[move == m].mean())) for m in (1, 3, 5, 7, 9, 12, 15)}
    print("kept k =", k, " share of his unseen games still in book at move:", cover)
    (ROOT / f"models/{player}/book.json").write_text(json.dumps(dict(k=k, logp=res, cover=cover), indent=1, default=float), "utf-8")
    return k


if __name__ == "__main__":
    main(sys.argv[1], Brain(ROOT / f"models/{sys.argv[1]}/{sys.argv[1]}.pt", book=False))
