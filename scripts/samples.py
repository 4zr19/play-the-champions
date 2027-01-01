"""Chooses three sample games per player from the test games: samples/<Player>.pgn.

  python scripts/samples.py

The rule is the same for all five:
  1 and 2  one win as White and one as Black: the one with the most telling moves (measured, see moments.py), if none of his moves
           threw away more than WORST
  3        drawn by lot from the games he did not win
At first a win had to be free of any blunder. That shut out nearly all of Tal's wins with a clear sacrifice, so it was loosened once, for everybody.
Games used in Guess the Player are left out, so nothing here gives an answer away.
"""
import json
import random

import chess
import chess.pgn
import pandas as pd

from styleengine.blind import DIR, GAMES, NAMES, pack
from styleengine.features import losses
from styleengine.moments import LOOK, evaluations, found, moments
from styleengine.names import ROOT

WORST = .30                                             # of a point, by Stockfish
ENDS = {"resignation": "{} resigns.", "agreed draw": "Draw agreed.", "checkmate": "Checkmate.", "threefold_repetition": "Draw: the position came up three times.",
        "stalemate": "Draw by stalemate.", "insufficient_material": "Draw: too few pieces are left to win."}


def style(player: str, g: dict, ev: list) -> tuple:
    """How clearly the game shows him: the kinds of telling moves it has, the most typical of him counting most, then how strong they are."""
    have = found(g["moves"].split(), g["white"], g["score"], ev)
    kinds = LOOK[player][0]
    return sum(2 ** (len(kinds) - i) for i, k in enumerate(kinds) if have[k]), max((w for k in kinds[:2] for w, *_ in have[k]), default=0)


def write(player: str, n: int, g: dict, ev: list, how: str) -> chess.pgn.Game:
    x, him = chess.pgn.Game(), f"{NAMES[player]} (engine)"
    note = moments(player, g, ev)
    for k, v in dict(Event=f"Sample game {n}: played by engines, not a real game", Site="Test game of this project", Date="????.??.??", Round=str(n),
                     White=him if g["white"] else "Nameless master (engine)", Black="Nameless master (engine)" if g["white"] else him, Result=g["result"]).items():
        x.headers[k] = v
    x.comments, node, say = [how], x, {m["ply"]: m["text"] for m in note["moves"]}
    for t, u in enumerate(g["moves"].split()):
        node = node.add_variation(chess.Move.from_uci(u))
        node.comments = [say[t]] if t in say else []
    loser = "Black" if g["result"] == "1-0" else "White"
    node.comments = [" ".join(list(node.comments) + [ENDS[g["end"]].format(loser)])]
    return x


def main():
    used = {g["source"] for p in pack().values() for g in p["engine"]}
    for f in DIR.glob("**/secret.json"):
        used |= {g["source"] for t in json.loads(f.read_text("utf-8"))["trials"] for g in t["games"]}
    (ROOT / "samples").mkdir(exist_ok=True)
    rng = random.Random(2027)
    for player, v in GAMES.items():
        d = pd.concat(pd.read_parquet(f) for f in sorted((ROOT / f"data/processed/gate/{v}").glob(f"games_{v}_*.parquet")))
        games = [dict(moves=r.moves, white=bool(r.a_white), result=r.result, end=r.end, real=False, source=f"{v} {r.i}",
                      score=.5 if r.result == "1/2-1/2" else float((r.result == "1-0") == r.a_white)) for r in d.itertuples()]
        games = [g for g in games if g["source"] not in used]
        ev = dict(zip([g["source"] for g in games], evaluations(games)))
        clean = [g for g in games if g["score"] == 1 and not any(x is not None and x > WORST for t, x in enumerate(losses(g["moves"].split(), ev[g["source"]])) if (t % 2 == 0) == g["white"])]
        picks = [(max((g for g in clean if g["white"] == c), key=lambda g: style(player, g, ev[g["source"]])), "Chosen by measuring: of his wins with this colour, the one with the most moves typical of him.") for c in (True, False)]
        picks.append((rng.choice([g for g in games if g["score"] < 1]), "Drawn by lot from the games he did not win."))
        out = [write(player, n, g, ev[g["source"]], how) for n, (g, how) in enumerate(picks, 1)]
        (ROOT / f"samples/{NAMES[player].split()[-1]}.pgn").write_text("\n\n".join(map(str, out)) + "\n", "utf-8")
        print(f"\n{player}: {len(games)} games to choose from, {len(clean)} wins without a very big error")
        for (g, _), x in zip(picks, out):
            m = moments(player, g, ev[g["source"]])
            print("  ", "White" if g["white"] else "Black", g["result"], g["end"], (len(g["moves"].split()) + 1) // 2, "moves", g["source"], [(y["move"], y["text"]) for y in m["moves"]] or m["why"])


if __name__ == "__main__":
    main()
