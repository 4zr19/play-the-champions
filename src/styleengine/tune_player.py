"""Stage 2: a player's own vector and small adapters on the frozen master network.

Trains only on the player's own moves in training games. Variants are compared,
and training is stopped early, on validation games. Test games are not touched.
"""
from __future__ import annotations

import argparse
import copy
import json
import time

import numpy as np
import pandas as pd
import torch
import torch.nn.functional as F

from . import lora
from .evaluate import wait_for_power
from .extract import cfg
from .folds import base, roles
from .model import PolicyNet
from .movematch import ci
from .names import ROOT
from .posdata import SPLITS, Positions
from .style import Style
from .tune_masters import scored

MASTERS = ROOT / "models/masters/masters.pt"
CTX = {"colour": 2, "opponent": 2, "state": 3}


def precision():
    """Rounded numbers for training only. When scoring, rounded scores tie, and ties would count as hits."""
    return torch.autocast("cuda", torch.bfloat16, enabled=torch.is_grad_enabled())


def load_masters(device="cuda"):
    z = torch.load(MASTERS, weights_only=True)
    net, st = PolicyNet(), Style(z["names"], z["knots"])
    net.load_state_dict(z["net"]), st.load_state_dict(z["style"])
    return net.eval().to(device).requires_grad_(False), st.eval().to(device).requires_grad_(False)


class Task:
    """One player's positions: weights, years, and the context tried as extra input."""

    def __init__(self, P: Positions, player: str, net, st):
        self.P, self.player, self.net, self.st = P, base(player), net, st
        pg = pd.read_parquet(ROOT / "data/processed/player_games.parquet")
        pg = pg[pg.player == self.player].set_index("game_id")
        mine = P.who == self.player
        gid = P.games.game_id.to_numpy()[P.game]
        split = P.split if "@" not in player else roles(player).map(SPLITS).reindex(P.games.game_id).fillna(-1).to_numpy(np.int8)[P.game]
        self.train = np.flatnonzero(mine & (split == 0))
        self.train = self.train[pg.weight.reindex(gid[self.train]).to_numpy() > 0]
        self.val, self.test = (scored(P, mine & (split == s)) for s in (1, 2))
        w = pg.weight.reindex(gid)
        era = pg.in_era.reindex(gid)
        t = lambda a, d=torch.float32: torch.as_tensor(np.array(a), dtype=d, device=P.device)
        self.w, self.era = t(w.fillna(0)), era.fillna(False).to_numpy(bool)
        self.year = t(P.games.year.fillna(pg.index.size and P.games.year.median()).to_numpy()[P.game])
        named = P.games[["b_who", "w_who"]].isin(st.names).to_numpy()[P.game, (~P.white).astype(int)]
        self.ctx = {"colour": t(P.white, torch.long), "opponent": t(named, torch.long)}
        v = torch.zeros(len(P.move), device=P.device)
        for ix in filter(len, (self.train, self.val, self.test)):
            v[torch.as_tensor(ix, device=P.device)] = self.value(ix)
        self.ctx["state"] = (v > .4).long() + (v > .6).long()

    @torch.inference_mode()
    def value(self, ix, batch=2048):
        out = []
        for i in range(0, len(ix), batch):
            j = torch.as_tensor(ix[i:i + batch], device=self.P.device)
            e = torch.full((len(j),), 2800., device=self.P.device)
            with precision():
                _, q = self.net(self.P.planes(j), e, e, self.st(torch.zeros_like(j), self.year[j]))
            q = q.float().softmax(1)
            out.append(q[:, 2] + q[:, 1] / 2)
        return torch.cat(out).clone()


class PlayerModel(torch.nn.Module):
    def __init__(self, task: Task, rank=0, init="soviet", ctx=(), dropout=0.1):
        super().__init__()
        self.net = lora.add(copy.deepcopy(task.net), rank, dropout)
        self.st = task.st
        W = task.st.who.weight
        if init == "generic":
            v = W[0]
        else:                                   # the average of his strongest contemporaries
            c = [x.split(",")[0] for x in cfg()["controls"][cfg()["player_window"][task.player]]]
            v = W[[task.st.index[x] for x in c if x in task.st.index]].mean(0)
        self.me = torch.nn.Parameter(v.clone())
        self.ctx = torch.nn.ParameterDict({k: torch.nn.Parameter(torch.zeros(CTX[k], len(v), device=v.device)) for k in ctx})

    def style(self, task, j):
        return self.me + self.st(torch.zeros_like(j), task.year[j]) - self.st.who.weight[0] + sum(self.ctx[k][task.ctx[k][j]] for k in self.ctx)

    def forward(self, task, j):
        e = torch.full((len(j),), 2800., device=j.device)
        with precision():
            p, v = self.net(task.P.planes(j), e, e, self.style(task, j))
        return p.float().masked_fill(task.P.mask(j), -torch.inf), v.float()


@torch.inference_mode()
def judge(f, task, ix, batch=2048):
    rank, lp = [], []
    for i in range(0, len(ix), batch):
        j = torch.as_tensor(ix[i:i + batch], device=task.P.device)
        p = torch.log_softmax(f(j), 1)
        q = p.gather(1, task.P.Y[j].unsqueeze(1))
        rank.append((p > q).sum(1)), lp.append(q.squeeze(1))
    return torch.cat(rank).cpu().numpy(), torch.cat(lp).cpu().numpy()


def generic(task, who=0):
    def f(j):
        e = torch.full((len(j),), 2800., device=j.device)
        with precision():
            p, _ = task.net(task.P.planes(j), e, e, task.st(torch.full_like(j, who), task.year[j]))
        return p.float().masked_fill(task.P.mask(j), -torch.inf)
    return f


def train(task, seed=1, lr=5e-4, lr_vec=2e-3, wd=0.05, batch=512, max_epochs=12, patience=4, evals=2, micro=256, weighted=True, log=print, **kw):
    torch.manual_seed(seed)
    m = PlayerModel(task, **kw).cuda()
    ad = [p for k, p in m.net.named_parameters() if p.requires_grad]
    vec = [m.me, *m.ctx.parameters()]
    opt = torch.optim.AdamW([dict(params=ad, lr=lr, weight_decay=wd), dict(params=vec, lr=lr_vec, weight_decay=0)] if ad else [dict(params=vec, lr=lr_vec, weight_decay=0)])
    base = [g["lr"] for g in opt.param_groups]
    wv = task.w[torch.as_tensor(task.val, device="cuda")].cpu().numpy()
    best, state, bad, step, per = np.inf, None, 0, 0, len(task.train) // batch
    rng = np.random.default_rng(seed)
    for ep in range(max_epochs):
        order = torch.as_tensor(rng.permutation(task.train), device="cuda")
        for k in range(per):
            for g, b in zip(opt.param_groups, base):
                g["lr"] = b * min(1, (step + 1) / 100) * max(.1, 1 - step / (per * max_epochs))
            if step % 20 == 0:
                wait_for_power()
            m.train()
            j = order[k * batch:(k + 1) * batch]
            w = task.w[j] if weighted else torch.ones(len(j), device="cuda")
            opt.zero_grad(set_to_none=True)
            for i, v in zip(j.split(micro), w.split(micro)):            # in parts that fit in memory; the gradient is the same
                p, _ = m(task, i)
                ((F.cross_entropy(p, task.P.Y[i], reduction="none") * v).sum() / w.sum()).backward()
            torch.nn.utils.clip_grad_norm_(ad + vec, 1.)
            opt.step()
            step += 1
            if step % (per // evals) == 0:
                m.eval()
                rank, lp = judge(lambda j: m(task, j)[0], task, task.val)
                s = -(lp * wv).sum() / wv.sum()
                log(f"    epoch {step / per:.1f} val top1 {100 * (rank == 0).mean():.2f} weighted perplexity {np.exp(s):.4f}")
                if s < best - 1e-4:
                    best, bad, state = s, 0, {k: v.detach().clone() for k, v in m.state_dict().items() if k in dict(m.named_parameters()) and dict(m.named_parameters())[k].requires_grad}
                else:
                    bad += 1
        if bad >= patience:
            break
    m.load_state_dict(state, strict=False)
    return m.eval(), best


def compare(task, ix, a, b):
    """Paired difference b minus a, resampling games."""
    g = task.P.game[ix]
    g = np.unique(g, return_inverse=True)[1]
    d1 = ci(100. * ((b[0] == 0).astype(float) - (a[0] == 0)), g)
    return d1, ci(b[1] - a[1], g)


def line(name, r, d=None):
    s = f"{name:28s} top1 {100 * (r[0] == 0).mean():.2f} top3 {100 * (r[0] < 3).mean():.2f} perplexity {np.exp(-r[1].mean()):.3f}"
    return s + (f" | gain {d[0][0]:+.2f} [{d[0][1]:+.2f}, {d[0][2]:+.2f}] pts, log-likelihood {d[1][0]:+.4f} [{d[1][1]:+.4f}, {d[1][2]:+.4f}]" if d else "")
