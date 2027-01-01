"""Are two players' finished engines really different players? Made for Nezhmetdinov against Tal.

  python -m styleengine.distinct nezhmetdinov tal moves --split test
  python -m styleengine.distinct nezhmetdinov tal games

moves: both complete engines (calculation included, no book) read both players' unseen games. Each should expect
       its own player's moves better. "own-ness" adds both advantages, so a generally better engine gains nothing.
games: a judge that has only seen the real games of the two decides whose the engines' games look like.
"""
from __future__ import annotations

import argparse
import json

import chess
import numpy as np
import pandas as pd
import torch

from .brain import Brain
from .classifier import honest_scores, model, set_power, table
from .evaluate import wait_for_power
from .movematch import ci
from .names import ROOT, typical_year
from .personality import masters_spec
from .policy import softmax
from .posdata import SPLITS, Positions
from .tune_masters import scored


def sample(P, sel, n, seed=0):
    """Whole games until there are about n positions."""
    a = scored(P, sel)
    g = np.random.default_rng(seed).permutation(np.unique(P.game[a]))
    c = pd.Series(P.game[a]).value_counts()[g].cumsum()
    return a[np.isin(P.game[a], g[: int((c < n).sum()) + 1])]


def moves(A, B, split, n=1500, batch=100):
    P = Positions("cpu")
    ix = {p: sample(P, (P.who == p) & (P.split == SPLITS[split]), n) for p in (A, B)}
    mv = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["game_id", "moves"]).set_index("game_id").moves
    gid, game, ply = P.games.game_id.to_numpy(), P.game, P.ply
    d = pd.concat([pd.DataFrame(dict(who=p, game=game[i], ply=ply[i])) for p, i in ix.items()], ignore_index=True)
    boards, real = [], []
    for r in d.itertuples():
        u, b = mv[gid[r.game]].split(), chess.Board()
        for m in u[: r.ply]:
            b.push_uci(m)
        boards.append(b), real.append(chess.Move.from_uci(u[r.ply]))
    z = {p: torch.load(ROOT / f"models/{p}/{p}.pt", map_location="cpu", weights_only=True) for p in (A, B)}
    E = {p: Brain(z[p], book=False) for p in (A, B)} | {f"master as {p}": Brain(masters_spec(typical_year(p), z[p])) for p in (A, B)}
    X = {}
    for name, e in E.items():
        L = []
        for i in range(0, len(boards), batch):
            wait_for_power()
            L += e.logits(boards[i:i + batch])[0]
        X[name] = [softmax(l, e.temperature) for _, l in L]
        l = [v - np.logaddexp.reduce(v) for _, v in L]
        at = [m.index(r) for (m, _), r in zip(L, real)]
        d["lp " + name], d["rank " + name] = [v[k] for v, k in zip(l, at)], [int((v > v[k]).sum()) for v, k in zip(l, at)]
        d["top " + name] = [int(np.argmax(v)) for v in l]
        print(f"  {name} done", flush=True)
    out, g = {}, np.unique(d.game, return_inverse=True)[1]
    c = lambda v, s=slice(None): ci(np.asarray(v, float)[s], np.unique(g[s], return_inverse=True)[1])
    f = lambda t: f"{t[0]:+.4f} [{t[1]:+.4f}, {t[2]:+.4f}]"
    ll, hit = d["lp " + A] - d["lp " + B], 100. * ((d["rank " + A] == 0).astype(float) - (d["rank " + B] == 0))
    for p in (A, B):
        s = (d.who == p).to_numpy()
        out[f"on {p}"] = dict(positions=int(s.sum()), games=int(d.game[s].nunique()), ll=c(ll, s), top1=c(hit, s), first={k: 100 * float((d["rank " + k][s] == 0).mean()) for k in E},
                              perplexity={k: float(np.exp(-d["lp " + k][s].mean())) for k in E})
        q = out[f"on {p}"]
        print(f"{p}'s own moves: {q['positions']:,} in {q['games']} games. First choice: " + ", ".join(f"{k} {v:.1f}%" for k, v in q["first"].items())
              + f"\n   {A} engine over {B} engine: {q['top1'][0]:+.2f} [{q['top1'][1]:+.2f}, {q['top1'][2]:+.2f}] points, log-likelihood {f(q['ll'])}")
    sign = np.where(d.who == A, 1, -1)
    w = np.where(d.who == A, len(d) / (2 * (d.who == A).sum()), len(d) / (2 * (d.who == B).sum())) * 2
    out["own-ness"] = dict(ll=c(ll * sign * w), top1=c(hit * sign * w))
    print(f"own-ness, both advantages added: {out['own-ness']['top1'][0]:+.2f} [{out['own-ness']['top1'][1]:+.2f}, {out['own-ness']['top1'][2]:+.2f}] points, log-likelihood {f(out['own-ness']['ll'])}")
    s = pd.DataFrame(dict(game=d.game, who=d.who, v=ll)).groupby(["who", "game"]).v.sum()
    out["games given to the right one"] = {p: 100 * float(((s[p] > 0) == (p == A)).mean()) for p in (A, B)}
    print("games given to the right engine:", {k: f"{v:.0f}%" for k, v in out["games given to the right one"].items()})
    for a, b in ((A, B), ("master as " + A, "master as " + B)):
        same = 100 * float((d["top " + a] == d["top " + b]).mean())
        tv = 100 * float(np.mean([np.abs(x - y).sum() / 2 for x, y in zip(X[a], X[b])]))
        out[f"{a} v {b}"] = dict(same_first=same, distance=tv)
        print(f"{a} v {b}: same first choice in {same:.1f}% of positions; would play differently in {tv:.1f}% of moves")
    (ROOT / f"reports/{A}_v_{B}_{split}.json").write_text(json.dumps(out, indent=1, default=float), "utf-8")


def games(A, B):
    from .gate import features
    real = pd.read_parquet(ROOT / "data/processed/features.parquet")
    R = {p: real[(real.group == f"player:{p}") & (real.tier == 0) & (real.ev_games == 1) & (real.own_moves >= 20)] for p in (A, B)}
    x = pd.concat(R.values())
    y = (x.group == f"player:{A}").to_numpy().astype(int)
    s, m = honest_scores(table(x), y, x.game_id), model().fit(table(x), y)
    S = {f"real {A}": s[y == 1], f"real {B}": s[y == 0]}
    for p in (A, B):
        F = features(p)
        for who in (p, "master"):
            q = F[(F.who == who) & (F.own_moves >= 20)]
            S[f"{p} engine" if who == p else f"master engine of {p}'s test"] = m.decision_function(table(q))
    r, out = np.random.default_rng(0), {}
    print(f"judge trained on real games only: above zero looks more like {A}, below more like {B}")
    for k, v in S.items():
        b = np.percentile(r.choice(v, (4000, len(v))).mean(1), [2.5, 97.5])
        out[k] = [float(v.mean()), *map(float, b)]
        print(f"  {k:36s}{v.mean():+.3f} [{b[0]:+.3f}, {b[1]:+.3f}]  ({len(v)} games)")
    pairs = ((f"real {A}", f"real {B}"), (f"{A} engine", f"{B} engine"), (f"{A} engine", f"real {B}"))
    for a, b in pairs:
        out[f"{a} > {b}"] = {n: set_power(S[a], S[b], n) for n in (1, 20, 100)}
        print(f"  {a} ranked above {b}: " + ", ".join(f"{n} game{'s' * (n > 1)} {100 * v:.0f}%" for n, v in out[f"{a} > {b}"].items()))
    (ROOT / f"reports/{A}_v_{B}_games.json").write_text(json.dumps(out, indent=1, default=float), "utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("a"), ap.add_argument("b")
    ap.add_argument("stage", choices=["moves", "games"])
    ap.add_argument("--split", default="test", choices=["val", "test"])
    ap.add_argument("--n", type=int, default=1500)
    a = ap.parse_args()
    moves(a.a, a.b, a.split, a.n) if a.stage == "moves" else games(a.a, a.b)
