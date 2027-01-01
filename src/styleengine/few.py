"""A player with few games (Nezhmetdinov): which starting point, and how much of his own on top, predicts his unseen games best?

  python -m styleengine.few nezhmetdinov near            each named master, as he is, on all his games outside the test set
  python -m styleengine.few nezhmetdinov policy --fold 0 (0 to 4)   the variants below, judged on the games left out
  python -m styleengine.few nezhmetdinov choose
  python -m styleengine.few nezhmetdinov head --fold 0   preference heads: borrowed, his own, or a borrowed one trained on
  python -m styleengine.few nezhmetdinov choose-head
  python -m styleengine.few nezhmetdinov pack --fold 0   (0 to 4, then all)
  python -m styleengine.few nezhmetdinov join            the folds' looks and judged moves as one set
  python -m styleengine.few nezhmetdinov finish          after settle and guard on "nezhmetdinov@cv"

The network stays frozen. Rules fixed before any result was seen (30 December 2026):
  1. Variants are compared by the likelihood of his moves in games the model did not see (five folds, whole games).
  2. Of the variants within one standard error of the best one, the simplest is kept.
  3. A start from Tal is kept only if it clearly beats every start without Tal: he must not become a copy.
  4. No game of Tal's is ever used as his.
"""
from __future__ import annotations

import argparse
import copy
import json
import shutil
import time

import numpy as np
import pandas as pd
import torch
import torch.nn.functional as F

from . import fit_book, lora
from .brain import Brain
from .evaluate import wait_for_power
from .fit_value import Candidates, fit, look_ahead, rerank
from .folds import FOLDS, fold_of
from .model import PolicyNet
from .movematch import ci
from .names import ROOT, players
from .personality import build
from .posdata import Positions
from .tune_player import Task, generic, judge, load_masters, precision
from .value import K, load_head

# In order of simplicity. start: whose vector and network; mix: learn a blend of the named masters; vector: learn his own; rank: adapters.
VARIANTS = {
    "unnamed master": dict(),
    "nearest master": dict(start="nearest"),
    "blend of masters": dict(mix=True),
    "unnamed master + own vector": dict(vector=True),
    "blend + own vector": dict(mix=True, vector=True),
    "blend + vector + adapters r1": dict(mix=True, vector=True, rank=1),
    "blend + vector + adapters r2": dict(mix=True, vector=True, rank=2),
    "Tal as he is": dict(start="tal"),
    "Tal + own vector": dict(start="tal", vector=True),
    "Tal + vector + adapters r1": dict(start="tal", vector=True, rank=1),
    "Tal + vector + adapters r2": dict(start="tal", vector=True, rank=2),
}
STRENGTHS = (.25, .5, .75, 1., 1.5)


def where(player, tag=""):
    d = ROOT / "models" / (player + tag)
    d.mkdir(parents=True, exist_ok=True)
    return d


class FewModel(torch.nn.Module):
    """Frozen network + style vector = start + blend of named masters + his own part + the year."""

    def __init__(self, t: Task, start="unnamed", mix=False, vector=False, rank=0, nearest=None, tal=None, dropout=.1):
        super().__init__()
        W = t.st.who.weight
        net, s = t.net, W[0]
        if start == "tal":
            net, s = tal
        elif start == "nearest":
            s = W[nearest]
        self.net = lora.add(copy.deepcopy(net), rank, dropout) if rank else net.requires_grad_(False)
        self.st, self.ctx = t.st, {}
        self.register_buffer("start", s.detach().clone())
        self.blend = torch.nn.Parameter(torch.zeros(len(W) - 1, device=W.device)) if mix else None
        self.own = torch.nn.Parameter(torch.zeros_like(s)) if vector else None

    @property
    def me(self):
        """Without the year. The blend replaces the unnamed master."""
        s = self.start if self.blend is None else self.blend.softmax(0) @ self.st.who.weight[1:]
        return s if self.own is None else s + self.own

    def forward(self, t, j):
        e = torch.full((len(j),), 2800., device=j.device)
        s = self.me + t.st(torch.zeros_like(j), t.year[j]) - t.st.who.weight[0]
        with precision():
            p, _ = self.net(t.P.planes(j), e, e, s)
        return p.float().masked_fill(t.P.mask(j), -torch.inf)

    def groups(self, lr, lr_vec, lr_mix, wd):
        g = [dict(params=[p for p in self.net.parameters() if p.requires_grad], lr=lr, weight_decay=wd)]
        g += [dict(params=[p], lr=r, weight_decay=0) for p, r in ((self.own, lr_vec), (self.blend, lr_mix)) if p is not None]
        return [x for x in g if x["params"]]

    def learned(self):
        return {k: p for k, p in self.named_parameters() if p.requires_grad}


def descend(m, t, train, steps, total, watch=None, seed=1, batch=256, every=20, patience=5):
    """AdamW on his moves. With `watch` (positions of held-back games) returns the best number of steps."""
    opt = torch.optim.AdamW(m.groups(5e-4, 2e-3, .05, .05))
    base, rng, order = [g["lr"] for g in opt.param_groups], np.random.default_rng(seed), []
    torch.manual_seed(seed)
    best, at, bad = np.inf, 0, 0
    if watch is not None:
        w = t.w[torch.as_tensor(watch, device="cuda")].cpu().numpy()
        best = -np.average(judge(lambda j: m(t, j), t, watch)[1], weights=w)            # zero steps is allowed: nothing learned
    for s in range(steps):
        if s % 20 == 0:
            wait_for_power()
        if len(order) < batch:
            order = np.concatenate([order, rng.permutation(train)]).astype(np.int64)
        j, order = torch.as_tensor(order[:batch], device="cuda"), order[batch:]
        for g, b in zip(opt.param_groups, base):
            g["lr"] = b * min(1, (s + 1) / 50) * max(.1, 1 - s / total)
        m.train()
        opt.zero_grad(set_to_none=True)
        w = t.w[j]
        ((F.cross_entropy(m(t, j), t.P.Y[j], reduction="none") * w).sum() / w.sum()).backward()
        torch.nn.utils.clip_grad_norm_([p for g in opt.param_groups for p in g["params"]], 1.)
        opt.step()
        if watch is not None and (s + 1) % every == 0:
            m.eval()
            v = -np.average(judge(lambda j: m(t, j), t, watch)[1], weights=t.w[torch.as_tensor(watch, device="cuda")].cpu().numpy())
            if v < best - 1e-5:
                best, at, bad = v, s + 1, 0
            else:
                bad += 1
                if bad >= patience:
                    break
    m.eval()
    return at


def hold_back(t: Task, share=8, seed=3):
    """One training game in eight is kept aside to decide when to stop."""
    g = t.P.game[t.train]
    u = np.random.default_rng(seed).permutation(np.unique(g))
    out = np.isin(g, u[: max(1, len(u) // share)])
    ix = t.train[out]
    return t.train[~out], ix[(t.P.ply[ix] >= 20) & (t.P.n_legal[ix] > 1)]


def learn(t, kw, passes=10, **extra):
    """Find the number of steps on held-back games, then start again and use all training games."""
    m = FewModel(t, **kw, **extra).cuda()
    if not m.learned():
        return m.eval(), 0
    rest, watch = hold_back(t)
    total = passes * len(t.train) // 256
    n = descend(m, t, rest, total, total, watch)
    if rank := kw.get("rank"):
        torch.manual_seed(rank)
    m = FewModel(t, **kw, **extra).cuda()
    descend(m, t, t.train, n, total)
    return m.eval(), n


def tal_start():
    """Tal's finished layer (his vector and merged adapters), as a frozen starting point."""
    z = torch.load(ROOT / "models/tal/tal.pt", map_location="cpu", weights_only=True)
    q = torch.load(ROOT / "models/tal/policy.pt", map_location="cpu", weights_only=True)
    net = PolicyNet()
    net.load_state_dict(z["net"])
    return net.eval().cuda().requires_grad_(False), q["trained"]["me"].cuda()


def masters_likelihood(t, ix):
    """(positions, named masters): log-probability of his move by each."""
    return np.stack([judge(generic(t, w), t, ix)[1] for w in range(1, len(t.st.names) + 1)], 1)


def near(player, out):
    P = Positions()
    t = Task(P, player + "@cv", *load_masters())
    L, b = masters_likelihood(t, t.val), judge(generic(t), t, t.val)
    g = np.unique(P.game[t.val], return_inverse=True)[1]
    r = sorted(((n, ci(L[:, i] - b[1], g)) for i, n in enumerate(t.st.names)), key=lambda a: -a[1][0])
    print(f"{len(t.val):,} positions of {g.max() + 1} games; gain in log-likelihood over the unnamed master")
    for n, d in r[:12] + r[-3:]:
        print(f"  {n:16s} {d[0]:+.4f} [{d[1]:+.4f}, {d[2]:+.4f}]")
    pd.DataFrame(L, columns=t.st.names).assign(pos=t.val).to_parquet(out / "near.parquet")


def policy(player, out, fold, only=None):
    P = Positions()
    t = Task(P, f"{player}@{fold}", *load_masters())
    tr = t.train[(P.ply[t.train] >= 20) & (P.n_legal[t.train] > 1)]
    N = pd.read_parquet(out / "near.parquet").set_index("pos")
    nearest = 1 + int(N.reindex(tr).dropna().mean().to_numpy().argmax())            # chosen on this fold's training games only
    tal, d, info = tal_start(), pd.DataFrame(dict(pos=t.val, game=P.game[t.val], w=t.w[torch.as_tensor(t.val, device="cuda")].cpu().numpy())), {}
    print(f"fold {fold}: {len(t.train):,} training positions, {len(t.val):,} to judge; nearest master: {t.st.names[nearest - 1]}", flush=True)
    for name, kw in VARIANTS.items():
        if only and name not in only:
            continue
        t0 = time.time()
        m, n = learn(t, kw, nearest=nearest, tal=tal)
        r = judge(lambda j: m(t, j), t, t.val)
        d["rank " + name], d["lp " + name] = r
        info[name] = dict(steps=n, nearest=t.st.names[nearest - 1])
        if m.blend is not None:
            q = m.blend.softmax(0).detach().cpu().numpy()
            info[name]["blend"] = {t.st.names[i]: round(float(q[i]), 3) for i in np.argsort(-q)[:8]}
        print(f"  {name:30s} first choice {100 * (r[0] == 0).mean():.2f} perplexity {np.exp(-r[1].mean()):.3f} after {n} steps [{time.time() - t0:.0f}s] {info[name].get('blend', '')}", flush=True)
        del m
        torch.cuda.empty_cache()
    if not only:
        d.to_parquet(out / f"policy_{fold}.parquet")
        (out / f"policy_{fold}.json").write_text(json.dumps(info, indent=1), "utf-8")


def paired(d, a, b):
    """a minus b: first choice in points, and log-likelihood, resampling games."""
    g = np.unique(d.game, return_inverse=True)[1]
    return ci(100. * ((d["rank " + a] == 0).astype(float) - (d["rank " + b] == 0)).to_numpy(), g), ci((d["lp " + a] - d["lp " + b]).to_numpy(), g)


def simplest(d, names):
    """Best by likelihood, then the first within one standard error of it (paired, resampling games)."""
    best = max(names, key=lambda n: d["lp " + n].mean())
    for n in names:
        if n == best:
            return n, best
        x, lo, hi = paired(d, n, best)[1]
        if x + (hi - lo) / 3.92 >= 0:
            return n, best


def choose(player, out):
    F_ = [out / f"policy_{k}.parquet" for k in range(FOLDS)]
    d = pd.concat([pd.read_parquet(f) for f in F_], ignore_index=True)
    names = list(VARIANTS)
    print(f"{len(d):,} positions of {d.game.nunique()} games, each judged by a model that did not see the game; compared with the unnamed master")
    for n in names:
        a, b = paired(d, n, names[0])
        print(f"  {n:30s} first choice {100 * (d['rank ' + n] == 0).mean():.2f} ({a[0]:+.2f} [{a[1]:+.2f}, {a[2]:+.2f}])  perplexity {np.exp(-d['lp ' + n].mean()):.3f}  log-likelihood {b[0]:+.4f} [{b[1]:+.4f}, {b[2]:+.4f}]")
    free, tal = [n for n in names if not n.startswith("Tal")], [n for n in names if n.startswith("Tal")]
    kept, best = simplest(d, free)
    tk, tb = simplest(d, tal)
    print(f"without Tal: best {best}; simplest within one standard error: {kept}\nfrom Tal: best {tb}; simplest within one standard error: {tk}")
    a, b = paired(d, tb, best)
    print(f"best from Tal over best without: {a[0]:+.2f} [{a[1]:+.2f}, {a[2]:+.2f}] pts, log-likelihood {b[0]:+.4f} [{b[1]:+.4f}, {b[2]:+.4f}]")
    if b[1] > 0:
        kept = tk
    print("kept:", kept)
    (out / "policy.json").write_text(json.dumps(dict(kept=kept, best=best, best_tal=tb), indent=1), "utf-8")


def kept_model(player, tag, P=None, st=None):
    """The kept variant trained for this fold (or on everything), saved after the first time."""
    out, f = where(player), where(player, tag) / "policy.pt"
    name = json.loads((out / "policy.json").read_text("utf-8"))["kept"]
    t = Task(P or Positions(), player + tag, *(st or load_masters()))
    N = pd.read_parquet(out / "near.parquet").set_index("pos")
    tr = t.train[(t.P.ply[t.train] >= 20) & (t.P.n_legal[t.train] > 1)]
    kw = VARIANTS[name] | dict(nearest=1 + int(N.reindex(tr).dropna().mean().to_numpy().argmax()), tal=tal_start() if VARIANTS[name].get("start") == "tal" else None)
    if f.exists():
        z = torch.load(f, map_location="cuda", weights_only=True)
        assert z["name"] == name, "trained for another variant"
        m = FewModel(t, **kw).cuda()
        with torch.no_grad():
            for k, p in m.learned().items():
                p.copy_(z["learned"][k])
        return t, m.eval()
    m, n = learn(t, VARIANTS[name], nearest=kw["nearest"], tal=kw["tal"])
    torch.save(dict(name=name, steps=n, learned={k: p.detach().cpu() for k, p in m.learned().items()}), f)
    return t, m


OTHERS = ("tal", "fischer", "kasparov", "carlsen")


def head(player, out, fold):
    t, m = kept_model(player, f"@{fold}")
    P, net, f, t0 = t.P, t.net, lambda j: m(t, j), time.time()
    H = {p: torch.load(ROOT / f"models/{p}/head.pt", weights_only=True, map_location="cuda") for p in OTHERS}
    base = judge(f, t, t.val)
    rest, _ = hold_back(t)
    ok = lambda ix: ix[(P.ply[ix] >= 8) & (P.n_legal[ix] > 1)]
    watch = np.setdiff1d(ok(t.train), rest)
    g = generic(t)
    ctr, cwa, mine = (look_ahead(Candidates(t, i, h, add).features(t, net), t, net) for i, h, add in ((ok(rest), g, True), (watch, g, False), (t.val, f, False)))
    own = fit(ctr, t.w[ctr.t], cwa, t.w[cwa.t])
    more = fit(ctr, t.w[ctr.t], cwa, t.w[cwa.t], lr=2e-4, start=H["tal"])
    cpu = lambda h: {k: v.detach().cpu() for k, v in h.state_dict().items()}
    S = {"mean of the other four": [H[p] for p in OTHERS], "mean of three, without Tal": [H[p] for p in OTHERS[1:]], "Tal's": H["tal"], "his own": cpu(own),
         "Tal's, trained on": cpu(more), "his own + the other four": [cpu(own)] * 4 + [H[p] for p in OTHERS]}
    d = pd.DataFrame({"pos": t.val, "game": P.game[t.val], "rank none": base[0], "lp none": base[1]})
    for n, w in S.items():
        with torch.inference_mode():
            u = load_head(w).cuda()(mine.g.float(), mine.v).masked_fill(~mine.ok, 0)
        u = u - u.sum(1, keepdim=True) / mine.ok.sum(1, keepdim=True)
        for s in STRENGTHS:
            rk, q, inside = rerank(mine, u, s)
            d[f"rank {n} x{s}"], d[f"lp {n} x{s}"] = np.where(inside, rk, np.maximum(base[0], K)), np.where(inside, q, base[1])
        print(f"  {n:28s} " + "  ".join(f"x{s} {100 * (d[f'rank {n} x{s}'] == 0).mean():.2f}/{np.exp(-d[f'lp {n} x{s}'].mean()):.3f}" for s in STRENGTHS), flush=True)
    torch.save(S, where(player, f"@{fold}") / "heads.pt")
    d.to_parquet(out / f"head_{fold}.parquet")
    print(f"fold {fold} done [{time.time() - t0:.0f}s]", flush=True)


def choose_head(player, out):
    d = pd.concat([pd.read_parquet(out / f"head_{k}.parquet") for k in range(FOLDS)], ignore_index=True)
    # Simplest first: borrowed and averaged (without Tal before with him), then learned ones. Tal's own come last, by rule 3.
    order = ["mean of three, without Tal", "mean of the other four", "his own", "his own + the other four", "Tal's", "Tal's, trained on"]
    top = {n: max((f"{n} x{s}" for s in STRENGTHS), key=lambda c: d["lp " + c].mean()) for n in order}
    print(f"{len(d):,} positions of {d.game.nunique()} games; compared with no preference head")
    for n in order:
        a, b = paired(d, top[n], "none")
        print(f"  {top[n]:36s} first choice {100 * (d['rank ' + top[n]] == 0).mean():.2f} ({a[0]:+.2f} [{a[1]:+.2f}, {a[2]:+.2f}])  log-likelihood {b[0]:+.4f} [{b[1]:+.4f}, {b[2]:+.4f}]")
    free = order[:4]
    kept, best = simplest(d, [top[n] for n in free])
    a, b = paired(d, best, top["mean of the other four"])
    print(f"best without Tal's: {best}; over the mean of the other four {b[0]:+.4f} [{b[1]:+.4f}, {b[2]:+.4f}]")
    t = max((top[n] for n in order[4:]), key=lambda c: d["lp " + c].mean())
    if paired(d, t, best)[1][1] > 0:
        kept = t
    print("kept:", kept)
    (out / "value.json").write_text(json.dumps(dict(kept=kept.rsplit(" x", 1)[0], strength=float(kept.rsplit(" x", 1)[1]), best=best), indent=1), "utf-8")


def pack(player, out, fold):
    """One engine file per fold, and one trained on everything but the test games."""
    tag = f"@{fold}"
    t, m = kept_model(player, tag)
    kept, d = json.loads((out / "value.json").read_text("utf-8")), where(player, tag)
    if fold == "all":
        P, net = t.P, t.net
        if "his own" in kept["kept"] or "trained on" in kept["kept"]:
            rest, _ = hold_back(t)
            ok, g = lambda ix: ix[(P.ply[ix] >= 8) & (P.n_legal[ix] > 1)], generic(t)
            ctr, cwa = (look_ahead(Candidates(t, i, g, add).features(t, net), t, net) for i, add in ((ok(rest), True), (np.setdiff1d(ok(t.train), rest), False)))
            tal = torch.load(ROOT / "models/tal/head.pt", weights_only=True, map_location="cuda")
            h = fit(ctr, t.w[ctr.t], cwa, t.w[cwa.t], **(dict(lr=2e-4, start=tal) if "trained on" in kept["kept"] else {}))
            w = {k: v.detach().cpu() for k, v in h.state_dict().items()}
            if "other four" in kept["kept"]:
                w = [w] * 4 + [torch.load(ROOT / f"models/{p}/head.pt", weights_only=True, map_location="cpu") for p in OTHERS]
        else:
            w = torch.load(where(player, "@0") / "heads.pt", weights_only=True, map_location="cpu")[kept["kept"]]          # the same for every fold
    else:
        w = torch.load(d / "heads.pt", weights_only=True, map_location="cpu")[kept["kept"]]
    torch.save(w, d / "head.pt")
    s = dict(temperature=1., master_temperature=1., depth=2, value_strength=kept["strength"])
    z = build(player + tag, m, t.net, t.st, s)
    if fold == "all":
        J = [json.loads((where(player, f"@{k}") / "book.json").read_text("utf-8"))["logp"] for k in range(FOLDS)]
        k = max(J[0], key=lambda k: np.mean([j[k] for j in J]))
        from .book import save
        f = f"models/{player}/book_train.json"
        print("book:", save(player + tag, ("train",), ROOT / f), "k =", k)
        for e in ("head.pt", "policy.pt"):
            shutil.copy(d / e, where(player) / e)
        z = build(player, m, t.net, t.st, s | dict(book=f, book_k=float(k), seen=["train", "val"]))
    else:
        fit_book.main(player + tag, Brain(z, book=False))


def join(player, out):
    """Put the folds' positions, judged moves and looks together, in the order of the whole sample."""
    cv, X = where(player, "@cv"), []
    for k in range(FOLDS):
        d = where(player, f"@{k}")
        x, m = pd.read_parquet(d / "judged_positions_val.parquet"), pd.read_parquet(d / "judged_moves_val.parquet")
        L = {q: pd.concat([pd.read_parquet(f) for f in d.glob(f"looks_{q}_*.parquet")]) for q in ("try", "val") if list(d.glob(f"looks_{q}_*.parquet"))}
        X.append((x, m, L))
    x = pd.concat([a[0] for a in X], keys=range(FOLDS), names=["fold", "i"]).reset_index().sort_values(["game_id", "ply"]).reset_index(drop=True)
    new = {(f, i): n for n, (f, i) in enumerate(zip(x.fold, x.i))}
    to = lambda k, i: np.array([new[k, a] for a in i], dtype=np.int64)
    m = pd.concat([a[1].assign(i=to(k, a[1].i)) for k, a in enumerate(X)]).sort_values("i", kind="stable").reset_index(drop=True)
    x.drop(columns=["fold", "i"]).to_parquet(cv / "judged_positions_val.parquet"), m.to_parquet(cv / "judged_moves_val.parquet")
    for q in ("try", "val"):
        if all(q in a[2] for a in X):
            pd.concat([a[2][q].assign(i=to(k, a[2][q].i)) for k, a in enumerate(X)]).to_parquet(cv / f"looks_{q}_0.parquet")
    shutil.copy(where(player) / f"{player}.pt", cv / f"{player}@cv.pt")
    print(f"{len(x):,} positions of {x.game_id.nunique()} games, {len(m):,} judged moves")


def finish(player, out):
    """The settings fitted on all folds together go into the engine that was trained on all of them."""
    shutil.copy(where(player, "@cv") / f"{player}@cv.pt", out / f"{player}.pt")
    shutil.copy(where(player, "@cv") / "settings.json", out / "settings.json")
    print((out / "settings.json").read_text("utf-8"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("player", choices=list(players()))
    ap.add_argument("stage", choices=["near", "policy", "choose", "head", "choose-head", "pack", "join", "finish"])
    ap.add_argument("--fold")
    a = ap.parse_args()
    torch.set_float32_matmul_precision("high")
    if a.stage not in ("choose", "choose-head", "join", "finish"):
        wait_for_power()
        torch.cuda.set_per_process_memory_fraction(.8)
    o = where(a.player)
    {"near": lambda: near(a.player, o), "policy": lambda: policy(a.player, o, a.fold), "choose": lambda: choose(a.player, o), "head": lambda: head(a.player, o, a.fold),
     "choose-head": lambda: choose_head(a.player, o), "pack": lambda: pack(a.player, o, a.fold), "join": lambda: join(a.player, o), "finish": lambda: finish(a.player, o)}[a.stage]()
