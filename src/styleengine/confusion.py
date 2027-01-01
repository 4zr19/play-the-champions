"""Whose moves are these? Every player's engine reads every player's unseen games; the one that expected the moves best gets the game.

  python -m styleengine.confusion --split test

"by year only" does the same with nameless masters of each player's years, to show how much is just the period.
Policies only (no calculation, no book), after move 10, forced moves left out.
"""
from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd
import torch

from .names import ROOT, players, typical_year
from .posdata import Positions
from .tune_masters import scored

MIN = 10                # his moves a game must have


def models():
    from .model import PolicyNet
    from .personality import masters_spec
    P = [p for p in players() if (ROOT / f"models/{p}/{p}.pt").exists()]

    def net(z):
        n = PolicyNet()
        n.load_state_dict(z["net"])
        return n.eval().cuda(), z["styles"]["Prime"].cuda()
    for p in P:
        yield "player", p, *net(torch.load(ROOT / f"models/{p}/{p}.pt", weights_only=True))
    for p in P:
        yield "year", p, *net(masters_spec(typical_year(p)))


@torch.inference_mode()
def likelihood(P, net, style, ix, batch=2048):
    out = []
    for i in range(0, len(ix), batch):
        x, m, y = P.take(ix[i:i + batch])
        e = torch.full((len(y),), 2800., device="cuda")
        l, _ = net(x, e, e, style.expand(len(y), -1))
        out.append(torch.log_softmax(l.float().masked_fill(m, -torch.inf), 1).gather(1, y.unsqueeze(1)).squeeze(1))
    return torch.cat(out).cpu().numpy()


def matrix(d: pd.DataFrame, names: list[str], kind: str, era: bool):
    """Share of each player's games given to each model. Rows: who really played."""
    x = d[d.in_era] if era else d
    g = x.groupby(["who", "game"])[[f"{kind} {n}" for n in names]].agg(["sum", "size"])
    s = g.xs("sum", axis=1, level=1)[g.iloc[:, 1] >= MIN]
    best = pd.Series(s.to_numpy().argmax(1), index=s.index.get_level_values(0))
    n = best.groupby(level=0).size()
    return {w: dict(games=int(n[w])) | {names[k]: 100 * float((best[w] == k).mean()) for k in range(len(names))} for w in names if w in n}


def main(split, limit=4000):
    P, rng, rows, ix = Positions(), np.random.default_rng(0), [], []
    names = [p for p in players() if (ROOT / f"models/{p}/{p}.pt").exists()]
    pg = pd.read_parquet(ROOT / "data/processed/player_games.parquet", columns=["player", "game_id", "in_era"]).set_index(["player", "game_id"]).in_era
    for p in names:
        a = scored(P, (P.who == p) & (P.split == {"val": 1, "test": 2}[split]))
        games = rng.permutation(np.unique(P.game[a]))                      # whole games, until there are enough positions
        n = pd.Series(P.game[a]).value_counts()
        a = a[np.isin(P.game[a], games[: np.searchsorted(np.cumsum(n[games].to_numpy()), limit) + 1])]
        ix.append(a), rows.append(pd.DataFrame(dict(who=p, game=P.game[a])))
    d, ix = pd.concat(rows, ignore_index=True), np.concatenate(ix)
    d["in_era"] = pg.reindex(pd.MultiIndex.from_arrays([d.who, P.games.game_id.to_numpy()[d.game]])).to_numpy(bool)
    for kind, p, net, s in models():
        d[f"{kind} {p}"] = likelihood(P, net, s, ix)
    out = {}
    for era in (False, True):
        for kind, title in (("player", "by player"), ("year", "by year only")):
            t = title + (", chosen years" if era else ", whole careers")
            out[t] = matrix(d, names, kind, era)
            print(f"\n{t}: % of games given to each (rows: who really played)")
            print(pd.DataFrame(out[t]).T.round(0).to_string())
    (ROOT / f"reports/confusion_{split}.json").write_text(json.dumps(out, indent=1), "utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="test")
    main(ap.parse_args().split)
