"""Temperature and blunder guard: make the engine err as often, and as badly, as the player did.

On the player's own held-out positions, every move the policy might play is judged by
Stockfish exactly as his real move was. From that the error distribution at any
temperature follows without sampling noise.

  python -m styleengine.calibrate tal judge     (Stockfish, resumable)
  python -m styleengine.calibrate tal fit
"""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from queue import Queue

import chess
import chess.engine
import numpy as np
import pandas as pd

from .evaluate import OUT as EVALS, full_speed, wait_for_power
from .extract import cfg
from .folds import base, fold_of, roles
from .guard import BINS
from .names import ROOT
from .movematch import ci

FLOOR = 0.004            # moves less likely than this at temperature 1 are pooled as "never checked"


def positions(player, split="val", n=3000, seed=0):
    """Held-out positions of his serious games that have Stockfish results, with the loss of the move he played."""
    from .features import losses
    fold = player.split("@")[1] if "@" in player else ""
    if fold.startswith("own"):
        return own_positions(base(player), n, seed)
    if fold.isdigit():                                      # the fold's share of the same sample, so that the folds can be put together again
        x, mv = positions(base(player) + "@cv", split, n, seed)
        return x[x.game_id.map(fold_of(player)) == int(fold)].reset_index(drop=True), mv
    pg = pd.read_parquet(ROOT / "data/processed/player_games.parquet").drop(columns="moves")
    g = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["game_id", "moves"])
    d = pg[(pg.player == base(player)) & (pg.game_id.map(roles(player)) == split)].merge(g, on="game_id").set_index("game_id")
    ev = pd.concat([pd.read_parquet(f, filters=[("game_id", "in", list(d.index))]) for f in EVALS.glob("*.parquet")])
    rows = []
    for gid, e in ev.sort_values("ply").groupby("game_id"):
        r = d.loc[gid]
        mv, e = r.moves.split(), e.to_dict("records")
        L = losses(mv, e)
        for t in range(20, len(mv)):
            if (t % 2 == 0) == (r.colour == "white") and L[t] is not None and e[t].get("e2") == e[t].get("e2") and e[t].get("e2") is not None:
                rows.append(dict(game_id=gid, ply=t, before=e[t]["e1"], gap=e[t]["e1"] - e[t]["e2"], best=e[t]["m1"], played=mv[t], loss=L[t], in_era=r.in_era))
    x = pd.DataFrame(rows)
    return (x if len(x) <= n else x.sample(n, random_state=seed)).sort_values(["game_id", "ply"]).reset_index(drop=True), d.moves


def own_positions(player, n, seed=0):
    """`<player>@own`: positions from the finished engine's own full games (gate.py), "played" being its move. There it errs more than on positions
    from his real games, so a setting that should cure this must be measured here as well."""
    from .features import losses
    d = ROOT / "data/processed/gate" / player
    g = pd.concat([pd.read_parquet(f) for f in d.glob(f"games_{player}_*.parquet")]).assign(game_id=lambda y: y.who + "-" + y.i.astype(str)).set_index("game_id")
    ev = pd.concat([pd.read_parquet(f) for f in d.glob("ev-*.parquet")])
    rows = []
    for gid, e in ev[ev.game_id.isin(g.index)].sort_values("ply").groupby("game_id"):
        mv, e = g.moves[gid].split(), e.to_dict("records")
        L = losses(mv, e)
        for t in range(20, len(mv)):
            if (t % 2 == 0) == g.a_white[gid] and L[t] is not None and pd.notna(e[t].get("e2")):
                rows.append(dict(game_id=gid, ply=t, before=e[t]["e1"], gap=e[t]["e1"] - e[t]["e2"], best=e[t]["m1"], played=mv[t], loss=L[t], in_era=True))
    x = pd.DataFrame(rows)
    return (x if len(x) <= n else x.sample(n, random_state=seed)).sort_values(["game_id", "ply"]).reset_index(drop=True), g.moves


def judge(player, brain, split="val", n=3000, workers=8, tag="", given=None):
    """given: logits already worked out for these positions, instead of asking the brain."""
    x, moves = positions(player, split, n)
    boards = []
    for r in x.itertuples():
        b = chess.Board()
        for u in moves[r.game_id].split()[: r.ply]:
            b.push_uci(u)
        boards.append(b)
    L = given or brain.logits(boards)[0]
    c = cfg()
    jobs, rows = [], []
    for i, (r, b, (mv, l)) in enumerate(zip(x.itertuples(), boards, L)):
        p = np.exp(l - np.logaddexp.reduce(l))
        for m, lg, q in zip(mv, l - np.logaddexp.reduce(l), p):
            u = m.uci()
            if u == r.played or u == r.best or q >= FLOOR:           # at temperature 1, so nothing likelier is missed at lower ones
                known = r.loss if u == r.played else 0. if u == r.best else None
                rows.append(dict(i=i, move=u, logit=lg, loss=known))
                if known is None:
                    jobs.append((len(rows) - 1, b, m, r.before))
    print(f"{len(x):,} positions, {len(jobs):,} moves to judge", flush=True)
    if brain and brain.dev.type == "cuda":
        import torch
        torch.cuda.empty_cache()                        # leave the graphics card to others while Stockfish works
    save = ROOT / "models" / player / f"judged_{split}{tag}.part"          # so that a stopped run can go on
    old = dict(json.loads(l) for l in save.read_text().splitlines()) if save.exists() else {}
    key = lambda k: f"{x.game_id[rows[k]['i']]} {x.ply[rows[k]['i']]} {rows[k]['move']}"
    for a in jobs:
        rows[a[0]]["loss"] = old.get(key(a[0]))
    jobs = [a for a in jobs if rows[a[0]]["loss"] is None]
    log = open(save, "a", buffering=1)
    print(f"{len(jobs):,} still to do", flush=True)
    pool = Queue()
    for _ in range(workers):
        e = chess.engine.SimpleEngine.popen_uci(str(ROOT / c["stockfish"]["path"]), timeout=60)
        full_speed(e.transport.get_pid())
        e.configure({"Threads": 1, "Hash": c["stockfish"]["hash_mb"], "UCI_ShowWDL": True})
        pool.put(e)
    done = [0]

    def one(group):                     # all moves of one position on one engine; "game=1" keeps its memory, as when his real games were judged
        e = pool.get()
        try:
            for k, b, m, before in group:
                wait_for_power()
                b = b.copy(stack=False)
                b.push(m)
                if b.is_checkmate():
                    s = 0.
                elif b.is_stalemate() or b.is_insufficient_material():
                    s = .5
                else:
                    s = e.analyse(b, chess.engine.Limit(nodes=c["stockfish"]["nodes"]), multipv=c["stockfish"]["multipv"], game=1)[0]["wdl"].pov(b.turn).expectation()
                rows[k]["loss"] = max(0., before - (1 - s))
                log.write(json.dumps([key(k), rows[k]["loss"]]) + "\n")
                done[0] += 1
                if done[0] % 1000 == 0:
                    print(f"  {done[0]:,}", flush=True)
        finally:
            pool.put(e)

    groups = {}
    for a in jobs:
        groups.setdefault(rows[a[0]]["i"], []).append(a)
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, groups.values()))
    while not pool.empty():
        pool.get().close()
    log.close()
    o = ROOT / "models" / player
    x.to_parquet(o / f"judged_positions_{split}{tag}.parquet")
    pd.DataFrame(rows).to_parquet(o / f"judged_moves_{split}{tag}.parquet")


def distribution(x, m, T):
    """Per position: probability of each move at temperature T (over the judged moves)."""
    z = m.logit.to_numpy() / T
    top = pd.Series(z).groupby(m.i.to_numpy()).transform("max").to_numpy()
    e = np.exp(z - top)
    return e / pd.Series(e).groupby(m.i.to_numpy()).transform("sum").to_numpy()


def summary(x, m, p):
    f = lambda v: np.bincount(m.i, p * v, minlength=len(x))
    l = m.loss.to_numpy()
    return dict(loss=100 * f(l), mistakes=100 * f(l >= .1), blunders=100 * f(l >= .2), huge=100 * f(l >= .35))


def fit(player, split="val", tag="", temps=(.3, .4, .5, .6, .7, .8, .9, 1.)):
    o = ROOT / "models" / player
    x, m = pd.read_parquet(o / f"judged_positions_{split}{tag}.parquet"), pd.read_parquet(o / f"judged_moves_{split}{tag}.parquet")
    g = np.unique(x.game_id, return_inverse=True)[1]
    real = dict(loss=100 * x.loss, mistakes=100. * (x.loss >= .1), blunders=100. * (x.loss >= .2), huge=100. * (x.loss >= .35))
    fmt = lambda d: "  ".join(f"{k} {ci(np.asarray(v, float), g)[0]:.2f} [{ci(np.asarray(v, float), g)[1]:.2f}, {ci(np.asarray(v, float), g)[2]:.2f}]" for k, v in d.items())
    print(f"real player          {fmt(real)}")
    out = {}
    for T in temps:
        s = summary(x, m, distribution(x, m, T))
        out[T] = {k: float(v.mean()) for k, v in s.items()}
        match = np.bincount(m.i, distribution(x, m, T) * (m.move.to_numpy() == x.played.to_numpy()[m.i]), minlength=len(x)).mean()
        print(f"engine, T={T:<4}        " + "  ".join(f"{k} {v:.2f}" for k, v in out[T].items()) + f"  plays his move {100 * match:.1f}%")
    return x, m, real, out


def guard_table(x, m, T, prob=.25, nodes=20000):
    """Acceptance per loss bin for unlikely moves, so that their rate does not exceed the player's own."""
    p = distribution(x, m, T)
    own = pd.Series(p, index=pd.MultiIndex.from_arrays([m.i, m.move]))
    pl = own.reindex(pd.MultiIndex.from_arrays([x.index, x.played])).fillna(0).to_numpy()
    low, b = p < prob, np.searchsorted(BINS, m.loss, "right") - 1
    eng = np.bincount(b[low], p[low], minlength=len(BINS) - 1)
    him = np.bincount(np.searchsorted(BINS, x.loss[pl < prob], "right") - 1, minlength=len(BINS) - 1).astype(float)
    acc = np.minimum(1, (him + .5) / (eng + .5))
    acc = np.minimum.accumulate(np.where(np.array(BINS[:-1]) < .1, 1, acc))      # small errors are never vetoed, and worse is never likelier
    print("loss bins", BINS[:-1], "\n engine", eng.round(1), "\n player", him, "\n accept", acc.round(2))
    print(f" expected vetoes: {100 * (eng * (1 - acc)).sum() / len(x):.2f}% of moves")
    return dict(prob=prob, nodes=nodes, accept=[float(a) for a in acc])
