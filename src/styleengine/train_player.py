"""Stage 2 and 3 for one player: compare variants on validation games, keep the best, then the value model.

  python -m styleengine.train_player tal policy
  python -m styleengine.train_player tal value
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import torch

from . import lora
from .fit_value import Candidates, fit, look_ahead, rerank
from .names import ROOT, players
from .posdata import Positions
from .tune_masters import scored
from .value import K
from .tune_player import PlayerModel, Task, compare, generic, judge, line, load_masters, train

VARIANTS = {
    "vector only": dict(rank=0, lr_vec=5e-3),
    "adapters r4": dict(rank=4),
    "adapters r8": dict(rank=8),
    "adapters r16": dict(rank=16),
    "adapters r32": dict(rank=32),
    "adapters r16, slower": dict(rank=16, lr=2e-4),
    "adapters r16, from unnamed master": dict(rank=16, init="generic"),
    "adapters r16, all games equal": dict(rank=16, weighted=False),
}


# Phase 4 keeps to what the comparison for Tal left open: how large the adapters should be, and how much the chosen years should count.
# Extra context (colour, opponent, state of the game), other starting points and learning rates did not help him.
SHORT = {"vector only": VARIANTS["vector only"], "adapters r2": dict(rank=2), "adapters r4": dict(rank=4), "adapters r8": dict(rank=8), "adapters r16": dict(rank=16)}


def policy(player, out, short=False):
    P = Positions()
    net, st = load_masters()
    t = Task(P, player, net, st)
    print(f"{player}: {len(t.train):,} training and {len(t.val):,} validation positions ({int(t.era[t.val].sum()):,} in era)", flush=True)
    base = judge(generic(t), t, t.val)
    print(line("masters, unnamed", base), flush=True)
    era = t.era[t.val]
    R, best, part = {}, (np.inf, None), out / "policy.part.json"
    if part.exists():                                       # the graphics driver crashes now and then: carry on after the last finished variant
        z = json.loads(part.read_text("utf-8"))
        assert z["train"] == len(t.train) and z["val"] == len(t.val), "policy.part.json belongs to other data"
        R, best = z["variants"], tuple(z["best"])
        print("already done:", ", ".join(R), flush=True)

    def attempt(name, kw):
        nonlocal best
        if name in R:
            return
        t0 = time.time()
        m, s = train(t, log=lambda *_: None, **kw)
        r = judge(lambda j: m(t, j)[0], t, t.val)
        d = compare(t, t.val, base, r)
        R[name] = dict(settings=kw, weighted_perplexity=float(np.exp(s)), top1=100 * float((r[0] == 0).mean()), perplexity=float(np.exp(-r[1].mean())),
                       gain=d[0], gain_ll=d[1], era_top1=100 * float((r[0][era] == 0).mean()))
        print(line(name, r, d) + f" | weighted perplexity {np.exp(s):.4f} | in era {R[name]['era_top1']:.2f} [{time.time() - t0:.0f}s]", flush=True)
        if s < best[0] - 1e-4:
            best = (float(s), name)
            torch.save(dict(trained={k: p.detach().cpu() for k, p in m.named_parameters() if p.requires_grad}, settings=kw, name=name), out / "policy.pt")
        del m
        part.write_text(json.dumps(dict(train=len(t.train), val=len(t.val), best=best, variants=R), default=float), "utf-8")
        torch.cuda.empty_cache()

    if short:
        few = len(t.train) < 50000                          # few games: small adapters; many games: larger ones
        for n, kw in SHORT.items():
            if n != ("adapters r16" if few else "adapters r2"):
                attempt(n, kw)
        attempt("best, all games equal", R[best[1]]["settings"] | dict(weighted=False))
    else:
        for n, kw in VARIANTS.items():
            attempt(n, kw)
    kw = R[best[1]]["settings"]
    for c in () if short else ("colour", "opponent", "state"):               # extra context, each on top of the best so far
        attempt(f"best + {c}", kw | dict(ctx=(c,)))
    print("kept:", best[1], flush=True)
    (out / "policy.json").write_text(json.dumps(dict(base_top1=100 * float((base[0] == 0).mean()), variants=R, kept=best[1]), indent=1, default=float), "utf-8")
    part.unlink()


def restore(t: Task, out):
    z = torch.load(out / "policy.pt", weights_only=True)
    kw = {k: tuple(v) if isinstance(v, list) else v for k, v in z["settings"].items() if k in ("rank", "init", "ctx", "dropout")}
    m = PlayerModel(t, **kw).cuda()
    miss = m.load_state_dict(z["trained"], strict=False)
    assert not miss.unexpected_keys
    return m.eval()


def value(player, out, short=False):
    P = Positions()
    net, st = load_masters()
    t = Task(P, player, net, st)
    m = restore(t, out)
    f = lambda j: m(t, j)[0]
    base = judge(f, t, t.val)
    print(line("policy alone", base), flush=True)
    # Contrast on the masters' policy, which has not seen his games, so the head cannot lean on memorised moves.
    tr = t.train[(P.ply[t.train] >= 8) & (P.n_legal[t.train] > 1)]
    few = np.sort(np.random.default_rng(0).choice(tr, min(30000, len(tr)), replace=False))        # two plies cost four times as much: same positions for both
    res, best = {}, (0, None)

    def trial(name, ix, deep):
        nonlocal best
        t0 = time.time()
        g = generic(t)
        ctr, cva, mine = (Candidates(t, i, h, add).features(t, net) for i, h, add in ((ix, g, True), (t.val, g, False), (t.val, f, False)))
        if deep:
            ctr, cva, mine = (look_ahead(c, t, net) for c in (ctr, cva, mine))
        head = fit(ctr, t.w[ctr.t], cva, t.w[cva.t])
        with torch.inference_mode():
            sc = mine.v[..., 0] + mine.v[..., 1] / 2                 # expected score for the side not to move
            U = {"learned": head(mine.g.float(), mine.v), "expected score only": 10 * (1 - sc if deep else sc)}
        for k, u in U.items():
            u = u.masked_fill(~mine.ok, 0)
            u = u - u.sum(1, keepdim=True) / mine.ok.sum(1, keepdim=True)
            for s in (.25, .5, .75, 1., 1.5):
                rk, q, inside = rerank(mine, u, s)
                r = (np.where(inside, rk, np.maximum(base[0], K)), np.where(inside, q, base[1]))
                d = compare(t, t.val, base, r)
                res[f"{name}, {k} x{s}"] = dict(gain=d[0], gain_ll=d[1], positions=len(ix))
                print(line(f"{name}, {k} x{s}", r, d), flush=True)
                if k == "learned" and d[1][0] > best[0]:
                    best = (d[1][0], f"{name} x{s}")
                    torch.save({k: v.cpu() for k, v in head.state_dict().items()}, out / "head.pt")
        print(f"  [{time.time() - t0:.0f}s]", flush=True)
        del ctr, cva, mine
        torch.cuda.empty_cache()

    if not short:                                           # one ply was clearly worse for Tal
        trial("one ply", tr, False)
        trial("one ply, 30k positions", few, False)
    trial(f"two plies, {len(few):,} positions", few, True)
    print("best learned version:", best)
    (out / "value.json").write_text(json.dumps(dict(best=best[1], variants=res), indent=1, default=float), "utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("player")
    ap.add_argument("stage", choices=["policy", "value"])
    ap.add_argument("--short", action="store_true", help="only the comparisons that Tal's results left open")
    a = ap.parse_args()
    o = ROOT / "models" / a.player
    o.mkdir(parents=True, exist_ok=True)
    torch.set_float32_matmul_precision("high")
    torch.cuda.set_per_process_memory_fraction(.8)          # spilling into normal memory is several times slower than tidying up
    globals()[a.stage](a.player, o, a.short)
