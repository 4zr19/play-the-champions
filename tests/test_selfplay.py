"""When a self-played game is over."""
import chess

from styleengine.selfplay import ended


def after(*moves):
    b = chess.Board()
    for u in " ".join(moves).split():
        b.push_uci(u)
    return b


def test_a_repetition_ends_the_game_only_when_it_is_on_the_board():
    there_and_back = "g1f3 g8f6 f3g1 f6g8"
    b = after(there_and_back, "g1f3 g8f6 f3g1")
    assert b.can_claim_threefold_repetition() and ended(b) is None          # Black may still play something else
    b.push_uci("f6g8")
    assert ended(b).termination == chess.Termination.THREEFOLD_REPETITION and ended(b).result() == "1/2-1/2"


def test_other_endings():
    assert ended(after("f2f3 e7e5 g2g4 d8h4")).result() == "0-1"
    assert ended(chess.Board("8/8/8/4k3/8/8/4K3/8 w - - 0 1")).result() == "1/2-1/2"
    b = chess.Board("8/8/8/4k3/8/8/4K2R/8 w - - 99 90")
    assert ended(b) is None
    b.push_uci("h2h3")
    assert ended(b).termination == chess.Termination.FIFTY_MOVES
    assert ended(chess.Board()) is None
