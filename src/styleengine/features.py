"""Per-game style measurements for one side.

Every rate is stored as numerator and denominator so that confidence intervals
can be computed by resampling whole games.
"""
from __future__ import annotations

import chess

VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
OPENING_PLIES = 20          # first 10 moves are left out of move-level rates
GOOD, MISTAKE, BLUNDER = 0.05, 0.10, 0.20       # expected-score loss


def material(b: chess.Board, c: bool) -> int:
    return sum(v * chess.popcount(b.pieces_mask(p, c)) for p, v in VAL.items() if v)


def heavy_minor(b: chess.Board) -> int:
    return chess.popcount(b.occupied & ~b.pawns & ~b.kings)


def king_ring(b: chess.Board, c: bool) -> int:
    k = b.king(c)
    return chess.BB_KING_ATTACKS[k] | chess.BB_SQUARES[k]


def attackers_near_king(b: chess.Board, me: bool) -> int:
    ring, n = king_ring(b, not me), 0
    for s in chess.scan_forward(b.occupied_co[me] & ~b.pawns & ~b.kings):
        n += bool(b.attacks_mask(s) & ring)
    return n


def activity(b: chess.Board, me: bool) -> int:
    own = b.occupied_co[me]
    return sum(chess.popcount(b.attacks_mask(s) & ~own) for s in chess.scan_forward(own & ~b.pawns & ~b.kings))


def pawn_structure(b: chess.Board, me: bool) -> tuple[int, int, bool]:
    files = [chess.popcount(b.pieces_mask(chess.PAWN, me) & f) for f in chess.BB_FILES]
    iso = [bool(files[i]) and not (i and files[i - 1]) and not (i < 7 and files[i + 1]) for i in range(8)]
    return sum(n for n, x in zip(files, iso) if x), sum(max(n - 1, 0) for n in files), iso[3]


def sacrifices(diff: list[int], captured: list[int], me: bool, plies: int, won: bool = False, strict: bool = False) -> list[dict]:
    """Material given up and not regained for at least four own moves.

    diff[t] is own minus opponent material after t plies; captured[t] is the
    piece type taken by ply t (0 if none). The offer is the player's ply t.

    strict closes two gaps found in Phase 8: an offer in the middle of an exchange is compared with the balance before
    that exchange, and a recapture on the last move of the game counts. The reports up to Phase 7 were made without it.
    """
    out, last = [], -99
    start = 0 if me == chess.WHITE else 1
    for t in range(start, plies - 1, 2):
        before = diff[t]
        if strict:
            s = t
            while s and captured[s - 1]:
                s -= 1
            before = min(before, diff[s])
        if not captured[t + 1]:
            continue
        # Balance after each opponent reply, so a half-finished exchange is not
        # mistaken for regained material.
        window = diff[t + 2:t + 11:2]
        if len(window) < (2 if won else 5):     # ended too soon to know, unless it won
            continue
        if strict and t + 10 >= plies:
            window = window + [diff[-1]]
        given = before - max(window)
        if given >= 1 and t - last > 6:
            back = next((k for k in range(t + 12, min(plies, t + 41), 2) if diff[k] >= before), None)
            out.append(dict(ply=t, size=given, piece=captured[t + 1], regained_ply=back))
            last = t
    return out


def game_features(moves: list[str], me: bool, score: float | None, ev: list[dict] | None = None) -> dict:
    b = chess.Board()
    n = len(moves)
    f = dict(plies=n, games=1, own_moves=0, late_moves=0, captures=0, checks=0, pawn_moves=0, storm=0, attackers=0,
             activity=0, opp_activity=0, mid_moves=0, endgame_moves=0, endgame=0, queens_off_25=0, opp_castling=0,
             own_long=0, score=score or 0, has_score=int(score is not None), draw=int(score == .5), short_draw=int(score == .5 and n < 50),
             long_game=int(n >= 120), iso20=0, dbl20=0, iqp20=0, reached20=0)
    diff, capt = [0], []
    castled = {True: None, False: None}
    for t, u in enumerate(moves):
        m = chess.Move.from_uci(u)
        mine = b.turn == me
        cp = b.piece_type_at(m.to_square) or (chess.PAWN if b.is_en_passant(m) else 0)
        if b.is_castling(m):
            cp = 0
            castled[b.turn] = "K" if chess.square_file(m.to_square) == 6 else "Q"
        capt.append(cp)
        pt = b.piece_type_at(m.from_square)
        eg = heavy_minor(b) <= 6
        if mine:
            f["own_moves"] += 1
            f["endgame_moves"] += eg
            if t >= OPENING_PLIES:
                f["late_moves"] += 1
                f["captures"] += bool(cp)
                f["checks"] += b.gives_check(m)
                f["pawn_moves"] += pt == chess.PAWN
                if pt == chess.PAWN and not eg and b.queens:
                    r = chess.square_rank(m.to_square) if me else 7 - chess.square_rank(m.to_square)
                    ek = b.king(not me)
                    f["storm"] += r >= 3 and abs(chess.square_file(m.to_square) - chess.square_file(ek)) <= 1 and chess.square_file(ek) in (0, 1, 2, 5, 6, 7)
                if not eg and t < 80:
                    f["mid_moves"] += 1
                    f["attackers"] += attackers_near_king(b, me)
                    f["activity"] += activity(b, me)
                    f["opp_activity"] += activity(b, not me)
        b.push(m)
        diff.append(material(b, me) - material(b, not me))
        if eg:
            f["endgame"] = 1
        if t == 49:
            f["queens_off_25"] = int(not b.queens)
        if t == 39:
            f["reached20"] = 1
            i, d, q = pawn_structure(b, me)
            f["iso20"], f["dbl20"], f["iqp20"] = i, d, int(q)
    f["reached25"] = int(n >= 50)
    f["opp_castling"] = int(None not in castled.values() and castled[True] != castled[False])
    f["own_long"] = int(castled[me] == "Q")
    sac = sacrifices(diff, capt, me, n, score == 1)
    f["sac_any"], f["sac_pawn"] = int(bool(sac)), int(any(s["size"] == 1 for s in sac))
    f["sac_exchange"], f["sac_piece"] = int(any(s["size"] == 2 for s in sac)), int(any(s["size"] >= 3 for s in sac))
    f["sac_n"], f["sac_regained"] = len(sac), sum(s["regained_ply"] is not None for s in sac)
    if ev:
        f |= engine_features(moves, me, score, ev, sac, b)
    return f


def losses(moves, ev) -> list[float | None]:
    """Expected-score loss of every ply, from the mover's side."""
    out = []
    for t in range(len(moves)):
        a, z = ev[t].get("e1"), ev[t + 1].get("e1")
        if a is None or z is None:
            out.append(None)
        else:
            out.append(0.0 if ev[t].get("m1") == moves[t] else max(0.0, a - (1 - z)))
    return out


def engine_features(moves, me, score, ev, sac, _b) -> dict:
    L = losses(moves, ev)
    k = ["ev_games", "ev_moves", "loss", "top1", "inacc", "mistake", "blunder", "only_move", "tense", "swing"]
    f = {x: 0 for x in k} | {"ev_games": 1}
    for g in ("mid", "end", "win", "equal", "worse", "sharp", "calm"):
        f |= {f"n_{g}": 0, f"loss_{g}": 0.0, f"blunder_{g}": 0}
    b, best, worst = chess.Board(), 0.0, 1.0
    for t, u in enumerate(moves):
        eg = heavy_minor(b) <= 6
        e = ev[t]
        if b.turn == me and L[t] is not None:
            best, worst = max(best, e["e1"]), min(worst, e["e1"])
            forced = e.get("e2") is None or e["e2"] != e["e2"]
            if t >= OPENING_PLIES and not forced:
                gap = e["e1"] - e["e2"]
                groups = ["end" if eg else "mid", "win" if e["e1"] > .75 else "worse" if e["e1"] < .35 else "equal" if e["e1"] <= .65 else None,
                          "sharp" if gap >= .10 else "calm"]
                f["ev_moves"] += 1
                f["loss"] += L[t]
                f["top1"] += e["m1"] == u
                f["inacc"] += L[t] >= GOOD
                f["mistake"] += L[t] >= MISTAKE
                f["blunder"] += L[t] >= BLUNDER
                f["only_move"] += gap >= .10
                f["tense"] += .15 < e["e1"] < .85
                for g in groups:
                    if g:
                        f[f"n_{g}"] += 1
                        f[f"loss_{g}"] += L[t]
                        f[f"blunder_{g}"] += L[t] >= BLUNDER
        b.push_uci(u)
    f["had_win"], f["converted"] = int(best >= .85), int(best >= .85 and score == 1)
    f["was_worse"], f["saved"] = int(worst <= .25), int(worst <= .25 and (score or 0) >= .5)
    live = [s for s in sac if L[s["ply"]] is not None and ev[s["ply"]]["e1"] >= .15]
    f["esac_n"] = len(live)
    f["esac_sound"] = sum(L[s["ply"]] < GOOD for s in live)
    f["esac_risky"] = sum(GOOD <= L[s["ply"]] < BLUNDER for s in live)
    f["esac_losing"] = sum(L[s["ply"]] >= BLUNDER for s in live)
    f["esac_piece_sound"] = sum(L[s["ply"]] < GOOD and s["size"] >= 2 for s in live)
    f["esac_quiet"] = sum(L[s["ply"]] < GOOD and s["regained_ply"] is None for s in live)
    return f
