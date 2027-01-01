import io

import chess
import chess.pgn
import pytest

from styleengine.features import game_features, losses, material, sacrifices


def uci(pgn):
    return [m.uci() for m in chess.pgn.read_game(io.StringIO(pgn)).mainline_moves()]


# Morphy v Duke Karl / Count Isouard, 1858
OPERA = uci("1.e4 e5 2.Nf3 d6 3.d4 Bg4 4.dxe5 Bxf3 5.Qxf3 dxe5 6.Bc4 Nf6 7.Qb3 Qe7 8.Nc3 c6 9.Bg5 b5 10.Nxb5 cxb5 "
            "11.Bxb5+ Nbd7 12.O-O-O Rd8 13.Rxd7 Rxd7 14.Rd1 Qe6 15.Bxd7+ Nxd7 16.Qb8+ Nxb8 17.Rd8# 1-0")


def test_opera_game():
    w, b = game_features(OPERA, True, 1.0), game_features(OPERA, False, 0.0)
    assert w["sac_n"] >= 1 and b["sac_n"] == 0
    assert w["own_long"] == 1 and w["opp_castling"] == 0
    assert w["own_moves"] == 17 and b["own_moves"] == 16 and w["plies"] == 33


def test_equal_trades_and_quick_recapture_are_not_sacrifices():
    g = uci("1.e4 e5 2.Nf3 Nc6 3.Bb5 a6 4.Bxc6 dxc6 5.O-O f6 6.d4 exd4 7.Nxd4 c5 8.Nb3 Qxd1 9.Rxd1 Bd7 10.Bf4 O-O-O 11.Nc3 b6 *")
    assert game_features(g, True, None)["sac_n"] == 0 and game_features(g, False, None)["sac_n"] == 0


def test_gambit_pawn_kept_is_a_pawn_sacrifice():
    g = uci("1.e4 e5 2.d4 exd4 3.c3 dxc3 4.Bc4 cxb2 5.Bxb2 d6 6.Nf3 Nc6 7.O-O Be6 8.Bxe6 fxe6 9.Qb3 Qd7 10.Nc3 O-O-O *")
    f = game_features(g, True, None)
    assert f["sac_any"] == 1 and f["sac_piece"] == 0


def test_loss_is_from_the_movers_side():
    ev = [dict(e1=.5, m1="e2e4"), dict(e1=.6, m1="e7e5"), dict(e1=.9, m1="x")]
    assert losses(["d2d4", "f7f6"], ev) == pytest.approx([.1, .5])
    assert losses(["e2e4", "f7f6"], ev)[0] == 0


def test_strict_count_sees_through_unfinished_exchanges():
    def line(pgn, me):
        b, diff, capt = chess.Board(), [0], []
        for u in uci(pgn):
            m = chess.Move.from_uci(u)
            capt.append(b.piece_type_at(m.to_square) or int(b.is_en_passant(m)))
            b.push(m)
            diff.append(material(b, me) - material(b, not me))
        return diff, capt, me, len(capt), True
    def offers(x, strict):
        return [(s["ply"], s["size"]) for s in sacrifices(*x, strict=strict)]
    # 20.g4 starts exchanges that win the piece back on the very last move
    x = line("1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Bxc6 dxc6 7. Nc3 Nd7 8. d4 Bf6 9. Be3 O-O 10. Qd2 Re8 11. Rad1 exd4 12. Bxd4 Qe7 13. e5 Nxe5 14. Bxe5 Bxe5 15. Nxe5 Bf5 16. Nd3 Qf6 17. Qf4 Re7 18. Rfe1 Rae8 19. Rxe7 Rxe7 20. g4 Bxd3 21. Qxf6 gxf6 22. Rxd3 1-0", True)
    assert 38 in dict(offers(x, False)) and 38 not in dict(offers(x, True))
    # 32...Kf6 comes in the middle of a queen exchange; 35...Rxf5 really gives up rook for bishop
    x = line("1. d4 Nf6 2. c4 e6 3. Nf3 b6 4. Nc3 Bb4 5. Bg5 Bb7 6. e3 h6 7. Bh4 g5 8. Bg3 Ne4 9. Qc2 Bxc3+ 10. bxc3 Nxg3 11. hxg3 Qf6 12. g4 Bxf3 13. gxf3 Qxf3 14. Rg1 Nc6 15. Bd3 Qf6 16. Be4 Rd8 17. Qe2 Na5 18. Rb1 d5 19. cxd5 exd5 20. Bd3 Kf8 21. Rg3 Kg7 22. Rf3 Qe6 23. Rf5 Nc6 24. c4 Ne7 25. Re5 Qd6 26. Qf3 c6 27. Kf1 f6 28. c5 bxc5 29. Rb7 fxe5 30. dxe5 Qxe5 31. Qf5 Qxf5 32. Rxe7+ Kf6 33. Bxf5 Kxe7 34. e4 Rhf8 35. Ke2 Rxf5 36. gxf5 Kf6 37. exd5 Rxd5 0-1", False)
    assert 63 in dict(offers(x, False)) and dict(offers(x, True)).get(69) == 2 and 63 not in dict(offers(x, True))
