"""Put one player's engine together from the trained parts, in order. Every setting is fitted on validation games.

  python -m styleengine.assemble tal pack        network + value model + book + endings -> models/tal/tal.pt
  python -m styleengine.assemble tal judge       Stockfish judges what he might play on held-out positions
  python -m styleengine.assemble tal guard --temperature 0.9
  python -m styleengine.assemble tal refine --temperature 0.7 --calculation 12      phase 6: taught judgement, longer shortlist, new draw rule
"""
from __future__ import annotations

import argparse
import json

import torch

from . import calibrate, fit_book
from .brain import Brain
from .evaluate import wait_for_power
from .names import ROOT
from .personality import build
from .posdata import Positions
from .train_player import restore
from .tune_player import Task, load_masters


SETTINGS = ("temperature", "guard", "depth", "value_strength", "looks", "focus", "calculation", "judge_share", "notice", "shortlist", "book_k", "rating")


def note(z, folder):
    (folder / "settings.json").write_text(json.dumps({k: z[k] for k in SETTINGS if k in z}, indent=1, default=float), "utf-8")


def pack(player, depth, strength):
    d = ROOT / "models" / player
    net, st = load_masters()
    m = restore(Task(Positions(), player, net, st), d)
    if m.ctx:
        raise SystemExit("the kept version uses extra context, which the engine does not support yet")
    s = dict(temperature=1., master_temperature=1., depth=depth, value_strength=strength)
    z = build(player, m, net, st, s)
    k = fit_book.main(player, Brain(z, book=False))
    build(player, m, net, st, s | dict(book=f"models/{player}/book_train.json", book_k=float(k)))


def judge(player, workers):
    calibrate.judge(player, Brain(ROOT / f"models/{player}/{player}.pt", book=False), workers=workers)


def guard(player, T, nodes):
    f = ROOT / f"models/{player}/{player}.pt"
    x, m, real, out = calibrate.fit(player)
    if T is None:
        return
    z = torch.load(f, map_location="cpu", weights_only=True)
    z |= dict(temperature=T, master_temperature=T, guard=calibrate.guard_table(x, m, T, nodes=nodes))
    torch.save(z, f)
    note(z, f.parent)


def refine(player, T, calculation, focus, share, notice, shortlist):
    """The corrections of phase 6, on top of a finished player. Trained parts stay as they are."""
    f = ROOT / f"models/{player}/{player}.pt"
    z = torch.load(f, map_location="cpu", weights_only=True)
    z |= dict(judge=torch.load(ROOT / "models/masters/judge.pt", map_location="cpu", weights_only=True), judge_share=share, notice=notice, shortlist=shortlist,
              focus=tuple(focus), calculation=calculation, temperature=T, behaviour=json.loads((f.parent / "behaviour.json").read_text("utf-8")))
    torch.save(z, f)
    note(z, f.parent)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("player")
    ap.add_argument("stage", choices=["pack", "judge", "guard", "refine"])
    ap.add_argument("--depth", type=int, default=0)
    ap.add_argument("--strength", type=float, default=0.)
    ap.add_argument("--temperature", type=float)
    ap.add_argument("--nodes", type=int, default=20000)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--calculation", type=float, help="refine: weight of calculated results")
    ap.add_argument("--focus", type=int, nargs=2, default=(3, 512), metavar=("KEEP", "DEEP"))
    ap.add_argument("--share", type=float, default=.5, help="refine: share of the Stockfish-taught judgement in the verdicts")
    ap.add_argument("--notice", type=float, default=.05)
    ap.add_argument("--shortlist", type=int, default=12)
    a = ap.parse_args()
    if a.stage == "refine" and None in (a.temperature, a.calculation):
        ap.error("refine needs --temperature and --calculation")
    wait_for_power()
    dict(pack=lambda: pack(a.player, a.depth, a.strength), judge=lambda: judge(a.player, a.workers), guard=lambda: guard(a.player, a.temperature, a.nodes),
         refine=lambda: refine(a.player, a.temperature, a.calculation, a.focus, a.share, a.notice, a.shortlist))[a.stage]()
