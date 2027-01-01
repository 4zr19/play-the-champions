"""Fit when a player resigned and when his games were agreed drawn."""
from __future__ import annotations

import json
import sys

import chess
import numpy as np
import pandas as pd
import torch
from sklearn.linear_model import LogisticRegression

from .evaluate import wait_for_power
from .behaviour import chance, x_draw, x_resign
from .names import ROOT
from .posdata import Positions
from .tune_player import load_masters
from .value import describe, pack


def main(player, name="behaviour.json"):
    """Draws: all his games teach the general shape, his own era may be keener or less keen on them, and separately so before move 25 (Fischer agreed short draws
    as a teenager and almost never in his best years)."""
    P = Positions()
    net, st = load_masters()
    G = P.games
    mv = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["game_id", "moves"]).set_index("game_id").moves
    G = G[((G.w_who == player) | (G.b_who == player)) & (G.event_kind == "normal") & (G.split != "test") & (G.n >= 10)]
    pg = pd.read_parquet(ROOT / "data/processed/player_games.parquet", columns=["player", "game_id", "in_era"])
    prime = set(pg.game_id[(pg.player == player) & pg.in_era])
    rows = {k: [] for k in ("resign", "draw")}
    for gi, g in G.iterrows():
        wait_for_power()
        b = chess.Board()
        for u in mv[g.game_id].split():
            b.push_uci(u)
        ix = np.arange(g["first"], g["first"] + g.n)
        h = P.B[torch.as_tensor(np.maximum(ix[:, None] - np.arange(7, -1, -1), g["first"]), device="cuda")]
        last = torch.cat([h[-1, 1:], torch.as_tensor(pack(b, b.turn).copy(), device="cuda").unsqueeze(0)])
        _, v = describe(net, torch.cat([h, last.unsqueeze(0)]), st(torch.zeros(1, dtype=torch.long, device="cuda"), torch.tensor([g.year if g.year == g.year else 1970.], device="cuda")))
        s = (v[:, 2] + v[:, 1] / 2).double().cpu().numpy()
        men = P.unpack(P.B[torch.as_tensor(ix, device="cuda")]).sum((1, 2)).int().cpu().numpy()
        men = np.append(men, chess.popcount(b.occupied))
        t = np.arange(len(s))
        prev = np.where(t >= 2, s[np.maximum(t - 2, 0)], .5)
        over = b.outcome(claim_draw=True) is not None
        white_lost = {"0-1": True, "1-0": False}.get(g.result)
        gave_up = white_lost is not None and not over and b.turn == white_lost
        agreed = g.result == "1/2-1/2" and not over
        me = (t % 2 == 0) == (g.w_who == player)
        era = float(g.game_id in prime)
        keep = t > 8
        keep[-1] = gave_up
        rows["resign"].append(np.c_[me, x_resign(s, prev, t), t == g.n][keep & (s < .35)])
        keep[-1] = agreed
        rows["draw"].append(np.c_[me, x_draw(s, prev, t, men), np.full(len(t), era), era * (t < 50), t == g.n][keep & (s > .2) & (s < .8)])
        rows.setdefault("split", []).append((g.split, len(rows["resign"][-1]), len(rows["draw"][-1])))
    out = {}
    for k, col in (("resign", 1), ("draw", 2)):
        X = np.concatenate(rows[k])
        va = np.repeat([r[0] == "val" for r in rows["split"]], [r[col] for r in rows["split"]])
        for who, sel in (("me", X[:, 0] == 1), ("opponent", X[:, 0] == 0)) if k == "resign" else (("both", X[:, 0] >= 0),):
            tr, te = X[sel & ~va], X[sel & va]
            m = LogisticRegression(alpha=.01, fit_intercept=False, max_iter=2000).fit(tr[:, 1:-1], tr[:, -1])
            w = m.coef_[0]
            if k == "draw":
                for what, q in (("his era, before move 25", (te[:, -3] == 1) & (te[:, 8] == 1)), ("his era, later", (te[:, -3] == 1) & (te[:, 8] == 0))):
                    print(f"  {what}: held-out predicted {chance(w, te[q, 1:-1]).sum():.1f}, real {int(te[q, -1].sum())}")
                for what, q in (("his era, before move 25", (tr[:, -3] == 1) & (tr[:, 8] == 1)), ("his era, later", (tr[:, -3] == 1) & (tr[:, 8] == 0))):
                    print(f"  {what}: training games predicted {chance(w, tr[q, 1:-1]).sum():.1f}, real {int(tr[q, -1].sum())}")
            save = w if k == "resign" else np.r_[w[0] + w[8], w[1:7], w[7] + w[9]]              # the engine always plays as in his era
            out[f"{k} {who}"] = [float(x) for x in save]
            print(f"{k} {who}: {int(tr[:, -1].sum())} events in {len(tr):,}; held-out games: predicted {chance(w, te[:, 1:-1]).sum():.0f}, real {int(te[:, -1].sum())}", flush=True)
    (ROOT / f"models/{player}/{name}").write_text(json.dumps(out, indent=1, default=float), "utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:3])
