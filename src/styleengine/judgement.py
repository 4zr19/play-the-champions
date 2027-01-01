"""Sharper judgement for the calculation: the masters' network keeps choosing the moves of a line, but its verdict on the
end position is taught by Stockfish's judgements instead of the results of master games only.

Why: master games hardly ever contain a position in which somebody has simply lost a piece, so the network misjudges those.
That costs mistakes in full games and lets gifts slip. Stockfish does not take part in playing: it was the teacher, once.

  python -m styleengine.judgement data            positions from training games and moves not played there (Phase 1 judgements)
  python -m styleengine.judgement odd --n 150000  the same positions after a random legal move, judged now (resumable)
  python -m styleengine.judgement train
"""
from __future__ import annotations

import argparse
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from queue import Queue

import chess
import chess.engine
import numpy as np
import pandas as pd
import torch
import torch.nn.functional as F

from .evaluate import OUT as EVALS, full_speed, wait_for_power
from .extract import cfg
from .moves import HISTORY
from .names import ROOT
from .value import pack

DIR = ROOT / "data/processed/judgement"


def one_game(a):
    """Every position of a game, and for each the position after one of Stockfish's three best moves, each with its judgement for the mover."""
    gid, moves, e, seed = a
    b, packs, H, y, r = chess.Board(), [], [], [], np.random.default_rng(seed)
    hist = lambda p: np.stack([p[0]] * (HISTORY - len(p)) + p[-HISTORY:])
    for t, u in enumerate(moves.split()):
        packs.append(pack(b, b.turn))
        q = e.get(t)
        if q and t >= 8:
            if q[0] is not None:
                H.append(hist(packs)), y.append(q[0])
            k = int(r.integers(3))
            if q[k] is not None and isinstance(q[k + 3], str):
                b.push_uci(q[k + 3])
                if not b.is_game_over():
                    H.append(hist(packs + [pack(b, b.turn)])), y.append(1 - q[k])
                b.pop()
        b.push_uci(u)
    return (np.stack(H), np.array(y, np.float32), gid) if H else None


def source(split):
    g = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["game_id", "moves", "split"]).set_index("game_id")
    ev = pd.concat([pd.read_parquet(f, columns=["game_id", "ply", "e1", "e2", "e3", "m1", "m2", "m3"]) for f in EVALS.glob("ev-*.parquet")])
    ev = ev[ev.game_id.map(g.split) == split]
    return g, ev


def data(workers=8):
    DIR.mkdir(parents=True, exist_ok=True)
    for split in ("val", "train"):
        t, (g, ev) = time.time(), source(split)
        ok = lambda v: v if v == v and v is not None else None
        jobs = ((gid, g.moves[gid], {r[1]: (ok(r[2]), ok(r[3]), ok(r[4]), r[5], r[6], r[7]) for r in e.itertuples(index=False, name=None)}, i) for i, (gid, e) in enumerate(ev.groupby("game_id")))
        with ProcessPoolExecutor(workers) as ex:
            R = [r for r in ex.map(one_game, jobs, chunksize=8) if r]
        np.save(DIR / f"{split}_H.npy", np.concatenate([r[0] for r in R])), np.save(DIR / f"{split}_y.npy", np.concatenate([r[1] for r in R]))
        print(f"{split}: {sum(len(r[1]) for r in R):,} positions of {len(R):,} games [{time.time() - t:.0f}s]", flush=True)


def odd(n, workers, nodes=20000):
    """Random legal moves lose something more often than not: exactly what master games lack. Written in pieces, so it can go on after a stop."""
    c, r = cfg()["stockfish"], np.random.default_rng(5)
    pool = Queue()
    for _ in range(workers):
        e = chess.engine.SimpleEngine.popen_uci(str(ROOT / c["path"]), timeout=60)
        full_speed(e.transport.get_pid())
        e.configure({"Threads": 1, "Hash": 16, "UCI_ShowWDL": True})
        pool.put(e)

    def job(a):
        moves, t, seed = a
        q, b, u = np.random.default_rng(seed), chess.Board(), moves.split()
        for m in u[:t]:
            b.push_uci(m)
        b.push(list(b.legal_moves)[int(q.integers(b.legal_moves.count()))])
        if b.is_game_over():
            return None
        wait_for_power()
        e = pool.get()
        try:
            s = e.analyse(b, chess.engine.Limit(nodes=nodes), game=1)["wdl"].pov(b.turn).expectation()
        finally:
            pool.put(e)
        p, k = [], b.copy(stack=HISTORY)
        for _ in range(HISTORY):
            p.append(pack(k, k.turn))
            if not k.move_stack:
                break
            k.pop()
        return np.stack([p[-1]] * (HISTORY - len(p)) + p[::-1]), s
    for split, m in (("val", n // 15), ("train", n)):
        g, ev = source(split)
        ids = r.permutation(ev.game_id.unique())
        L = {i: len(g.moves[i].split()) for i in ids}
        jobs = [(g.moves[i], int(r.integers(8, L[i])), int(r.integers(2 ** 40))) for i in r.choice(ids, m) if L[i] > 12]
        t0 = time.time()
        for k in range(0, len(jobs), 10000):
            f = DIR / f"odd_{split}_{k // 10000}.npz"
            if f.exists():
                continue
            with ThreadPoolExecutor(workers) as ex:
                R = [x for x in ex.map(job, jobs[k:k + 10000]) if x]
            np.savez(f, H=np.stack([x[0] for x in R]), y=np.array([x[1] for x in R], np.float32))
            print(f"{split} {k + len(R):,} of {len(jobs):,} [{time.time() - t0:.0f}s]", flush=True)
    while not pool.empty():
        pool.get().close()


def load(split):
    H, y = [np.load(DIR / f"{split}_H.npy")], [np.load(DIR / f"{split}_y.npy")]
    for f in sorted(DIR.glob(f"odd_{split}_*.npz")):
        z = np.load(f)
        H.append(z["H"]), y.append(z["y"])
    odd = np.repeat([False, True], [len(y[0]), sum(map(len, y[1:]))])
    return np.concatenate(H), torch.as_tensor(np.concatenate(y)), odd


def planes(h, bits=torch.arange(8, dtype=torch.uint8)):
    return ((h.unsqueeze(-1) >> bits.to(h.device)) & 1).flatten(3).view(len(h), HISTORY * 12, 64).transpose(1, 2).float()


def train(start=6, passes=4, batch=512, lr=1e-4, limit=None):
    from .model import Judge
    from .tune_player import load_masters
    net, st = load_masters()
    (H, y, _), (Hv, yv, ov) = load("train"), load("val")
    if limit:
        H, y = H[:limit], y[:limit]
    m, rng = Judge(net, start).cuda(), np.random.default_rng(1)
    print(f"{len(y):,} positions to learn from, {len(yv):,} to check, {int(ov.sum()):,} of them after random moves; {sum(p.numel() for p in m.parameters()) / 1e6:.1f}M weights", flush=True)
    some = np.concatenate([rng.permutation(np.flatnonzero(~ov))[:20000], np.flatnonzero(ov)])

    def early(h, n):
        e = torch.full((n,), 2800., device="cuda")
        yr = torch.as_tensor(rng.uniform(1935, 2026, n), device="cuda", dtype=torch.float)          # the verdict must not depend on the year
        with torch.no_grad(), torch.autocast("cuda", torch.bfloat16):
            return net.features(planes(torch.as_tensor(h, device="cuda")), e, e, st(torch.zeros(n, dtype=torch.long, device="cuda"), yr), start)

    def check(old=False):
        m.eval()
        q = []
        for i in range(0, len(some), 1024):
            x, a = early(Hv[some[i:i + 1024]], len(some[i:i + 1024]))
            with torch.no_grad(), torch.autocast("cuda", torch.bfloat16):
                if old:
                    v = net.value(F.relu(net.value_hid(net.last(x.mean(1))))).float().softmax(1)
                    q.append((v[:, 2] + v[:, 1] / 2).cpu())
                else:
                    q.append(m(a).float().sigmoid().cpu())
        q, t = torch.cat(q).numpy(), yv[some].numpy()
        return "  ".join(f"{n}: mean error {np.abs(q - t)[s].mean():.4f}, off by .2 or more {100 * (np.abs(q - t)[s] >= .2).mean():.1f}%, correlation {np.corrcoef(q[s], t[s])[0, 1]:.3f}"
                         for n, s in (("from games", ~ov[some]), ("after random moves", ov[some])) if s.any())
    print("  old verdict       ", check(True), flush=True)
    opt, steps, k, t0 = torch.optim.AdamW(m.parameters(), lr=lr, weight_decay=.01), passes * len(y) // batch, 0, time.time()
    for _ in range(passes):
        o = rng.permutation(len(y))
        for i in range(0, len(o) - batch + 1, batch):
            if k % 50 == 0:
                wait_for_power()
            for g in opt.param_groups:
                g["lr"] = lr * min(1, (k + 1) / 200) * (.02 + .98 * (1 + np.cos(np.pi * k / steps)) / 2)
            j = np.sort(o[i:i + batch])
            _, a = early(H[j], len(j))
            m.train()
            with torch.autocast("cuda", torch.bfloat16):
                l = m(a)
            opt.zero_grad(set_to_none=True)
            F.binary_cross_entropy_with_logits(l.float(), y[j].cuda()).backward()
            torch.nn.utils.clip_grad_norm_(m.parameters(), 1.)
            opt.step()
            k += 1
            if k % 1000 == 0 or k == steps:
                print(f"  step {k:,}/{steps:,} {time.time() - t0:.0f}s", check(), flush=True)
                torch.save(dict(start=start, judge={a: b.detach().cpu() for a, b in m.state_dict().items()}), ROOT / "models/masters/judge.pt")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["data", "odd", "train"])
    ap.add_argument("--n", type=int, default=150000)
    ap.add_argument("--workers", type=int, default=7)
    ap.add_argument("--start", type=int, default=6, help="train: how many of the network's 8 blocks stay as they are")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    wait_for_power()
    {"data": lambda: data(), "odd": lambda: odd(a.n, a.workers), "train": lambda: train(a.start, limit=a.limit)}[a.stage]()
