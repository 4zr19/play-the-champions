"""Pack everything one personality needs into a single file for the engine."""
from __future__ import annotations

import json

import torch

from . import lora
from .folds import base as plain
from .model import convert
from .names import ROOT, players, typical_year


def base_spec(path) -> dict:
    """The untuned Maia-3 model as a personality without book, value model or guard."""
    z = torch.load(path, map_location="cpu", weights_only=True)
    s = torch.zeros(512)
    return dict(net=convert(z.get("model_state_dict", z)), styles={"Any": s, "opponent Any": s}, rating=2800., temperature=.5)


def masters_spec(year: float, like: dict | None = None) -> dict:
    """An unnamed strong master of a given year: the opponent and the yardstick in tests. He calculates as deeply as the player he is `like`."""
    from .tune_player import load_masters
    net, st = load_masters("cpu")
    s = st(torch.zeros(1, dtype=torch.long), torch.tensor([float(year)]))[0]
    return dict(net=net.state_dict(), styles={"Prime": s, "opponent Prime": s}, rating=2800., temperature=.4, looks=64, calculation=12.) | {
        k: like[k] for k in ("looks", "focus", "calculation", "temperature", "judge", "judge_share", "notice", "shortlist") if like and k in like}


def build(player: str, model, base, st, settings: dict) -> dict:
    """model: a trained PlayerModel without extra context."""
    who = players()[plain(player)]
    prime, c0, c1 = typical_year(plain(player)), who["first_year"], min(who["last_year"], 2026)
    dev = model.me.device
    era = lambda y: st(torch.zeros(1, dtype=torch.long, device=dev), torch.tensor([float(y)], device=dev))[0]
    styles = {}
    for name, y in (("Prime", prime), ("Career", prime if "typical_year" in who else (c0 + c1) / 2)):
        styles[name] = (model.me + era(y) - st.who.weight[0]).detach().cpu()
        styles["opponent " + name] = era(y).detach().cpu()
    d = ROOT / "models" / player
    z = dict(net={k: v.cpu() for k, v in lora.merge(model.net).state_dict().items()}, styles=styles, rating=2800., player=plain(player), **settings)
    if settings.get("depth"):
        z["base"] = {k: v.cpu() for k, v in base.state_dict().items()}         # the value model sees positions through the masters' network
        z["head"] = torch.load(d / "head.pt", weights_only=True)
    if (d / "behaviour.json").exists():
        z["behaviour"] = json.loads((d / "behaviour.json").read_text("utf-8"))
    torch.save(z, d / f"{player}.pt")
    return z
