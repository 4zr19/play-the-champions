"""Move and board encoding for the policy network.

Everything is seen from the side to move: for Black the board is flipped
top to bottom and colours are swapped, so the mover always plays up the board.

Move index: from*64 + to, then 256 promotions (rank 7 to rank 8 only) ordered
by from-file, to-file, and queen, rook, bishop, knight.
"""
from __future__ import annotations

import chess
import numpy as np

N_MOVES = 4096 + 256
HISTORY = 8
_PROMO = (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT)
_PIX = {p: i for i, p in enumerate(_PROMO)}


def encode_move(m: chess.Move, turn: chess.Color) -> int:
    f, t = (m.from_square, m.to_square) if turn else (m.from_square ^ 56, m.to_square ^ 56)
    if m.promotion:
        return 4096 + ((f & 7) * 8 + (t & 7)) * 4 + _PIX[m.promotion]
    return f * 64 + t


def decode_move(i: int, turn: chess.Color) -> chess.Move:
    if i >= 4096:
        r = i - 4096
        f, t, p = 48 + r // 32, 56 + r // 4 % 8, _PROMO[r % 4]
    else:
        f, t, p = i // 64, i % 64, None
    return chess.Move(f, t, p) if turn else chess.Move(f ^ 56, t ^ 56, p)


def planes(b: chess.Board, white_view: bool | None = None) -> np.ndarray:
    """(64, 12) piece planes: own pawn to king, then the opponent's."""
    me = b.turn if white_view is None else white_view
    bb = np.array([b.pieces_mask(p, c) for c in (me, not me) for p in chess.PIECE_TYPES], dtype="<u8")
    bits = np.unpackbits(bb.view(np.uint8).reshape(12, 8), axis=1, bitorder="little")      # (12, 64), a1 first
    if not me:
        bits = bits.reshape(12, 8, 8)[:, ::-1].reshape(12, 64)
    return bits.T


def stack_planes(hist: list[np.ndarray]) -> np.ndarray:
    """Oldest first, current position last; a short history repeats its oldest board."""
    hist = hist[-HISTORY:]
    return np.concatenate([hist[0]] * (HISTORY - len(hist)) + hist, axis=1)


def encode_board(b: chess.Board, history: bool = True) -> np.ndarray:
    """(64, 96) input. Each past board is seen by the side that was to move then, as the network was trained."""
    out, c = [planes(b)], b.copy(stack=HISTORY - 1) if history else None
    while history and c.move_stack:
        c.pop()
        out.append(planes(c))
    return stack_planes(out[::-1])
