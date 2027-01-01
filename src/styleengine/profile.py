"""Style profiles: each player's chosen era against same-era masters."""
from __future__ import annotations

import argparse
import json
import random
from collections import Counter, defaultdict
from multiprocessing import Pool

import numpy as np
import pandas as pd

from .evaluate import OUT as EVALS, queue
from .extract import cfg
from .features import game_features
from .names import ROOT, players

SCORE = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}
CTRL_PER_MASTER = 160
# name: (numerator, denominator, scale, unit)
BOARD = {
    "Score": ("score", "has_score", 100, "%"), "Draws": ("draw", "has_score", 100, "%"),
    "Draws under 25 moves": ("short_draw", "has_score", 100, "%"), "Game length (moves)": ("plies", "games2", 1, ""),
    "Games over 60 moves": ("long_game", "games", 100, "%"), "Games reaching an endgame": ("endgame", "games", 100, "%"),
    "Own moves played in endgames": ("endgame_moves", "own_moves", 100, "%"),
    "Queens off by move 25": ("queens_off_25", "reached25", 100, "%"), "Captures per 100 moves": ("captures", "late_moves", 100, ""),
    "Checks per 100 moves": ("checks", "late_moves", 100, ""), "Pawn-storm moves per 100": ("storm", "late_moves", 100, ""),
    "Pieces aimed at enemy king": ("attackers", "mid_moves", 1, ""), "Piece activity (squares)": ("activity", "mid_moves", 1, ""),
    "Activity edge over opponent": ("act_edge", "mid_moves", 1, ""), "Opposite-side castling": ("opp_castling", "games", 100, "%"),
    "Isolated pawns at move 20": ("iso20", "reached20", 1, ""), "Doubled pawns at move 20": ("dbl20", "reached20", 1, ""),
    "Games with material given up": ("sac_any", "games", 100, "%"), "  a pawn": ("sac_pawn", "games", 100, "%"),
    "  an exchange": ("sac_exchange", "games", 100, "%"), "  a piece or more": ("sac_piece", "games", 100, "%"),
    "Material given up per 1000 moves": ("sac_n", "own_moves", 1000, ""),
    "Given material later regained": ("sac_regained", "sac_n", 100, "%"),
}
ENGINE = {
    "Expected-score loss per 100 moves": ("loss", "ev_moves", 100, ""), "  middlegame": ("loss_mid", "n_mid", 100, ""),
    "  endgame": ("loss_end", "n_end", 100, ""), "  sharp positions": ("loss_sharp", "n_sharp", 100, ""),
    "  calm positions": ("loss_calm", "n_calm", 100, ""), "  when winning": ("loss_win", "n_win", 100, ""),
    "  when equal": ("loss_equal", "n_equal", 100, ""), "  when worse": ("loss_worse", "n_worse", 100, ""),
    "Stockfish first choice": ("top1", "ev_moves", 100, "%"), "Mistakes per 100 moves (>=0.10)": ("mistake", "ev_moves", 100, ""),
    "Blunders per 100 moves (>=0.20)": ("blunder", "ev_moves", 100, ""), "Sharp positions faced": ("only_move", "ev_moves", 100, "%"),
    "Winning positions converted": ("converted", "had_win", 100, "%"), "Bad positions saved": ("saved", "was_worse", 100, "%"),
    "Sound sacrifices per 1000 moves": ("esac_sound", "own_moves", 1000, ""), "Risky sacrifices per 1000 moves": ("esac_risky", "own_moves", 1000, ""),
    "Losing sacrifices per 1000 moves": ("esac_losing", "own_moves", 1000, ""),
    "Sound exchange/piece sacs per 1000 moves": ("esac_piece_sound", "own_moves", 1000, ""),
    "Sound sacs never regained per 1000 moves": ("esac_quiet", "own_moves", 1000, ""),
}


def _job(a):
    who, group, tier, gid, moves, me, score, ev = a
    f = game_features(moves.split(), me, score, ev)
    f |= dict(who=who, group=group, tier=tier, game_id=gid, white=int(me), games2=2, act_edge=f["activity"] - f["opp_activity"])
    return f


def sides(c: dict) -> list[tuple]:
    """(who, group, tier, game_id, white?) for players and sampled control masters."""
    q = queue(c).set_index("game_id")
    g = pd.read_parquet(ROOT / "data/processed/games.parquet").set_index("game_id")
    g = g.loc[q.index]
    done = set()
    for f in EVALS.glob("*.parquet"):
        done |= set(pd.read_parquet(f, columns=["game_id"]).game_id)
    out, ctl = [], defaultdict(list)
    P = players()
    for gid, wt, bt, wc, bc, y in zip(g.index, g.w_target, g.b_target, g.w_control, g.b_control, g.year):
        for t, me in ((wt, True), (bt, False)):
            if isinstance(t, str):
                lo, hi = P[t]["era"]
                out.append((t, f"player:{t}", int(not lo <= (y if y == y else 0) <= hi), gid, me))
        for t, me, target in ((wc, True, wt), (bc, False, bt)):
            if isinstance(t, str) and not isinstance(target, str):
                for w, (lo, hi) in c["windows"].items():
                    if lo <= y <= hi and any(k.split(",")[0] == t for k in c["controls"][w]):
                        ctl[(w, t)].append((gid, me))
    for (w, t), v in ctl.items():
        random.Random(f"{c['seed']}-prof-{w}-{t}").shuffle(v)
        # Evaluated games are always included; the rest top up the board-only sample.
        ev = [x for x in v if x[0] in done]
        rest = [x for x in v if x[0] not in done][:max(0, CTRL_PER_MASTER - len(ev))]
        out += [(t, f"control:{w}", 0, gid, me) for gid, me in ev + rest]
    return out


def compute(workers: int) -> pd.DataFrame:
    c = cfg()
    S = sides(c)
    g = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["game_id", "moves", "result"]).set_index("game_id")
    ev = {}
    for f in EVALS.glob("*.parquet"):
        for k, d in pd.read_parquet(f).groupby("game_id"):
            ev[k] = d.sort_values("ply").to_dict("records")
    jobs = []
    for who, group, tier, gid, me in S:
        r = SCORE.get(g.result[gid])
        jobs.append((who, group, tier, gid, g.moves[gid], me, None if r is None else (r if me else 1 - r), ev.get(gid)))
    with Pool(workers) as p:
        rows = p.map(_job, jobs, chunksize=50)
    df = pd.DataFrame(rows)
    df.to_parquet(ROOT / "data/processed/features.parquet")
    return df


def boot(d: pd.DataFrame, spec: dict, n=1000, seed=0) -> dict:
    """Ratio of sums with a 95% interval from resampling whole games."""
    r, m, out = np.random.default_rng(seed), len(d), {}
    if m == 0:
        return out
    cols = sorted({x for a, b, *_ in spec.values() for x in (a, b)})
    X = d[cols].fillna(0).to_numpy(float)
    B = np.vstack([r.multinomial(m, np.full(m, 1 / m), size=100) @ X for _ in range(n // 100)])
    tot = X.sum(0)
    ix = {k: i for i, k in enumerate(cols)}
    for k, (a, b, s, _) in spec.items():
        if tot[ix[b]] == 0:
            continue
        with np.errstate(all="ignore"):
            z = B[:, ix[a]] / B[:, ix[b]] * s
        out[k] = (tot[ix[a]] / tot[ix[b]] * s, *np.nanpercentile(z, [2.5, 97.5]), z)
    return out


def summarise(df: pd.DataFrame) -> dict:
    c, res = cfg(), {}
    for p, w in c["player_window"].items():
        mine, ctl = df[(df.group == f"player:{p}") & (df.tier == 0)], df[df.group == f"control:{w}"]
        res[p] = dict(n_games=len(mine), n_control=len(ctl), masters=int(ctl.who.nunique()), metrics={})
        for label, spec, a, b in (("board", BOARD, mine, ctl),
                                  ("engine", ENGINE, mine[mine.get("ev_games", 0) == 1], ctl[ctl.get("ev_games", 0) == 1])):
            res[p][f"n_{label}"], res[p][f"nc_{label}"] = len(a), len(b)
            A, B = boot(a, spec, seed=1), boot(b, spec, seed=2)
            each = {m: d for m, d in b.groupby("who") if len(d) >= (60 if label == "board" else 25)}
            for k, (num, den, s, unit) in spec.items():
                if k not in A or k not in B:
                    continue
                dz = np.nanpercentile(A[k][3] - B[k][3], [2.5, 97.5])
                per = [d[num].sum() / d[den].sum() * s for d in each.values() if d[den].sum() > 0]
                res[p]["metrics"][k] = dict(kind=label, unit=unit, value=A[k][0], lo=A[k][1], hi=A[k][2], base=B[k][0],
                                            diff_lo=dz[0], diff_hi=dz[1], clear=bool(dz[0] > 0 or dz[1] < 0),
                                            rank_high=1 + sum(x > A[k][0] for x in per), of=len(per) + 1)
    return res


def openings() -> dict:
    pg = pd.read_parquet(ROOT / "data/processed/player_games.parquet")
    g = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["game_id", "moves", "event_kind", "online", "eco"])
    m = pg[pg.in_era].drop(columns="moves").merge(g, on="game_id")
    m = m[(m.event_kind == "normal") & ~m.online]
    out = {}
    for p, d in m.groupby("player"):
        mv = d.moves.str.split()
        wh = d.colour == "white"
        out[p] = {"white": Counter(mv[wh].str[0]).most_common(4), "n_white": int(wh.sum())}
        for a in ("e2e4", "d2d4"):
            x = mv[~wh & (mv.str[0] == a)]
            out[p][a] = Counter(x.str[1]).most_common(4)
            out[p]["n_" + a] = len(x)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--reuse", action="store_true", help="use the saved features")
    a = ap.parse_args()
    df = pd.read_parquet(ROOT / "data/processed/features.parquet") if a.reuse else compute(a.workers)
    res = summarise(df)
    (ROOT / "reports/profiles.json").write_text(json.dumps({"profiles": res, "openings": openings()}, indent=1, default=float), "utf-8")
    for p, r in res.items():
        print(f"\n## {p}: {r['n_board']} games v {r['nc_board']} control sides; engine {r['n_engine']} v {r['nc_engine']}")
        for k, v in r["metrics"].items():
            print(f"{'*' if v['clear'] else ' '} {k:42s} {v['value']:7.2f} [{v['lo']:.2f}, {v['hi']:.2f}]  base {v['base']:7.2f}  rank {v['rank_high']}/{v['of']}")


if __name__ == "__main__":
    main()
