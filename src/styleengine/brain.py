"""One personality choosing moves: policy, value model, opening book, temperature, blunder guard.

Works on many boards at once, so the UCI engine and the self-play tests use the same code.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import chess
import numpy as np
import torch

from .book import Book
from .calculate import Net, Tree, over, study
from .model import PolicyNet, load_judge
from .moves import HISTORY, decode_move, encode_move
from .names import ROOT
from .policy import softmax
from .value import K, describe, load_head, pack, replies


def history(b: chess.Board) -> np.ndarray:
    """(8, 96) bytes, oldest first, each board seen by the side to move then."""
    out, c = [pack(b, b.turn)], b.copy(stack=HISTORY - 1)
    while c.move_stack:
        c.pop()
        out.append(pack(c, c.turn))
    return np.stack([out[-1]] * (HISTORY - len(out)) + out[::-1])


@dataclass
class Choice:
    move: chess.Move
    prob: float                         # with which this move was chosen, before any veto
    source: str                         # book, mixed or policy
    top: list = field(default_factory=list)
    score: float = .5                   # expected score for the mover, from the value head
    vetoed: list = field(default_factory=list)


class Brain:
    """`spec` is a dictionary saved by build(): network, style vectors, value head and settings."""

    def __init__(self, spec: dict | str | Path, device="cuda", era="Prime", temperature=None, depth=None, book=True, guard=None):
        z = torch.load(spec, map_location="cpu", weights_only=True) if not isinstance(spec, dict) else spec
        self.dev = torch.device(device)
        self.net = PolicyNet()
        self.net.load_state_dict(z["net"])
        self.net.eval().to(self.dev).requires_grad_(False)
        self.base = self.net                                    # judges positions; for a player this is the masters' network
        if "base" in z:
            self.base = PolicyNet()
            self.base.load_state_dict(z["base"])
            self.base.eval().to(self.dev).requires_grad_(False)
        self.judge = load_judge(self.base, z["judge"]) if z.get("judge") else None       # judges the ends of calculated lines (judgement.py)
        self.share = z.get("judge_share", 0.)                   # what its verdict counts in the calculation; 0: it only helps to notice moves
        self.notice = z.get("notice", 0.) if self.judge else 0.                          # see noticed()
        self.rating = float(z.get("rating", 2800))
        self.styles = {k: v.to(self.dev) for k, v in z["styles"].items()}       # per era, and "opponent <era>"
        self.era = era if era in self.styles else next(iter(self.styles))
        self.temperature = z["temperature"] if temperature is None else temperature
        self.depth = z.get("depth", 0) if depth is None else depth
        self.strength = z.get("value_strength", 1.)
        self.looks, self.calc = z.get("looks", 0), z.get("calculation", 0.)     # looks per candidate, and how much their result counts
        self.focus = z.get("focus")                             # (keep, deep): the best few candidates get `deep` looks
        self.shortlist = z.get("shortlist", K)                  # how many of his likeliest moves are weighed at all; the value head was taught on K
        self.head = None
        if z.get("head"):
            self.head = load_head(z["head"]).to(self.dev).requires_grad_(False)
        self.k = z.get("book_k", 2.)
        self.book = Book(ROOT / z["book"], self.era) if book and z.get("book") else None
        self.guard = guard

    @torch.inference_mode()
    def policy(self, boards: list[chess.Board]):
        """Per board: legal moves and logits, and (loss, draw, win) for the mover."""
        style, other = self.styles[self.era], self.styles["opponent " + self.era]
        h = torch.as_tensor(np.stack([history(b) for b in boards]), device=self.dev)
        bits = torch.arange(8, dtype=torch.uint8, device=self.dev)
        M, L, V = [], [], []
        for i in range(0, len(h), 1024):
            x = ((h[i:i + 1024].unsqueeze(-1) >> bits) & 1).flatten(3).view(-1, HISTORY * 12, 64).transpose(1, 2).float()
            e = torch.full((len(x),), self.rating, device=self.dev)
            with torch.autocast(self.dev.type, enabled=False):          # full precision: rounded scores would tie
                p, v = self.net(x, e, e, style.view(1, -1).expand(len(x), -1))
                if self.base is not self.net:
                    _, v = self.base(x, e, e, other.view(1, -1).expand(len(x), -1))
            L.append(p.float().cpu().numpy())
            V.append(v.float().softmax(1).cpu().numpy())
        L, V, out = np.concatenate(L).astype(np.float64), np.concatenate(V), []
        for b, l in zip(boards, L):
            mv = list(b.legal_moves)
            out.append((mv, l[[encode_move(m, b.turn) for m in mv]]))
            if not np.isfinite(out[-1][1]).all():
                raise FloatingPointError("network returned invalid numbers")
        return out, V

    def noticed(self, boards, P, top, most=2):
        """Per board up to two moves outside his usual candidates that look better than all of those by `notice` at a first glance. Every champion sees that a
        queen can be taken, even in a position so odd that the network, which has only seen normal games, does not think of it. They are then calculated like the rest."""
        kids, legal, first = [], [], [0]
        for b, (mv, _) in zip(boards, P):
            h, c = history(b), b.copy(stack=12)
            for m in mv:
                c.push(m)
                x = over(c)
                kids.append(1 - x if x is not None else np.concatenate([h, pack(c, c.turn)[None]])[-HISTORY:])
                c.pop()
            first.append(len(kids))
        q = np.array([x if np.isscalar(x) else 0. for x in kids])
        ask = [i for i, x in enumerate(kids) if not np.isscalar(x)]
        if ask:
            net = Net(self.base, self.styles["opponent " + self.era], self.rating, judge=self.judge)
            q[ask] = 1 - net(np.stack([kids[i] for i in ask]), [np.zeros(1, int)] * len(ask))[1]
        out = []
        for a, z, ix in zip(first, first[1:], top):
            v, o = q[a:z], []
            if len(v) > len(ix):
                o = [i for i in np.argsort(-v)[:most + len(ix)] if i not in set(ix) and v[i] > v[ix].max() + self.notice][:most]
            out.append(np.array(o, int))
        return out

    def logits(self, boards):
        """Policy plus, if wanted, what the value model and his own calculation say about the likeliest moves."""
        P, V = self.policy(boards)
        learned, calc = self.head is not None and self.depth > 0 and self.strength, self.looks > 0 and self.calc
        if not learned and not calc:
            return P, V
        top = [np.argsort(-l)[:self.shortlist] for _, l in P]
        add = np.zeros(sum(map(len, top)))
        if learned:
            add += self.strength * self.preference(boards, P, top)
        if calc and self.notice:
            new = self.noticed(boards, P, top)
            cut = np.cumsum([0] + [len(ix) for ix in top])
            add = np.concatenate([np.r_[add[a:z], np.full(len(n), add[a:z].mean() if z > a else 0.)] for a, z, n in zip(cut, cut[1:], new)])
            top = [np.r_[ix, n] for ix, n in zip(top, new)]
        if calc:
            T, lp = [], []
            for b, (mv, l), ix in zip(boards, P, top):
                h = history(b)
                T += [Tree(b, mv[i], h) for i in ix]
                lp.append(l[ix])
            net = Net(self.base, self.styles["opponent " + self.era], self.rating, judge=self.judge if self.share else None, share=self.share)
            add += self.calc * study(T, net, self.looks, self.focus, np.repeat(np.arange(len(top)), [len(ix) for ix in top]), np.concatenate(lp) + add, self.calc)
        first = 0
        for (_, l), ix in zip(P, top):
            s = add[first:first + len(ix)]
            first += len(ix)
            keep = np.logaddexp.reduce(l[ix])
            l[ix] += s - s.mean()
            l[ix] += keep - np.logaddexp.reduce(l[ix])          # candidates keep their joint share against the rest
        return P, V

    def preference(self, boards, P, top):
        """The learned value model's score of every candidate."""
        H, own, over = [], [], {}
        for n, (b, (mv, _), best) in enumerate(zip(boards, P, top)):
            for i in best:
                b.push(mv[i])
                if b.is_checkmate():
                    over[len(own)] = 3.
                elif b.is_stalemate() or b.is_insufficient_material():
                    over[len(own)] = 0.
                H.append(history(b))
                b.pop()
                own.append((n, i))
        H, s = np.stack(H), self.styles["opponent " + self.era].view(1, -1)
        if self.depth == 1:
            g, w = describe(self.base, H, s, self.rating)
        else:                                                           # average over the opponent's likely replies
            o, q, H = replies(self.base, H, s, 4, self.rating)
            G, W = describe(self.base, H, s, self.rating)
            o, q = torch.as_tensor(o, device=self.dev), torch.as_tensor(q, device=self.dev).unsqueeze(1)
            g = torch.zeros(len(own), G.shape[1], device=self.dev).index_add_(0, o, G.float() * q)
            w = torch.zeros(len(own), 3, device=self.dev).index_add_(0, o, W * q)
        u = self.head(g.float(), w.float()).cpu().numpy()
        first = 0
        for best in top:
            s = u[first:first + len(best)]                              # a view: changes land in u
            end = {k - first: x for k, x in over.items() if first <= k < first + len(best)}
            if end:                                                     # finished games have no reply: mate is best, a dead draw average
                rest = [x for k, x in enumerate(s) if k not in end] or [0.]
                for k, x in end.items():
                    s[k] = np.max(rest) + x if x else np.mean(rest)
            first += len(best)
        return u

    def choose(self, boards: list[chess.Board], rngs, temperature=None) -> list[Choice]:
        T = self.temperature if temperature is None else temperature
        P, V = self.logits(boards)
        out = []
        for b, (mv, l), v, rng in zip(boards, P, V, rngs):
            p, src = (softmax(l, T) if T >= .01 else (np.arange(len(l)) == l.argmax()).astype(float)), "policy"
            c = self.book.get(b) if self.book else {}
            if c:
                n = np.array([c.get(m.uci(), 0.) for m in mv])
                p, src = (n + self.k * p) / (n.sum() + self.k), "mixed" if n.sum() < 5 * self.k else "book"
            i = int(rng.choice(len(mv), p=p / p.sum()))
            top = [(mv[j], float(p[j])) for j in np.argsort(-p)[:20]]
            out.append(Choice(mv[i], float(p[i]), src, top, float(v[2] + v[1] / 2)))
            out[-1].dist = (mv, p)
        if self.guard is not None:
            self.guard(boards, out, rngs)
        return out
