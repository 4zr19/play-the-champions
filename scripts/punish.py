"""Does he punish an opponent who blunders as masters never do? Real positions, then a bad random move by the opponent.

  python scripts/punish.py make            Stockfish finds 240 such blunders (data/processed/punish.json)
  python scripts/punish.py tal fischer     how much of the gift each engine gives back
"""
import json, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Queue
import chess, chess.engine
import numpy as np
import pandas as pd
sys.path.insert(0, "src")
from styleengine.evaluate import full_speed
from styleengine.extract import cfg
from styleengine.names import ROOT
FILE = ROOT / "data/processed/punish.json"


def engines(n):
    q, c = Queue(), cfg()["stockfish"]
    for _ in range(n):
        e = chess.engine.SimpleEngine.popen_uci(str(ROOT / c["path"]), timeout=60)
        full_speed(e.transport.get_pid()); e.configure({"Threads": 1, "Hash": 32, "UCI_ShowWDL": True}); q.put(e)
    return q


def worth(e, b, side):
    if b.is_game_over():
        o = b.outcome(); return .5 if o.winner is None else float(o.winner == side)
    return e.analyse(b, chess.engine.Limit(nodes=20000), game=object())["wdl"].pov(side).expectation()


def make(n=240):
    pg = pd.read_parquet(ROOT / "data/processed/player_games.parquet"); pg = pg[(pg.split == "val")].drop_duplicates("game_id").sample(700, random_state=1)
    mv = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["game_id", "moves"]).set_index("game_id").moves
    Q, rng = engines(8), np.random.default_rng(1)
    jobs = [(g, int(rng.integers(3, 60)), int(rng.integers(1 << 30))) for g in pg.game_id]
    def one(j):
        g, ply, seed = j; u = mv[g].split(); r = np.random.default_rng(seed)
        if ply >= len(u) - 1: return None
        b = chess.Board(); [b.push_uci(x) for x in u[:ply]]
        me, e = not b.turn, Q.get()
        try:
            w = worth(e, b, me)
            if not .25 < w < .7: return None
            L = list(b.legal_moves); r.shuffle(L)
            for m in L[:12]:
                b.push(m); v = worth(e, b, me)
                if v > .93 and not b.is_check() and len(list(b.legal_moves)) > 5: return dict(moves=u[:ply] + [m.uci()], before=w, after=v)
                b.pop()
        finally: Q.put(e)
    with ThreadPoolExecutor(8) as ex: out = [x for x in ex.map(one, jobs) if x][:n]
    while not Q.empty(): Q.get().close()
    FILE.write_text(json.dumps(out)); print(len(out), "blunders")


def judge(P, B, X, T):
    """Expected loss of the engine's move choice at temperature T, and how often it throws back at least .3."""
    Q = engines(8); jobs = []
    for i, ((m, l), b) in enumerate(zip(P, B)):
        z = l / max(T, .01); p = np.exp(z - np.logaddexp.reduce(z)); jobs += [(i, m[k], p[k]) for k in np.flatnonzero(p > .01)]
    def one(j):
        i, m, p = j; b = B[i].copy(); b.push(m); e = Q.get()
        try: return i, p, max(0., X[i]["after"] - worth(e, b, B[i].turn))
        finally: Q.put(e)
    with ThreadPoolExecutor(8) as ex: R = list(ex.map(one, jobs))
    while not Q.empty(): Q.get().close()
    a = np.zeros((len(B), 3))
    for i, p, v in R: a[i] += p, p * v, p * (v >= .3)
    return a[:, 1:] / a[:, :1]


if __name__ == "__main__":
    if sys.argv[1] == "make": make()
    else:
        import torch
        from styleengine.brain import Brain
        from styleengine.movematch import ci
        torch.cuda.set_per_process_memory_fraction(.45)
        X = json.loads(FILE.read_text()); B = []
        for x in X:
            b = chess.Board(); [b.push_uci(m) for m in x["moves"]]; B.append(b)
        for p in sys.argv[1:]:
            br = Brain(ROOT / f"models/{p}/{p}.pt", book=False); P = [y for a in range(0, len(B), 60) for y in br.logits(B[a:a + 60])[0]]
            a = judge(P, B, X, br.temperature); g = np.arange(len(a))
            print(f"{p:9s} gives back {100 * a[:, 0].mean():.1f} points of a won game per move; throws the gift away in {'%.1f%% [%.1f, %.1f]' % tuple(ci(100 * a[:, 1], g))}", flush=True)
            for i in np.argsort(-a[:, 1])[:3]: print("     ", B[i].fen(), "opponent played", X[i]["moves"][-1], [(B[i].san(P[i][0][k]), round(float(P[i][1][k]), 1)) for k in np.argsort(-P[i][1])[:3]])
