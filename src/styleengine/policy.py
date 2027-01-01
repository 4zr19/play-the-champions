"""Move probabilities for one position, on the GPU or the CPU."""
from __future__ import annotations

import chess
import numpy as np
import torch

from .model import load
from .moves import encode_board, encode_move


class Policy:
    def __init__(self, weights, device: str = "auto"):
        self.weights = weights
        self.device = ("cuda" if torch.cuda.is_available() else "cpu") if device == "auto" else device
        self.net = load(weights, self.device)
        self(chess.Board(), 2800, 2800)          # warm-up, so the first real move is fast

    @torch.inference_mode()
    def __call__(self, b: chess.Board, own: float, opp: float) -> tuple[list[chess.Move], np.ndarray, np.ndarray]:
        """Legal moves, their logits, and (win, draw, loss) for the side to move."""
        moves = list(b.legal_moves)
        x = torch.from_numpy(encode_board(b)).to(self.device).float().unsqueeze(0)
        e = lambda v: torch.tensor([float(v)], device=self.device)
        p, v = self.net(x, e(own), e(opp))
        p = p[0].double().cpu().numpy()[[encode_move(m, b.turn) for m in moves]]
        if not np.isfinite(p).all():
            raise FloatingPointError("network returned invalid numbers")
        return moves, p, torch.softmax(v[0].double(), 0).cpu().numpy()[::-1]


def softmax(x: np.ndarray, t: float = 1.0) -> np.ndarray:
    z = np.exp((x - x.max()) / t)
    return z / z.sum()


def choose(logits: np.ndarray, temperature: float, rng: np.random.Generator) -> int:
    """Temperature 0 plays the likeliest move."""
    return int(logits.argmax()) if temperature < 0.01 else int(rng.choice(len(logits), p=softmax(logits, temperature)))
