"""Authenticity tests for one personality. Decided before its results were known.

  match  move prediction on the untouched test games, and on other masters as a control
  games  self-play against an unnamed master of his time, plus master v master as a yardstick
  judge  Stockfish on those games (resumable), then style, errors, classifier, memorisation
"""
from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from queue import Queue

import chess
import chess.engine
import numpy as np
import pandas as pd
import torch

from .behaviour import Behaviour
from .brain import Brain
from .evaluate import COLS, eval_game, full_speed, wait_for_power
from .extract import cfg
from .features import game_features
from .guard import Guard
from .leakage import _keys
from .movematch import ci
from .folds import base
from .names import ROOT, players, typical_year
from .personality import masters_spec
from .profile import BOARD, ENGINE, SCORE, boot


def folder(p):
    d = ROOT / "data/processed/gate" / p
    d.mkdir(parents=True, exist_ok=True)
    return d


MODELS = ("untuned Maia-3", "master at a glance", "master calculating", "player at a glance", "player")


def match(player, split, part, parts):
    """Scores of the real move under five models, on the exact settings the engine plays with."""
    from .calculate import Net, Tree, best, calculate
    from .brain import history
    from .movematch import WEIGHTS
    from .personality import base_spec
    from .posdata import Positions
    from .tune_masters import scored
    P = Positions("cuda")
    w = cfg()["player_window"][base(player)]
    lo, hi = cfg()["windows"][w]
    yr, rng, ho = P.games.year.to_numpy()[P.game], np.random.default_rng(0), P.split == {"val": 1, "test": 2}[split]
    sets = {player: scored(P, ho & (P.who == base(player)))}
    others = {x.split(",")[0] for x in cfg()["controls"][w]}
    groups = {"his contemporaries": np.isin(P.who.astype(str), list(others)) & (yr >= lo) & (yr <= hi)} | {p: P.who == p for p in players() if p != base(player)}
    for k, sel in groups.items():
        a = scored(P, sel & ho)
        n = 2000 if k == "his contemporaries" else 1000
        sets[k] = a if len(a) <= n else np.sort(rng.choice(a, n, replace=False))
    G, ply, game = P.games[["game_id"]].copy(), P.ply, P.game
    del P
    torch.cuda.empty_cache()
    mv = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["game_id", "moves"]).set_index("game_id").moves
    z = torch.load(ROOT / f"models/{player}/{player}.pt", weights_only=True)
    him, master, raw = Brain(z, book=False), Brain(masters_spec(typical_year(base(player)), z)), Brain(base_spec(WEIGHTS))
    net, rows = Net(master.net, master.styles["Prime"], judge=him.judge if him.share else None, share=him.share), []
    todo = [(k, i) for k, ix in sets.items() for i in ix][part::parts]
    t0 = time.time()
    for s in range(0, len(todo), 400):
        wait_for_power()
        now, B, real = todo[s:s + 400], [], []
        for _, i in now:
            u, c = mv[G.game_id[game[i]]].split(), chess.Board()
            for m in u[:ply[i]]:
                c.push_uci(m)
            B.append(c), real.append(chess.Move.from_uci(u[ply[i]]))
        A, M, H = raw.policy(B)[0], master.policy(B)[0], him.policy(B)[0]
        tm, th = ([np.argsort(-l)[:b.shortlist] for _, l in X] for X, b in ((M, master), (H, him)))
        pref = him.preference(B, H, th)
        T, at = [], {}
        for n, c in enumerate(B):
            h = history(c)
            for q in sorted(set(tm[n]) | set(th[n])):
                at[n, q] = len(T)
                T.append(Tree(c, M[n][0][q], h))
        Q, first = calculate(T, net, him.looks)[him.looks], 0
        qm, qh = Q.copy(), Q.copy()
        if him.focus:                                           # both go deeper, each into the moves he likes best so far
            keep, deep = him.focus
            g = lambda t: np.repeat(np.arange(len(t)), [len(x) for x in t])
            im, ih = (np.array([at[n, q] for n, x in enumerate(t) for q in x]) for t in (tm, th))
            lm, lh = (np.concatenate([X[n][1][x] for n, x in enumerate(t)]) for X, t in ((M, tm), (H, th)))
            im, ih = im[best(g(tm), lm + master.calc * Q[im], keep)], ih[best(g(th), lh + him.strength * pref + him.calc * Q[ih], keep)]
            both = np.union1d(im, ih)
            D = Q.copy()
            D[both] = calculate([T[k] for k in both], net, deep - him.looks)[deep - him.looks]
            qm[im], qh[ih] = D[im], D[ih]
        for n, ((k, i), m) in enumerate(zip(now, real)):
            L = [A[n][1], M[n][1], M[n][1].copy(), H[n][1], H[n][1].copy()]
            u = pref[first:first + len(th[n])]
            first += len(th[n])
            for l, ix, add in ((L[2], tm[n], master.calc * np.array([qm[at[n, q]] for q in tm[n]])), (L[4], th[n], him.strength * u + him.calc * np.array([qh[at[n, q]] for q in th[n]]))):
                keep = np.logaddexp.reduce(l[ix])
                l[ix] += add - add.mean()
                l[ix] += keep - np.logaddexp.reduce(l[ix])
            y = M[n][0].index(m)
            r = dict(group=k, pos=int(i), game=int(game[i]), ply=int(ply[i]))
            for name, l in zip(MODELS, L):
                r["lp " + name], r["rank " + name] = l[y] - np.logaddexp.reduce(l), int((l > l[y]).sum())
            rows.append(r)
        pd.DataFrame(rows).to_parquet(folder(player) / f"match_{split}_{part}.parquet")
        print(f"  {len(rows):,}/{len(todo):,} positions, {time.time() - t0:.0f}s", flush=True)


def match_report(player, split):
    d = pd.concat([pd.read_parquet(f) for f in folder(player).glob(f"match_{split}_*.parquet")]).reset_index(drop=True)
    G = pd.read_parquet(ROOT / "data/processed/positions/games.parquet") if (ROOT / "data/processed/positions/games.parquet").exists() else None
    pg = pd.read_parquet(ROOT / "data/processed/player_games.parquet").drop(columns="moves")
    pg = pg[pg.player == base(player)].set_index("game_id")
    from .posdata import Positions
    G = Positions("cpu").games if G is None else G
    d["game_id"] = G.game_id.to_numpy()[d.game]
    me = d[d.group == player].copy()
    me["era"] = pg.in_era.reindex(me.game_id).to_numpy(bool)
    mv = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["game_id", "moves"]).set_index("game_id").moves
    z = torch.load(ROOT / f"models/{player}/{player}.pt", map_location="cpu", weights_only=True)
    seen = {k for g, r in pg[pg.split.isin(z.get("seen", ["train"]))].iterrows() for k in _keys((mv[g], r.colour == "white"))}
    new = {}
    for g in me.game_id.unique():
        new |= {(g, t): k not in seen for t, k in _keys((mv[g], pg.colour[g] == "white"), plies=True)}
    me["new"] = [new.get((g, t), True) for g, t in zip(me.game_id, me.ply)]
    out = {}

    def show(title, x):
        g = np.unique(x.game, return_inverse=True)[1]
        print(f"\n{title}: {len(x):,} positions, {g.max() + 1} games")
        out[title] = dict(positions=len(x), games=int(g.max() + 1))
        for k in MODELS:
            a = [ci(100. * (x["rank " + k] < n), g) for n in (1, 3)]
            out[title][k] = dict(top1=a[0], top3=a[1], perplexity=float(np.exp(-x["lp " + k].mean())))
            print(f"  {k:20s} first choice {a[0][0]:.1f}% [{a[0][1]:.1f}, {a[0][2]:.1f}]  top three {a[1][0]:.1f}%  perplexity {out[title][k]['perplexity']:.3f}")
        for a, b in (("untuned Maia-3", "player"), ("master calculating", "player"), ("master at a glance", "player at a glance")):
            t = ci(100. * ((x["rank " + b] == 0).astype(float) - (x["rank " + a] == 0)).to_numpy(), g)
            l = ci((x["lp " + b] - x["lp " + a]).to_numpy(), g)
            out[title][f"{b} over {a}"] = dict(top1=t, ll=l)
            print(f"  {b} over {a}: {t[0]:+.2f} [{t[1]:+.2f}, {t[2]:+.2f}] pts, log-likelihood {l[0]:+.4f} [{l[1]:+.4f}, {l[2]:+.4f}]")
    show("all", me), show("in era", me[me.era]), show("positions not in his training games", me[me.new])
    for k in d.group.unique():
        if k != player:
            show("control: " + k, d[d.group == k])
    (ROOT / f"reports/{player}_match_{split}.json").write_text(json.dumps(out, indent=1, default=float), "utf-8")


def games(player, n, part, parts, masters=None, opponent=None):
    """n games against an unnamed master of his time who calculates just as deep, and `masters` (n / 2) between two such masters.
    `fischer@v2` is another version of the same player: models/fischer@v2/fischer@v2.pt.
    opponent: settings that differ from the player's, so that the master errs as often as the people the player really met."""
    from .selfplay import play
    z = torch.load(ROOT / f"models/{player}/{player}.pt", weights_only=True)
    log = open(folder(player) / f"vetoes_{part}.log", "w", encoding="utf8")
    g = Guard(z["guard"], engines=2, log=lambda m: log.write(m + "\n")) if z.get("guard") else None
    him, master, h = Brain(z, guard=g), Brain(masters_spec(typical_year(base(player)), z) | (opponent or {})), z["behaviour"]
    master.temperature = (opponent or {}).get("temperature", z["master_temperature"])
    me, opp = Behaviour(h["resign me"], h["draw both"]), Behaviour(h["resign opponent"], h["draw both"])
    for name, a, b, be, m in ((player, him, master, (me, opp), n), ("master", master, master, (opp, opp), n // 2 if masters is None else masters)):
        t, m = time.time(), m // parts // 2 * 2
        G = play(a, b, m, 100 + part if name == player else 200 + part, be)
        pd.DataFrame(G).assign(who=name, i=lambda d: d.i + part * 1000).to_parquet(folder(player) / f"games_{name}_{part}.parquet")
        print(f"{name}: {m} games in {time.time() - t:.0f}s, endings {dict(Counter(x['end'] for x in G))}", flush=True)
    if g:
        print(f"guard: {g.vetoes:,} vetoes in {g.seen:,} moves ({100 * g.vetoes / g.seen:.2f}%), {g.checked:,} moves checked")
        g.close()


def played(player, name):
    return pd.concat([pd.read_parquet(f) for f in folder(player).glob(f"games_{name}_*.parquet")]).reset_index(drop=True)


def stockfish(player, workers):
    c, d = cfg(), folder(player)
    G = pd.concat([played(player, n) for n in (player, "master")])
    done = set()
    for f in d.glob("ev-*.parquet"):
        done |= set(pd.read_parquet(f, columns=["game_id"]).game_id)
    todo = [(f"{r.who}-{r.i}", r.moves) for r in G.sort_values("i").itertuples() if f"{r.who}-{r.i}" not in done]
    pool = Queue()
    for _ in range(workers):
        e = chess.engine.SimpleEngine.popen_uci(str(ROOT / c["stockfish"]["path"]), timeout=60)
        full_speed(e.transport.get_pid())
        e.configure({"Threads": 1, "Hash": c["stockfish"]["hash_mb"], "UCI_ShowWDL": True})
        pool.put(e)

    def one(a):
        wait_for_power()
        e = pool.get()
        try:
            return eval_game(e, a[1].split(), c, a[0])
        finally:
            pool.put(e)
    buf, t = [], time.time()
    with ThreadPoolExecutor(workers) as ex:
        for k, r in enumerate(ex.map(one, todo), 1):
            buf += r
            if k % 40 == 0 or k == len(todo):
                pd.DataFrame(buf).reindex(columns=COLS).to_parquet(d / f"ev-{time.time_ns()}.parquet")
                buf = []
                print(f"  {k}/{len(todo)} games, {k / (time.time() - t) * 3600:.0f}/h", flush=True)
    while not pool.empty():
        pool.get().close()


def features(player) -> pd.DataFrame:
    d = folder(player)
    ev = pd.concat([pd.read_parquet(f) for f in d.glob("ev-*.parquet")])
    ev = {k: x.sort_values("ply").to_dict("records") for k, x in ev.groupby("game_id")}
    rows = []
    for n in (player, "master"):
        for r in played(player, n).itertuples():
            if (k := f"{n}-{r.i}") in ev and r.plies >= 20:
                s = SCORE[r.result]
                f = game_features(r.moves.split(), r.a_white, s if r.a_white else 1 - s, ev[k])
                rows.append(f | dict(who=n, game_id=k, games2=2, act_edge=f["activity"] - f["opp_activity"]))
    return pd.DataFrame(rows)


def compare_style(player) -> dict:
    """Every measure: real player, his engine, same-era masters, master engine."""
    real = pd.read_parquet(ROOT / "data/processed/features.parquet")
    w = cfg()["player_window"][base(player)]
    F = features(player)
    S = dict(player=real[(real.group == f"player:{base(player)}") & (real.tier == 0) & (real.ev_games == 1)], engine=F[F.who == player],
             masters=real[(real.group == f"control:{w}") & (real.ev_games == 1)], master_engine=F[F.who == "master"])
    print({k: len(v) for k, v in S.items()})
    B = {k: boot(v, BOARD | ENGINE, seed=i) for i, (k, v) in enumerate(S.items())}
    out = {}
    for m in BOARD | ENGINE:
        if not all(m in b for b in B.values()):
            continue
        x = {k: B[k][m] for k in S}
        ci = lambda a, b: [float(q) for q in np.nanpercentile(x[a][3] - x[b][3], [2.5, 97.5])]
        out[m] = {k: float(v[0]) for k, v in x.items()} | dict(engine_ci=[float(x["engine"][1]), float(x["engine"][2])], engine_minus_player=ci("engine", "player"),
                                                             player_minus_masters=ci("player", "masters"), engine_minus_master_engine=ci("engine", "master_engine"))
    return out, S


def verdict(player):
    from .classifier import honest_scores, model, set_power, table
    out, S = compare_style(player)
    clear = lambda c: c[0] > 0 or c[1] < 0
    print(f"{'':42s}{'Real':>8s}{'Engine':>8s}{'Masters':>9s}{'M.engine':>9s}")
    for m, v in out.items():
        print(f"{m:42s}{v['player']:8.2f}{v['engine']:8.2f}{v['masters']:9.2f}{v['master_engine']:9.2f}  "
              + ("DIFFERS from real " if clear(v["engine_minus_player"]) else "") + ("[trait]" if clear(v["player_minus_masters"]) else ""))
    real = pd.concat([S["player"], S["masters"]])
    real = real[real.own_moves >= 20]
    y = (real.group == f"player:{base(player)}").to_numpy().astype(int)
    s, m = honest_scores(table(real), y, real.game_id), model().fit(table(real), y)
    e = {k: m.decision_function(table(S[k][S[k].own_moves >= 20])) for k in ("engine", "master_engine")}
    c = dict(real=s[y == 1], masters=s[y == 0], **e)
    r = np.random.default_rng(0)
    bs = {k: r.choice(v, (4000, len(v))).mean(1) for k, v in c.items()}
    out["classifier"] = {k: [float(v.mean()), *map(float, np.percentile(bs[k], [2.5, 97.5]))] for k, v in c.items()}
    print("\nindependent classifier, average score per game (higher = more like him):")
    for k, v in out["classifier"].items():
        print(f"  {k:14s}{v[0]:+.3f} [{v[1]:+.3f}, {v[2]:+.3f}]")
    out["order_100"] = {f"{a} > {b}": set_power(c[a], c[b], 100) for a, b in (("real", "masters"), ("engine", "masters"), ("engine", "master_engine"), ("real", "engine"))}
    print("  sets of 100 games in this order:", {k: f"{100 * v:.0f}%" for k, v in out["order_100"].items()})
    # Memorisation: how long does a game follow one of his real games?
    d = played(player, player)
    pg = pd.read_parquet(ROOT / "data/processed/player_games.parquet")
    g = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["game_id", "moves"]).set_index("game_id").moves
    T = {}
    for gid, col in pg[pg.player == base(player)][["game_id", "colour"]].itertuples(index=False):
        mv = g[gid].split()
        for k in range(1, len(mv) + 1):
            T.setdefault(col == "white", set()).add(hash(tuple(mv[:k])))
    follow = []
    for x in d.itertuples():
        mv = x.moves.split()
        follow.append(next((k for k in range(len(mv)) if hash(tuple(mv[: k + 1])) not in T[x.a_white]), len(mv)))
    q = np.percentile(follow, [50, 95, 100])
    out["memorisation"] = dict(median=float(q[0]), p95=float(q[1]), longest=float(q[2]), full=int((np.array(follow) >= d.plies).sum()))
    src = Counter(" ".join(d.source).split())
    print(f"  half-moves shared with one of his real games: median {q[0]:.0f}, 95% under {q[1]:.0f}, longest {q[2]:.0f}; whole games copied: {out['memorisation']['full']}")
    print("  source of his moves:", {k: f"{100 * v / sum(src.values()):.1f}%" for k, v in src.items()})
    (ROOT / f"reports/{player}_style.json").write_text(json.dumps(out, indent=1, default=float), "utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("player")
    ap.add_argument("stage", choices=["match", "match-report", "games", "stockfish", "verdict"])
    ap.add_argument("--n", type=int, default=240)
    ap.add_argument("--masters", type=int, help="games: how many between two masters, instead of half as many")
    ap.add_argument("--opponent", type=json.loads, help='games: other settings for the master, such as {"temperature": 0.7, "judge_share": 0}')
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--split", default="test")
    ap.add_argument("--part", type=int, default=0)
    ap.add_argument("--parts", type=int, default=3)
    a = ap.parse_args()
    wait_for_power()
    if a.stage in ("match", "games"):
        torch.cuda.set_per_process_memory_fraction(.8 / a.parts)          # several processes share one card: overflowing it is very slow
    {"match": lambda: match(a.player, a.split, a.part, a.parts), "match-report": lambda: match_report(a.player, a.split), "games": lambda: games(a.player, a.n, a.part, a.parts, a.masters, a.opponent),
     "stockfish": lambda: stockfish(a.player, a.workers), "verdict": lambda: verdict(a.player)}[a.stage]()
