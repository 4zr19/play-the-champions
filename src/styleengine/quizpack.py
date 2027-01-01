"""Makes quiz_games.json: a small choice of games for Guess the Player, so that the app does not need the game collection.

  python -m styleengine.quizpack

Real games come from Lumbra's Gigabase (CC BY-NC 4.0, Michael Jansen) and PGN Mentor; the credit must stay with them.
"""
from __future__ import annotations

import json
import random

import chess
import pandas as pd

from .blind import APART, DIR, GAMES, PACK, PLIES
from .moments import evaluations, moments
from .names import ROOT

MANY = 24                                               # real games per player, and as many of the engine's


def everything(player: str) -> tuple[list[dict], list[dict]]:
    """Real games nothing was trained on and the engine's games, as he saw them: moves, his colour, his score."""
    score = lambda r, white: .5 if r == "1/2-1/2" else float((r == "1-0") == white)
    pg = pd.read_parquet(ROOT / "data/processed/player_games.parquet")
    pg = pg[(pg.player == player) & pg.in_era & (pg.split == "test")].drop_duplicates("game_id").set_index("game_id").colour
    g = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["game_id", "moves", "result", "online", "versus_computer"]).set_index("game_id").loc[pg.index]
    real = [dict(moves=r.moves, white=pg[i] == "white", score=score(r.result, pg[i] == "white"), source=i) for i, r in g.iterrows()
            if r.result in ("1-0", "0-1", "1/2-1/2") and not r.online and not r.versus_computer]
    v = GAMES[player]
    e = pd.concat(pd.read_parquet(f) for f in sorted((ROOT / f"data/processed/gate/{v}").glob(f"games_{v}_*.parquet")))
    engine = [dict(moves=r.moves, white=bool(r.a_white), score=score(r.result, r.a_white), source=f"{v} {r.i}") for r in e.itertuples() if r.end in ("resignation", "agreed draw")]
    out = []
    for pool in (real, engine):
        keep = []
        for x in pool:
            n, b = len(x["moves"].split()), chess.Board()
            for u in x["moves"].split():
                b.push_uci(u)
            if PLIES[0] <= n <= PLIES[1] and not b.is_checkmate() and not b.is_repetition(3):       # how a game ends must not give it away
                keep.append(x | dict(plies=n))
        out.append(keep)
    return tuple(out)


def choose(rng, player: str, skip: set) -> dict:
    """By chance, but every real game gets an engine game that fits it where there is one: the first round needs pairs."""
    real, engine = ([g for g in rng.sample(p, len(p)) if g["source"] not in skip] for p in everything(player))
    real, mine = real[:MANY], []
    for r in real:
        e = next((e for e in engine if e["white"] == r["white"] and e["score"] == r["score"] and abs(e["plies"] - r["plies"]) <= APART), None)
        if e:
            engine.remove(e), mine.append(e)
    return dict(real=real, engine=(mine + engine)[:MANY])


def main():
    rng, seen = random.Random(2027), set()
    for f in DIR.glob("**/secret.json"):                # games already used in this project's own quiz stay out of the pack
        seen |= {g["source"] for t in json.loads(f.read_text("utf-8"))["trials"] for g in t["games"]}
    out = {p: choose(rng, p, seen) for p in GAMES}
    flat = [(p, k, g | dict(real=k == "real")) for p, d in out.items() for k, v in d.items() for g in v]
    ev = evaluations([g for _, _, g in flat])
    who = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["game_id", "white", "black", "year"]).set_index("game_id")
    done = {p: dict(real=[], engine=[]) for p in GAMES}
    for (p, k, g), e in zip(flat, ev):
        note = moments(p, g, e)
        r = who.loc[g["source"]] if g.pop("real") else None
        note["title"] = f"{r.white.split(',')[0]} against {r.black.split(',')[0]}, {int(r.year)}" if r is not None else ""
        done[p][k].append(g | dict(note=note))
    PACK.write_text(json.dumps(done, separators=(",", ":"), ensure_ascii=False), "utf-8")
    print({p: {k: len(v) for k, v in d.items()} for p, d in done.items()}, f"{PACK.stat().st_size / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
