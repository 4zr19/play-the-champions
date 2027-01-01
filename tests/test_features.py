import io

import chess
import chess.pgn
import pytest

from styleengine.features import game_features, losses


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
