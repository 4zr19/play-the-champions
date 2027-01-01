"""Boards made for the look-ahead equal those python-chess makes."""
import chess
import numpy as np
import pytest
import torch

from styleengine.brain import history
from styleengine.model import load
from styleengine.movematch import WEIGHTS
from styleengine.value import describe, replies


@pytest.mark.skipif(not WEIGHTS.exists(), reason="no weights")
def test_replies_are_legal_and_boards_exact():
    net, r, B = load(WEIGHTS, "cpu").eval(), np.random.default_rng(1), []
    for s in range(6):
        b = chess.Board()
        for t in range(50):
            m = list(b.legal_moves)
            if not m:
                break
            b.push(m[r.integers(len(m))])
            if t % 6 == 5 and any(b.legal_moves):
                B.append(b.copy())
    H = np.stack([history(b) for b in B])
    o, w, h = replies(net, H, torch.zeros(1, 512), 4)
    assert np.allclose(np.bincount(o, w), 1) and set(o) == set(range(len(B)))
    for n, b in enumerate(B):
        b.castling_rights = chess.BB_CORNERS & b.rooks      # the bytes hold no castling rights
        b.castling_rights = b.clean_castling_rights()
        real = set()
        for m in list(b.legal_moves):
            b.push(m)
            real.add(history(b).tobytes())
            b.pop()
        assert all(x.tobytes() in real for x in h[o == n])
    g, v = describe(net, h[:16], torch.zeros(1, 512))
    assert g.shape == (16, 512) and torch.allclose(v.sum(1), torch.ones(16), atol=1e-4)


def test_several_heads_are_averaged():
    from styleengine.value import ValueHead, load_head
    H = [ValueHead().eval() for _ in range(3)]
    for h in H:
        torch.nn.init.normal_(h.f[-1].weight)
    g, w = torch.randn(5, 4, 512), torch.rand(5, 4, 3)
    many, one = load_head([h.state_dict() for h in H]), load_head(H[0].state_dict())
    assert torch.allclose(many(g, w), torch.stack([h(g, w) for h in H]).mean(0), atol=1e-6) and torch.equal(one(g, w), H[0](g, w))
