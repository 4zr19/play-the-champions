"""Replay saved arena games independently: legal moves, right result, clocks, coverage of special moves."""
import json
import sys
from collections import Counter

import chess
from scipy.stats import beta

G = [json.loads(l) for l in open(sys.argv[1], encoding="utf8")]
kinds, moves, bad = Counter(), 0, []
for g in G:
    b = chess.Board(g["start"][4:]) if g["start"].startswith("fen") else chess.Board()
    for u in g["moves"].split():
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            bad.append((g["i"], u))
            break
        if g["foe"] == "self" or b.turn == g["engine_white"]:
            moves += 1
            kinds["castling"] += b.is_castling(m)
            kinds["en passant"] += b.is_en_passant(m)
            if m.promotion:
                kinds["promotion to " + chess.piece_name(m.promotion)] += 1
        b.push(m)
    o = b.outcome(claim_draw=True)
    if not g["fault"] and g["end"] != "move limit" and (o is None or o.result() != g["result"]):
        bad.append((g["i"], "result"))
n, ours = len(G), sum(bool(g["fault"]) and "Style" in g["faulty"] for g in G)
print(f"{n} games, indices complete: {sorted(g['i'] for g in G) == list(range(n))}, distinct games: {len({(g['start'], g['moves']) for g in G})}")
print(f"engine moves {moves:,}; replay problems: {bad or 'none'}; engine faults {ours}, opponent faults {sum(bool(g['fault']) for g in G) - ours}")
print(f"true engine fault rate per game: below {100 * beta.ppf(.95, ours + 1, n - ours):.1f}% (95% confidence)")
print("special moves by the engine:", dict(kinds))
print("lowest clock by time control:", {c: min(g["low_clock"] for g in G if g["base"] == c) for c in sorted({g["base"] for g in G})}, "(either side)")
for foe in sorted({g["foe"] for g in G} - {"self"}):
    x = [.5 if g["result"] == "1/2-1/2" else float((g["result"] == "1-0") == g["engine_white"]) for g in G if g["foe"] == foe]
    print(f"score v {foe}: {sum(x):g}/{len(x)}")
