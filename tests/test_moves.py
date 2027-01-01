import random

import chess
import numpy as np

from styleengine.moves import N_MOVES, decode_move, encode_board, encode_move, planes

FENS = [chess.STARTING_FEN, "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
        "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R b KQkq - 0 1",
        "rnbqkbnr/ppp1pppp/8/8/3pP3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 3",
        "n1n5/PPPk4/8/8/8/8/4Kppp/5N1N b - - 0 1", "n1n5/PPPk4/8/8/8/8/4Kppp/5N1N w - - 0 1"]


def boards():
    r = random.Random(1)
    for f in FENS:
        for _ in range(8):
            b = chess.Board(f)
            while not b.is_game_over() and len(b.move_stack) < 120:
                yield b
                b.push(r.choice(list(b.legal_moves)))


def test_every_legal_move_round_trips_uniquely():
    kinds = set()
    for b in boards():
        ms = list(b.legal_moves)
        ix = [encode_move(m, b.turn) for m in ms]
        assert len(set(ix)) == len(ix) and all(0 <= i < N_MOVES for i in ix)
        assert [decode_move(i, b.turn) for i in ix] == ms
        for m in ms:
            kinds |= {("castle", b.turn)} if b.is_castling(m) else {("ep", b.turn)} if b.is_en_passant(m) else {(m.promotion, b.turn)}
    need = {(k, c) for k in ("castle", "ep", chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT) for c in (True, False)}
    assert need <= kinds                # the test really covered every special move for both colours


def test_flip_is_a_colour_mirror():
    for b in boards():
        m = b.mirror()
        assert np.array_equal(planes(b), planes(m)) and planes(b).sum() == len(b.piece_map())
        assert {encode_move(x, b.turn) for x in b.legal_moves} == {encode_move(x, m.turn) for x in m.legal_moves}


def test_history_layout():
    b = chess.Board()
    assert np.array_equal(encode_board(b), np.tile(planes(b), 8))
    b.push_uci("e2e4")
    b.push_uci("c7c5")
    x = encode_board(b)
    assert x.shape == (64, 96) and np.array_equal(x[:, -12:], planes(b)) and np.array_equal(x[:, :12], planes(chess.Board()))
    assert np.array_equal(encode_board(b, history=False), np.tile(planes(b), 8))
    assert len(b.move_stack) == 2       # the caller's board is untouched
