"""Calculation: what happens after each move he is considering, if both sides play like masters.

Every candidate gets its own small tree with the same number of looks. Lines are chosen by the
masters' network (its likely moves first, then those that turn out well) and judged by the same
network. No Stockfish, no hand-written evaluation: it sees what a strong human would look at.
"""
from __future__ import annotations

import chess
import numpy as np
import torch

from .moves import HISTORY, encode_move
from .value import pack

C = 1.5                 # how far to stray from the likeliest moves
DROP = .15              # an unvisited move is first assumed slightly worse than its parent


class Node:
    __slots__ = ("moves", "p", "n", "w", "kids", "v", "bits")

    def __init__(self, bits):
        self.bits, self.moves, self.v = bits, None, None        # v: expected score of the side to move here


class Net:
    """The masters' network on packed boards, many at a time."""

    def __init__(self, net, style, rating=2800., batch=1024, judge=None, share=1.):
        """judge: a model.Judge whose verdict on a position counts for `share`, the network's own guess of the result for the rest."""
        self.net, self.style, self.rating, self.batch, self.dev, self.judge, self.share = net, style, rating, batch, style.device, judge, share
        self.bits = torch.arange(8, dtype=torch.uint8, device=self.dev)

    @torch.inference_mode()
    def __call__(self, H, legal, owner=None):
        """H (N, 8, 96) bytes; legal: list of index arrays. Returns a prior per legal move and the mover's expected score."""
        out, V = [], []
        for i in range(0, len(H), self.batch):
            h = torch.as_tensor(H[i:i + self.batch], device=self.dev)
            x = ((h.unsqueeze(-1) >> self.bits) & 1).flatten(3).view(len(h), HISTORY * 12, 64).transpose(1, 2).float()
            e = torch.full((len(h),), self.rating, device=self.dev)
            s = self.style.view(1, -1).expand(len(h), -1) if self.style.dim() == 1 else self.style[owner[i:i + self.batch]]
            with torch.autocast(self.dev.type, torch.bfloat16, enabled=self.dev.type == "cuda"):
                p, v = self.net(x, e, e, s, self.judge)
            some = legal[i:i + self.batch]
            n = np.array([len(a) for a in some])
            row = torch.as_tensor(np.repeat(np.arange(len(some)), n), device=self.dev)
            out.append(p[row, torch.as_tensor(np.concatenate(some), device=self.dev)].float().cpu().numpy())
            v, verdict = (v, None) if self.judge is None else v
            v = v.float().softmax(1)
            v = v[:, 2] + v[:, 1] / 2
            V.append((v if verdict is None else (1 - self.share) * v + self.share * verdict.float().sigmoid()).cpu().numpy())
        flat, V, P, k = np.concatenate(out), np.concatenate(V), [], 0
        for a in legal:
            l = flat[k:k + len(a)]
            k += len(a)
            l = np.exp(l - l.max())
            P.append(l / l.sum())
        return P, V


def over(b: chess.Board):
    """Expected score of the side to move if the game has ended, otherwise None."""
    if b.is_checkmate():
        return 0.
    if b.is_stalemate() or b.is_insufficient_material() or b.halfmove_clock >= 100 or b.is_repetition(2):
        return .5
    return None


class Tree:
    def __init__(self, board: chess.Board, move: chess.Move, past: np.ndarray):
        self.b = board.copy(stack=12)
        self.b.push(move)
        self.past = past                                        # packed boards up to and including the root position
        self.root = Node(pack(self.b, self.b.turn))
        self.total = self.visits = 0.                           # for the player: expected score after the move

    def descend(self):
        """Walk to a new position. Returns what the network needs, or None if the line ended by itself."""
        b, nd, self.path = self.b, self.root, []
        seen = [nd.bits]
        while nd.moves is not None:
            q = np.where(nd.n > 0, nd.w / np.maximum(nd.n, 1), nd.v - DROP)
            i = int(np.argmax(q + C * nd.p * np.sqrt(nd.n.sum() + 1) / (1 + nd.n)))
            self.path.append((nd, i))
            b.push(nd.moves[i])
            if nd.kids[i] is None:
                nd.kids[i] = Node(pack(b, b.turn))
            nd = nd.kids[i]
            seen.append(nd.bits)
        self.leaf = nd
        if nd.v is None:
            nd.v = over(b)
        if nd.v is not None:                                    # a finished game keeps its score, and no moves
            self.back(nd.v)
            return None
        self.mv = list(b.legal_moves)
        h = np.concatenate([self.past, np.stack(seen)])[-HISTORY:]
        return h, np.array([encode_move(m, b.turn) for m in self.mv])

    def grow(self, p, v):
        nd = self.leaf
        nd.moves, nd.p, nd.v = self.mv, p, float(v)
        nd.n, nd.w, nd.kids = np.zeros(len(p)), np.zeros(len(p)), [None] * len(p)
        self.back(nd.v)

    def back(self, v):
        for nd, i in reversed(self.path):
            v = 1 - v
            nd.n[i] += 1
            nd.w[i] += v
            self.b.pop()
        self.total += 1 - v                                     # the root is seen by the opponent
        self.visits += 1


def calculate(trees: list[Tree], net: Net, looks: int, owner=None, at=()) -> dict:
    """Gives every tree `looks` more looks. Returns the mean result per tree at each count in `at` and at the end."""
    out = {}
    for t in range(1, looks + 1):
        ask = [(k, a) for k, tr in enumerate(trees) if (a := tr.descend()) is not None]
        if ask:
            who = None if owner is None else torch.as_tensor(np.asarray(owner)[[k for k, _ in ask]], device=net.dev)
            P, V = net(np.stack([a[0] for _, a in ask]), [a[1] for _, a in ask], who)
            for (k, _), p, v in zip(ask, P, V):
                trees[k].grow(p, v)
        if t in at or t == looks:
            out[t] = np.array([tr.total / tr.visits for tr in trees])
    return out


def best(group, score, keep: int) -> np.ndarray:
    """Indices of the `keep` highest scores in every group."""
    group, o = np.asarray(group), np.lexsort((-np.asarray(score), group))
    return np.sort(o[np.arange(len(o)) - np.searchsorted(group[o], group[o]) < keep])


def study(trees: list[Tree], net: Net, looks: int, focus=None, group=None, prior=None, weight=1., chunk=3000) -> np.ndarray:
    """Compare all candidates with `looks` looks each. With focus = (keep, deep), then go deeper into the best few of
    every group by prior + weight * result, up to `deep` looks, as a player does."""
    run = lambda T, n: np.concatenate([calculate(T[a:a + chunk], net, n)[n] for a in range(0, len(T), chunk)])
    q = run(trees, looks)
    if focus and focus[1] > looks:
        k = best(group, np.asarray(prior) + weight * q, focus[0])
        q[k] = run([trees[i] for i in k], focus[1] - looks)
    return q
