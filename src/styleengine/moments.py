"""One or two moves of a game that show a player's style, found by measurement and not by taste.

Only things that clearly set the player apart from other masters of his time count (reports/*_style.json). A game without any of them is called untypical.
"""
from __future__ import annotations

import glob
from concurrent.futures import ThreadPoolExecutor
from queue import Queue

import chess
import chess.engine
import pandas as pd
import pyarrow.dataset as ds

from .evaluate import OUT, eval_game, full_speed
from .features import BLUNDER, GOOD, activity, attackers_near_king, heavy_minor, losses, material, sacrifices
from .names import ROOT, cfg

# What to look for, the most telling first, and what to say when none of it happens.
LOOK = {"tal": (("sac", "bold", "pawn", "aim"), "There is no clear sacrifice, and his pieces do not gather around the enemy king"),
        "nezhmetdinov": (("storm", "sac", "bold", "pawn", "aim"), "No pawns or pieces rush at the king, and there is no clear sacrifice"),
        "fischer": (("sac", "precise", "grind"), "He never had to find the one good move, and there is no clear sacrifice"),
        "kasparov": (("active", "sac", "storm"), "His pieces never clearly dominate the board, and there is no clear sacrifice"),
        "carlsen": (("grind", "precise", "pawn"), "It is not a long game won late, and nothing hung on a single move")}
START = 16                                              # the first eight moves are openings learned by heart


def found(moves: list[str], me: bool, score: float, ev: list[dict]) -> dict[str, list[tuple]]:
    """Every measured moment of his: kind -> [(weight, ply, sentence)]."""
    b, L, out = chess.Board(), losses(moves, ev), {k: [] for k in ("sac", "bold", "pawn", "precise", "storm", "aim", "active", "grind")}
    diff, capt, storms, level, seen = [0], [], [], None, -99
    for t, u in enumerate(moves):
        m, mine, late = chess.Move.from_uci(u), b.turn == me, t >= START
        capt.append(0 if b.is_castling(m) else b.piece_type_at(m.to_square) or (chess.PAWN if b.is_en_passant(m) else 0))
        end, quiet = heavy_minor(b) <= 6, L[t] is not None and L[t] < GOOD
        before = attackers_near_king(b, me) if mine else 0
        if mine and late and quiet:
            e, back = ev[t], len(b.move_stack) and b.peek().to_square == m.to_square
            if e.get("e2") is not None and e["e2"] == e["e2"] and e["m1"] == u and e["e1"] - e["e2"] >= .3 and .3 < e["e1"] < .95 and not b.is_check() and not back:
                out["precise"].append((e["e1"] - e["e2"], t, "The only good move in this position, and he finds it."))
        if mine and late and not end and b.queens and b.piece_type_at(m.from_square) == chess.PAWN:
            k, r = chess.square_file(b.king(not me)), chess.square_rank(m.to_square)
            if (r if me else 7 - r) >= 3 and abs(chess.square_file(m.to_square) - k) <= 1 and k in (0, 1, 2, 5, 6, 7):
                storms.append(t)
        b.push(m)
        diff.append(material(b, me) - material(b, not me))
        if mine and late and quiet and not end:
            n, a, z = attackers_near_king(b, me), activity(b, me), activity(b, not me)
            if n >= 3 and n > before:
                out["aim"].append((n, t, f"Now {n} of his pieces aim at the squares around the enemy king."))
            if a - z >= 20 and t > seen + 1:
                out["active"].append((a - z, t, f"His pieces can reach {a} squares, his opponent's only {z}."))
        if end and mine and ev[t].get("e1") is not None:
            level = t if level is None and .35 <= ev[t]["e1"] <= .65 else level
    if len(storms) >= 3:
        out["storm"].append((len(storms), storms[-1], f"One of {len(storms)} pawn moves straight at the enemy king."))
    for s in sacrifices(diff, capt, me, len(moves), score == 1, strict=True):
        t, n = s["ply"], s["size"]
        if t < START or L[t] is None or ev[t]["e1"] < .15 or L[t] >= BLUNDER:
            continue
        what = "a pawn" if n == 1 else "about two pawns' worth" if n == 2 else "a piece's worth" if n <= 4 else "a rook's worth or more"
        w = n + (s["regained_ply"] is None) / 2
        if L[t] < GOOD:
            out["pawn" if n == 1 else "sac"].append((w, t, f"Gives up {what}, and it is sound."))
        else:
            out["bold"].append((w, t, f"Gives up {what}. Stockfish calls it risky."))
    if score == 1 and level is not None and len(moves) >= 90:
        for t in range(level, len(moves)):
            if (t % 2 == 0) == me and ev[t + 1].get("e1") is not None and 1 - ev[t + 1]["e1"] >= .8:
                out["grind"].append((1, t, f"Few pieces are left and the game was still level at move {level // 2 + 1}. From here he is winning."))
                break
    return out


def moments(player: str, g: dict, ev: list[dict]) -> dict:
    moves, kinds = g["moves"].split(), LOOK[player][0]
    have, b, picks = found(moves, g["white"], g["score"], ev), chess.Board(), []
    for k in kinds:
        for w, t, text in sorted(have[k], reverse=True)[:1]:
            if len(picks) < 2 and all(abs(t - p["ply"]) > 2 for p in picks):
                picks.append(dict(ply=t, text=text))
    for t, u in enumerate(moves):
        for p in picks:
            if p["ply"] == t:
                p["move"] = f"{t // 2 + 1}{'.' if t % 2 == 0 else '...'} {b.san(chess.Move.from_uci(u))}"
        b.push_uci(u)
    picks.sort(key=lambda p: p["ply"])
    return dict(typical=bool(picks), moves=picks, why=None if picks else f"Not typical of him. {LOOK[player][1]}.")


def evaluations(games: list[dict], workers=6) -> list[list[dict]]:
    """Stockfish's judgements of every position: looked up where they exist, made now where not."""
    real = [g["source"] for g in games if g["real"]]
    t = ds.dataset(glob.glob(str(OUT / "ev-*.parquet"))).to_table(filter=ds.field("game_id").isin(real)).to_pandas() if real else pd.DataFrame(columns=["game_id"])
    for v in {g["source"].split()[0] for g in games if not g["real"]}:
        want = [f"{v}-{g['source'].split()[1]}" for g in games if g["source"].startswith(v + " ")]
        x = ds.dataset(glob.glob(str(ROOT / f"data/processed/gate/{v}/ev-*.parquet"))).to_table(filter=ds.field("game_id").isin(want)).to_pandas()
        t = pd.concat([t, x.assign(game_id=x.game_id.str.replace("-", " ", n=1))]) if len(x) else t
    have = {i: d.drop_duplicates("ply").sort_values("ply").to_dict("records") for i, d in t.groupby("game_id")}
    have = {i: [{k: None if v != v else v for k, v in r.items()} for r in d] for i, d in have.items()}
    todo = [g for g in games if len(have.get(g["source"], ())) != len(g["moves"].split()) + 1]
    if todo:
        c, q = cfg(), Queue()
        for _ in range(min(workers, len(todo))):
            e = chess.engine.SimpleEngine.popen_uci(str(ROOT / c["stockfish"]["path"]), timeout=60)
            full_speed(e.transport.get_pid())
            e.configure({"Threads": 1, "Hash": 64, "UCI_ShowWDL": True})
            q.put(e)

        def one(g):
            e = q.get()
            try:
                return g["source"], eval_game(e, g["moves"].split(), c, g["source"])
            finally:
                q.put(e)
        with ThreadPoolExecutor(q.qsize()) as ex:
            have |= dict(ex.map(one, todo))
        while not q.empty():
            q.get().close()
    return [have[g["source"]] for g in games]
