"""Player value model: what makes a move his choice over the plausible moves he passed over.

For each of his moves the master network proposes up to K candidates. Each resulting
position is described by the frozen network, and a small network learns to raise the
chosen one above the rest. At play time the score is added to the policy (one ply), or
taken after the opponent's likely replies (two plies).
"""
from __future__ import annotations

import chess
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from .moves import HISTORY, decode_move, encode_move

K = 6


class ValueHead(nn.Module):
    """Features of the position after the move, seen by the opponent, to a preference score."""

    def __init__(self, dim=512, hidden=64, dropout=0.3):
        super().__init__()
        self.f = nn.Sequential(nn.LayerNorm(dim + 3), nn.Dropout(dropout), nn.Linear(dim + 3, hidden), nn.GELU(), nn.Dropout(dropout), nn.Linear(hidden, 1))
        nn.init.zeros_(self.f[-1].weight), nn.init.zeros_(self.f[-1].bias)

    def forward(self, g, wdl):
        return self.f(torch.cat([g, wdl], -1)).squeeze(-1)


class Heads(nn.Module):
    """The average of several heads."""

    def __init__(self, heads):
        super().__init__()
        self.heads = nn.ModuleList(heads)

    def forward(self, g, wdl):
        return torch.stack([h(g, wdl) for h in self.heads]).mean(0)


def load_head(z):
    """z: the weights of one head, or a list of them."""
    H = []
    for w in z if isinstance(z, list) else [z]:
        H.append(ValueHead())
        H[-1].load_state_dict(w)
    return (H[0] if len(H) == 1 else Heads(H)).eval()


def after(planes_bytes: np.ndarray, move: int) -> np.ndarray:
    """The 96-byte board after a move, seen by the opponent. Input is seen by the mover."""
    b = chess.Board(None)
    bits = planes_bytes.reshape(12, 8)
    for c in range(2):
        for p in range(6):
            for s in chess.scan_forward(int.from_bytes(bits[c * 6 + p].tobytes(), "little")):
                b.set_piece_at(s, chess.Piece(p + 1, c == 0))
    m = decode_move(move, True)
    piece = b.piece_type_at(m.from_square)
    if piece == chess.PAWN and chess.square_file(m.from_square) != chess.square_file(m.to_square) and not b.piece_at(m.to_square):
        b.remove_piece_at(m.to_square - 8)                              # en passant
    if piece == chess.KING and abs(m.to_square - m.from_square) == 2:   # castling moves the rook too
        r, t = (7, 5) if m.to_square > m.from_square else (0, 3)
        b.remove_piece_at(r)
        b.set_piece_at(t, chess.Piece(chess.ROOK, True))
    b.remove_piece_at(m.from_square)
    b.set_piece_at(m.to_square, chess.Piece(m.promotion or piece, True))
    return pack(b, False)


def pack(b: chess.Board, white_view: bool) -> np.ndarray:
    o = "little" if white_view else "big"
    return np.frombuffer(b"".join(b.pieces_mask(p, c).to_bytes(8, o) for c in (white_view, not white_view) for p in chess.PIECE_TYPES), np.uint8)


@torch.inference_mode()
def describe(net, hist, style, rating=2800., batch=2048, bits=torch.arange(8, dtype=torch.uint8)):
    """hist (N, 8, 96) bytes, oldest first. Returns pooled features, loss/draw/win and move logits' inputs."""
    G, V = [], []
    dev = style.device
    for i in range(0, len(hist), batch):
        h = torch.as_tensor(hist[i:i + batch], device=dev)
        x = ((h.unsqueeze(-1) >> bits.to(dev)) & 1).flatten(3).view(len(h), HISTORY * 12, 64).transpose(1, 2).float()
        e = torch.full((len(h),), rating, device=dev)
        with torch.autocast(dev.type, torch.bfloat16, enabled=dev.type == "cuda"):
            f = net.features(x, e, e, style[i:i + batch] if len(style) > 1 else style.expand(len(h), -1))
            g = net.last(f.mean(1))
            v = net.value(F.relu(net.value_hid(g)))
        G.append(g.half()), V.append(v.float().softmax(1))
    return torch.cat(G), torch.cat(V)


def _board(bits: np.ndarray) -> chess.Board:
    """96 bytes seen by the mover, as a board with White to move. Castling is assumed possible if the pieces stand ready."""
    b, x = chess.Board(None), bits.reshape(12, 8)
    for c in range(2):
        for p in range(6):
            for s in chess.scan_forward(int.from_bytes(x[c * 6 + p].tobytes(), "little")):
                b.set_piece_at(s, chess.Piece(p + 1, c == 0))
    b.castling_rights = chess.BB_CORNERS & b.rooks
    b.castling_rights = b.clean_castling_rights()
    return b


@torch.inference_mode()
def replies(net, hist, style, R=4, rating=2800., batch=2048):
    """The opponent's R likeliest legal replies. Returns owner index, weight (sums to 1 per owner) and the new histories."""
    dev, bits = style.device, torch.arange(8, dtype=torch.uint8, device=style.device)
    O, W, H = [], [], []
    for i in range(0, len(hist), batch):
        h = torch.as_tensor(hist[i:i + batch], device=dev)
        x = ((h.unsqueeze(-1) >> bits) & 1).flatten(3).view(len(h), HISTORY * 12, 64).transpose(1, 2).float()
        e = torch.full((len(h),), rating, device=dev)
        with torch.autocast(dev.type, torch.bfloat16, enabled=dev.type == "cuda"):
            p, _ = net(x, e, e, style[i:i + batch] if len(style) > 1 else style.expand(len(h), -1))
        p = p.float().cpu().numpy()                     # illegal moves were masked in training, so they must be here too
        for n in range(len(h)):
            last = hist[i + n, -1]
            ok = np.array([encode_move(m, True) for m in _board(last).legal_moves], int)
            if not len(ok):                 # mate or stalemate: keep the position itself
                O.append(i + n), W.append(1.), H.append(hist[i + n])
                continue
            l = p[n, ok]
            top = np.argsort(-l)[:R]
            q = np.exp(l[top] - l[top].max())
            for u, w in zip(ok[top], q / q.sum()):
                O.append(i + n), W.append(w), H.append(np.concatenate([hist[i + n, 1:], after(last, int(u))[None]]))
    return np.array(O), np.array(W, np.float32), np.stack(H)
