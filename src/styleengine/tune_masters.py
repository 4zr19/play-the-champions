"""Stage 1: fine-tune the base on masters' games. Resumable; stops at --minutes."""
from __future__ import annotations

import argparse
import json
import math
import time

import numpy as np
import torch
import torch.nn.functional as F
import yaml

from .evaluate import keep_awake, on_battery
from .model import load
from .movematch import WEIGHTS
from .names import ROOT, players
from .posdata import Positions
from .style import Style

OUT = ROOT / "models/masters"
RES = {"1-0": 2, "0-1": 0, "1/2-1/2": 1}


def results(P) -> np.ndarray:
    """0 loss, 1 draw, 2 win for the side to move; -1 unknown."""
    r = P.games.result.map(RES).fillna(-1).to_numpy(int)[P.game]
    return np.where((r < 0) | P.white, r, 2 - r)


@torch.inference_mode()
def predict(net, P, ix, who=None, year=None, style=None, rating=2800, batch=1024):
    """Rank of the played move and its log-probability. `style` may be a function of (who, year) or a fixed vector."""
    rank, lp = [], []
    for i in range(0, len(ix), batch):
        j = ix[i:i + batch]
        x, m, y = P.take(j)
        e = torch.full((len(j),), float(rating), device=P.device)
        s = None if style is None else style(who[i:i + batch], year[i:i + batch]) if callable(style) else style.expand(len(j), -1)
        with torch.autocast("cuda", enabled=False):      # full precision: rounded scores tie, and ties would count as hits
            p, _ = net(x, e, e, s)
        p = torch.log_softmax(p.float().masked_fill(m, -torch.inf), 1)
        q = p.gather(1, y.unsqueeze(1))
        rank.append((p > q).sum(1))
        lp.append(q.squeeze(1))
    return torch.cat(rank).cpu().numpy(), torch.cat(lp).cpu().numpy()


def scored(P, sel):
    """Positions that count for move match: after move 10, more than one legal move, normal games."""
    return np.flatnonzero(sel & (P.ply >= 20) & (P.n_legal > 1) & (P.games.event_kind == "normal").to_numpy()[P.game])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=1e9)
    ap.add_argument("--bench", type=int, default=0, help="time this many steps and stop")
    ap.add_argument("--second", action="store_true", help="another pass, starting from masters.pt; writes masters2.pt")
    a = ap.parse_args()
    c = yaml.safe_load((ROOT / "configs/masters.yaml").read_text("utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(c["seed"])
    torch.set_float32_matmul_precision("high")
    P, rng = Positions(), np.random.default_rng(c["seed"])
    targets = set(players())
    named = sorted({str(x) for x in np.unique(P.who.astype(str)) if x not in targets | {"", "?"}})
    net, st = load(WEIGHTS, "cuda").train(), Style(named, c["era_knots"]).cuda()
    who = np.array([st.index.get(w, 0) for w in P.who])
    year = P.games.year.fillna(1985).to_numpy(np.float32)[P.game]
    w = P.games.weight.to_numpy()[P.game]
    other = ~np.isin(P.who.astype(str), list(targets | {"?"}))
    train = np.flatnonzero((P.split == 0) & other & (w > 0))
    res = results(P)
    T = {k: torch.from_numpy(np.ascontiguousarray(v)).cuda() for k, v in dict(who=who, year=year, w=w, res=res).items()}
    # Fixed checks: masters they never saw, and each target player's validation games as an unnamed master.
    val = {"masters": rng.choice(scored(P, (P.split == 1) & other), 20000, replace=False)}
    val |= {p: scored(P, (P.split == 1) & (P.who == p)) for p in sorted(targets)}
    if a.second:
        z = torch.load(OUT / "masters.pt", weights_only=True)
        net.load_state_dict(z["net"]), st.load_state_dict(z["style"])
        c["seed"] += 100
        c["lr"] *= .75
    params = [dict(params=net.parameters(), lr=c["lr"], weight_decay=c["weight_decay"]), dict(params=st.parameters(), lr=20 * c["lr"], weight_decay=0)]
    opt = torch.optim.AdamW(params, fused=True)
    per = len(train) // c["batch"]
    total, step = per * c["epochs"], 0
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1, (s + 1) / c["warmup"]) * .5 * (1 + math.cos(math.pi * min(1, s / total))))
    ck = OUT / ("last2.pt" if a.second else "last.pt")
    if ck.exists() and not a.bench:
        z = torch.load(ck, weights_only=True)
        net.load_state_dict(z["net"]), st.load_state_dict(z["style"]), opt.load_state_dict(z["opt"]), sched.load_state_dict(z["sched"])
        step = z["step"]
    print(f"{len(train):,} training positions, {len(named)} named masters, {total:,} steps, starting at {step}", flush=True)
    log = open(OUT / "log.jsonl", "a", encoding="utf8")

    def check():
        net.eval()
        r = {}
        for k, ix in val.items():
            y = T["year"][ix]
            rank, lp = predict(net, P, ix, T["who"][ix], y, st)
            r[k] = [round(100 * float((rank == 0).mean()), 2), round(float(np.exp(-lp.mean())), 4)]
        net.train()
        log.write(json.dumps(dict(step=step, **r)) + "\n")
        log.flush()
        print(f"step {step}: " + "  ".join(f"{k} {v[0]:.2f}%/{v[1]:.3f}" for k, v in r.items()), flush=True)

    def save():
        torch.save(dict(net=net.state_dict(), style=st.state_dict(), names=named, knots=c["era_knots"], opt=opt.state_dict(), sched=sched.state_dict(), step=step), OUT / "tmp.pt")
        (OUT / "tmp.pt").replace(ck)

    if step == 0 and not a.bench:
        check()
    t0, tot, n = time.time(), 0., 0
    elo = torch.full((c["batch"],), float(c["rating"]), device="cuda")
    while step < total and (time.time() - t0) / 60 < a.minutes and not (a.bench and step >= a.bench):
        if step % per == 0 or n == 0:
            order = torch.from_numpy(np.random.default_rng(c["seed"] + step // per).permutation(train)).cuda()
        i = order[(step % per) * c["batch"]:][:c["batch"]]
        x, m, y = P.take(i)
        known = torch.rand(len(i), device="cuda") > c["unknown_player"]
        s = st(T["who"][i] * known, T["year"][i])
        with torch.autocast("cuda", torch.bfloat16):
            p, v = net(x, elo, elo, s)
        k = T["w"][i]
        loss = (F.cross_entropy(p.float().masked_fill(m, -torch.inf), y, reduction="none") * k).sum() / k.sum()
        tl = loss + c["value_loss"] * F.cross_entropy(v.float(), T["res"][i], ignore_index=-1)
        opt.zero_grad(set_to_none=True)
        tl.backward()
        torch.nn.utils.clip_grad_norm_([*net.parameters(), *st.parameters()], 1.0)
        opt.step()
        sched.step()
        step += 1
        n += 1
        tot += loss.detach()
        if step % 200 == 0 or a.bench and step == a.bench:
            print(f"  {step}/{total} loss {float(tot) / min(n, 200):.4f}  {n * c['batch'] / (time.time() - t0):.0f} positions/s", flush=True)
            tot = 0.
            keep_awake(True)
            while on_battery():
                keep_awake(False)
                time.sleep(20)
        if not a.bench and step % 1000 == 0:
            check()
            save()
    if not a.bench:
        check()
        save()
        if step >= total:
            torch.save(dict(net=net.state_dict(), style=st.state_dict(), names=named, knots=c["era_knots"]), OUT / ("masters2.pt" if a.second else "masters.pt"))
            print("finished", flush=True)


if __name__ == "__main__":
    main()
