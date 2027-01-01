"""Train and judge a player's value model: no search, one ply, two plies."""
from __future__ import annotations

import copy

import numpy as np
import torch
import torch.nn.functional as F

from .evaluate import wait_for_power
from .moves import HISTORY
from .tune_player import Task, generic
from .value import K, ValueHead, after, describe, replies


class Candidates:
    """For each position: the K likeliest moves and the board after each. The played move is added when training."""

    def __init__(self, task: Task, ix, logits_of, add_played: bool, workers_boards=None):
        P, dev = task.P, task.P.device
        self.ix, self.t = np.asarray(ix), torch.as_tensor(np.asarray(ix), device=dev)
        lp, mv = [], []
        with torch.inference_mode():
            for i in range(0, len(ix), 2048):
                j = self.t[i:i + 2048]
                l = torch.log_softmax(logits_of(j), 1)
                y = P.Y[j]
                if add_played:                          # the played move goes first, then the best others
                    o = l.scatter(1, y.unsqueeze(1), -torch.inf)
                    v, m = o.topk(K - 1, 1)
                    v, m = torch.cat([l.gather(1, y.unsqueeze(1)), v], 1), torch.cat([y.unsqueeze(1), m], 1)
                else:
                    v, m = l.topk(K, 1)
                lp.append(v.cpu()), mv.append(m.cpu())
        self.lp, self.mv = torch.cat(lp), torch.cat(mv).numpy()
        self.ok = torch.isfinite(self.lp)
        B = P.B[self.t].cpu().numpy()
        n, k = np.nonzero(self.ok.numpy())
        self.n, self.k = n, k
        self.child = np.stack([after(B[a], int(self.mv[a, c])) for a, c in zip(n, k)])
        # History of the new position: the last seven boards, then the new one. Kept as indices to save memory.
        back = np.arange(HISTORY - 2, -1, -1)
        self.hist = np.maximum(self.ix[:, None] - back, P.start[self.ix][:, None])

    def features(self, task, net):
        P, G, V = task.P, [], []
        s = task.st(torch.zeros(len(self.ix), dtype=torch.long, device=P.device), task.year[self.t])
        for i in range(0, len(self.n), 2048):
            a = self.n[i:i + 2048]
            h = torch.cat([P.B[torch.as_tensor(self.hist[a], device=P.device)], torch.as_tensor(self.child[i:i + 2048], device=P.device).unsqueeze(1)], 1)
            g, v = describe(net, h, s[torch.as_tensor(a, device=P.device)])
            G.append(g), V.append(v)
        N = len(self.ix)
        self.g = torch.zeros(N, K, 512, dtype=torch.half, device=P.device)
        self.v = torch.zeros(N, K, 3, device=P.device)
        n, k = (torch.as_tensor(z, device=P.device) for z in (self.n, self.k))
        self.g[n, k], self.v[n, k] = torch.cat(G), torch.cat(V)
        self.lp, self.ok = self.lp.to(P.device), self.ok.to(P.device)
        self.y = P.Y[self.t]
        self.m = torch.as_tensor(self.mv, device=P.device)
        return self


def look_ahead(c: Candidates, task: Task, net, R=4, chunk=8192) -> Candidates:
    """Replace each candidate's features by their average over the opponent's likely replies (two plies)."""
    P, dev = task.P, task.P.device
    s = task.st(torch.zeros(len(c.ix), dtype=torch.long, device=dev), task.year[c.t])
    g, v = torch.zeros_like(c.g), torch.zeros_like(c.v)
    for i in range(0, len(c.n), chunk):
        a = c.n[i:i + chunk]
        wait_for_power()
        h = np.concatenate([P.B[torch.as_tensor(c.hist[a], device=dev)].cpu().numpy(), c.child[i:i + chunk, None]], 1)
        o, w, h2 = replies(net, h, s[torch.as_tensor(a, device=dev)], R)
        G, V = describe(net, h2, s[torch.as_tensor(a[o], device=dev)])
        n, k = (torch.as_tensor(z[i:i + chunk][o], device=dev) for z in (c.n, c.k))
        w = torch.as_tensor(w, device=dev).unsqueeze(1)
        g.index_put_((n, k), (G.float() * w).half(), accumulate=True)
        v.index_put_((n, k), V * w, accumulate=True)
    d = copy.copy(c)
    d.g, d.v = g, v
    return d


def fit(tr: Candidates, w, va: Candidates, wv, seed=0, epochs=30, lr=1e-3, wd=0.1, log=print, start=None):
    """Contrast the chosen move with those passed over, on top of what the masters' policy already says."""
    torch.manual_seed(seed)
    h = ValueHead().cuda()
    if start is not None:
        h.load_state_dict(start)
    opt = torch.optim.AdamW(h.parameters(), lr=lr, weight_decay=wd)
    best, state, bad = np.inf, None, 0

    def loss(c, j, ww):
        s = (c.lp[j].float() + h(c.g[j].float(), c.v[j])).masked_fill(~c.ok[j], -1e9)
        hit = c.m[j] == c.y[j].unsqueeze(1)
        l = -(torch.log_softmax(s, 1) * hit).sum(1)
        k = ww[j] * hit.any(1)
        return (l * k).sum() / k.sum()

    for ep in range(epochs):
        h.train()
        for j in torch.randperm(len(tr.ix), device="cuda").split(1024):
            opt.zero_grad()
            loss(tr, j, w).backward()
            opt.step()
        h.eval()
        with torch.inference_mode():
            v = float(loss(va, torch.arange(len(va.ix), device="cuda"), wv))
        if v < best - 1e-5:
            best, state, bad = v, {k: x.clone() for k, x in h.state_dict().items()}, 0
        else:
            bad += 1
            if bad >= 4:
                break
    h.load_state_dict(state)
    log(f"    value head: stopped after {ep + 1} passes, validation loss among candidates {best:.4f}")
    return h.eval()


@torch.inference_mode()
def rerank(c: Candidates, u, strength):
    """Rank and log-probability of the played move after adding the value score to the candidates."""
    l = c.lp.float()
    keep = torch.logsumexp(l.masked_fill(~c.ok, -torch.inf), 1, keepdim=True)
    s = (l + strength * u).masked_fill(~c.ok, -torch.inf)
    s = s - torch.logsumexp(s, 1, keepdim=True) + keep
    hit = c.m == c.y.unsqueeze(1)
    inside = hit.any(1)
    q = torch.where(inside, (s.masked_fill(~hit, -torch.inf)).max(1).values, torch.nan)
    rank = torch.where(inside, (s > q.unsqueeze(1)).sum(1), K)
    return rank.cpu().numpy(), q.cpu().numpy(), inside.cpu().numpy()
