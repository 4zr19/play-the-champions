"""How deep should he calculate, and how much should it count? Judged on his real moves and his real error rate.

  python -m styleengine.fit_calculation tal look --part 0 --parts 3
  python -m styleengine.fit_calculation tal fit
"""
from __future__ import annotations

import argparse
import time

import chess
import numpy as np
import pandas as pd
import torch

from .brain import Brain, history
from .calculate import Net, Tree, best, calculate
from .calibrate import distribution, judge, positions, summary
from .evaluate import wait_for_power
from .movematch import ci
from .names import ROOT
from .value import K

AT = (4, 8, 16, 32, 64, 128, 256, 512)


def boards(x, mv=None):
    if mv is None:
        mv = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["game_id", "moves"]).set_index("game_id").moves
    out = []
    for r in x.itertuples():
        b = chess.Board()
        for u in mv[r.game_id].split()[: r.ply]:
            b.push_uci(u)
        out.append(b)
    return out


def look(player, part, parts, looks, n=None, focus=None, learned=.5, calculated=16.):
    """Without focus every candidate gets `looks` looks, so that all settings can be compared. With focus = (keep, deep)
    only the best few by these weights go deeper, exactly as the engine does it."""
    torch.cuda.set_per_process_memory_fraction(.72 / parts)     # all parts together must fit: spilling into normal memory is many times slower
    d = ROOT / "models" / player
    x = pd.read_parquet(d / "judged_positions_val.parquet")
    ids = np.arange(0, len(x), max(1, len(x) // n) if n else 1)[part::parts]
    x = x.loc[ids]
    B = boards(x, positions(player)[1] if "@own" in player else None)
    br = Brain(ROOT / f"models/{player}/{player}.pt", book=False)
    br.looks = 0                                            # an engine that already calculates: here only his policy and preferences, the looks come below
    some = lambda: [y for a in range(0, len(B), 100) for y in br.logits(B[a:a + 100])[0]]
    full = some()
    br.strength = 0
    plain = some()
    torch.cuda.empty_cache()
    net, rows, t0 = Net(br.base, br.styles["opponent Prime"], judge=br.judge if br.share else None, share=br.share), [], time.time()
    trees = []
    for i, b, (mv, l), (_, f) in zip(ids, B, plain, full):
        h, l0, f0 = history(b), l - np.logaddexp.reduce(l), f - np.logaddexp.reduce(f)
        top = set(np.argsort(-l)[:K])
        for j, m in enumerate(mv):
            rows.append(dict(i=i, move=m.uci(), lp=l0[j], full=f0[j]))
            if j in top:
                rows[-1]["tree"] = len(trees)
                trees.append(Tree(b, m, h))
    r, step = pd.DataFrame(rows), 1024 if looks > 128 or focus else 3000
    c, Q = r[r.tree.notna()], {}
    group, prior = c.i.to_numpy(), (c.lp + learned * (c.full - c.lp)).to_numpy()
    a = 0
    while a < len(trees):
        wait_for_power()
        e = min(a + step, len(trees))
        while e < len(trees) and group[e] == group[e - 1]:              # keep all candidates of a position together
            e += 1
        for k, q in calculate(trees[a:e], net, looks, at=[t for t in AT if t <= looks]).items():
            Q.setdefault(k, []).append(q)
        if focus:
            k, deep = best(group[a:e], prior[a:e] + calculated * q, focus[0]), np.full(e - a, np.nan)
            deep[k] = calculate([trees[a + i] for i in k], net, focus[1] - looks)[focus[1] - looks]
            Q.setdefault(focus[1], []).append(deep)
        trees[a:e] = [None] * (e - a)
        a = e
        print(f"  {a:,}/{len(trees):,} trees, {time.time() - t0:.0f}s", flush=True)
    has = r.tree.notna()
    for k, q in Q.items():
        r.loc[has, f"q{k}"] = np.concatenate(q)[r.tree[has].astype(int)]
    r.to_parquet(d / f"looks_{'try' if n else 'val'}_{part}.parquet")


def result(r, a, b, col):
    """The calculated result of every candidate. col: "q64" (all alike), or (base, keep, deep): all get `base` looks, then the best `keep` go on to `deep`."""
    c = r[r.tree.notna()]
    if isinstance(col, str):
        return c[col].to_numpy()
    base, keep, deep = col
    q = c[f"q{base}"]
    rank = (c.lp + a * c.u + b * q).groupby(c.i.to_numpy()).rank(ascending=False, method="first")
    out = np.where(rank <= keep, c[f"q{deep}"], q)
    assert np.isfinite(out).all(), "these weights pick moves that were not looked at deeply: run look again with them"
    return out


def combine(r, a, b, col):
    """log-policy + a * learned preference + b * calculated result, candidates keeping their joint share."""
    h = r.tree.notna().to_numpy()
    c = r[h]
    g = c.i.to_numpy()
    lse = lambda v: np.log(pd.Series(np.exp(v)).groupby(g).transform("sum").to_numpy())
    q = result(r, a, b, col)
    q = q - pd.Series(q).groupby(g).transform("mean").to_numpy()
    s = c.lp.to_numpy() + a * c.u.to_numpy() + b * q
    out = r.lp.to_numpy().copy()
    out[h] = s - lse(s) + lse(c.lp.to_numpy())
    return out


def nodes(col):
    return K * int(col[1:]) if isinstance(col, str) else K * col[0] + col[1] * (col[2] - col[0])


FOCUS = [(32, 3, 128), (32, 2, 256), (64, 3, 128), (64, 2, 256), (64, 3, 256), (64, 2, 512), (64, 3, 512), (128, 3, 512)]


def load(player, kind="val"):
    d = ROOT / "models" / player
    x, m = pd.read_parquet(d / "judged_positions_val.parquet"), pd.read_parquet(d / "judged_moves_val.parquet")
    r = pd.concat([pd.read_parquet(f) for f in d.glob(f"looks_{kind}_*.parquet")]).sort_values(["i", "move"]).reset_index(drop=True)
    some = np.sort(r.i.unique())                            # a sample covers only part of the positions
    new = pd.Series(np.arange(len(some)), index=some)
    x, m = x.loc[some].reset_index(drop=True), m[m.i.isin(some)].assign(i=lambda y: y.i.map(new)).reset_index(drop=True)
    r["i"] = r.i.map(new)
    r["u"] = r.full - r.lp                                  # what the two-ply learned preference adds
    r["hit"] = r.move == r.i.map(x.played)
    return x, m, r


def fit(player, kind="val", A=(0, .5, 1), W=(4, 8, 12, 16, 24)):
    x, m, r = load(player, kind)
    game = np.unique(x.game_id, return_inverse=True)[1]
    key = m.merge(r.reset_index()[["i", "move", "index"]], on=["i", "move"], how="left")["index"].to_numpy()

    def rate(l, T=(.01, .4, 1.)):
        y = m.assign(logit=l[key])
        top = pd.Series(l).groupby(r.i.to_numpy()).transform("max").to_numpy() == l
        lp = l[r.hit.to_numpy()]
        return lp, top[r.hit.to_numpy()], {t: summary(x, y, distribution(x, y, t)) for t in T}

    base = rate(r.full.to_numpy())
    f = lambda e: " | ".join(f"T={t:g} loss {v['loss'].mean():.2f} blunders {v['blunders'].mean():.2f}" for t, v in e.items())
    c = lambda v: "{:.2f} [{:.2f}, {:.2f}]".format(*ci(np.asarray(v, float), game))
    print(f"{len(x):,} positions, {game.max() + 1} games. real: loss {c(100 * x.loss)} blunders {c(100. * (x.loss >= .2))}")
    print(f"{'two plies, no calculation':44s} first choice {100 * base[1].mean():.2f} perplexity {np.exp(-base[0].mean()):.3f} {f(base[2])}")
    res, have = [], {int(q[1:]) for q in r if q[0] == "q"}
    for col in sorted([f"q{t}" for t in have if t >= 16] + [t for t in FOCUS if {t[0], t[2]} <= have], key=nodes):
        for a in A:
            for b in W:
                z = rate(combine(r, a, b, col))
                res.append((-z[0].mean(), col, a, b, z))
        s = min((q for q in res if q[1] == col), key=lambda q: q[0])
        dt, dl = ci(100. * (s[4][1].astype(float) - base[1]), game), ci(s[4][0] - base[0], game)
        print(f"{nodes(col):>5} nodes {str(col):14s} learned x{s[2]}, calc. x{s[3]:<3} first choice {100 * s[4][1].mean():.2f} ({dt[0]:+.2f} [{dt[1]:+.2f}, {dt[2]:+.2f}]) perplexity {np.exp(s[0]):.3f} ({dl[0]:+.4f} [{dl[1]:+.4f}, {dl[2]:+.4f}]) {f(s[4][2])}", flush=True)
    return r, res


def settle(player, col, a, b, workers):
    """Adopt these settings and have Stockfish judge the moves that have become likely."""
    d = ROOT / "models" / player
    x = pd.read_parquet(d / "judged_positions_val.parquet")
    r = pd.concat([pd.read_parquet(f) for f in d.glob("looks_val_*.parquet")]).sort_values("i", kind="stable").reset_index(drop=True)
    r["u"] = r.full - r.lp
    r["l"] = combine(r, a, b, col)
    z = torch.load(d / f"{player}.pt", map_location="cpu", weights_only=True)
    z |= dict(looks=int(col[1:]), focus=None) if isinstance(col, str) else dict(looks=col[0], focus=(col[1], col[2]))
    z |= dict(calculation=float(b), value_strength=float(a))
    torch.save(z, d / f"{player}.pt")
    judge(player, None, workers=workers, given=[([chess.Move.from_uci(u) for u in g.move], g.l.to_numpy()) for _, g in r.groupby("i")])
    y = pd.read_parquet(d / "judged_positions_val.parquet")
    assert (y.played == x.played).all() and (y.game_id == x.game_id).all()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("player")
    ap.add_argument("stage", choices=["look", "fit", "settle"])
    ap.add_argument("--part", type=int, default=0)
    ap.add_argument("--parts", type=int, default=3)
    ap.add_argument("--looks", type=int, default=64)
    ap.add_argument("--n", type=int, help="look: only about this many positions, saved apart, to choose the depth")
    ap.add_argument("--focus", type=int, nargs=2, metavar=("KEEP", "DEEP"), help="look, settle: the best KEEP candidates get DEEP looks")
    ap.add_argument("--learned", type=float, default=.5)
    ap.add_argument("--calculated", type=float, default=16.)
    a = ap.parse_args()
    wait_for_power()
    {"look": lambda: look(a.player, a.part, a.parts, a.looks, a.n, a.focus, a.learned, a.calculated), "fit": lambda: fit(a.player, "try" if a.n else "val"), "settle": lambda: settle(a.player, (a.looks, *a.focus) if a.focus else f"q{a.looks}", a.learned, a.calculated, 8)}[a.stage]()
