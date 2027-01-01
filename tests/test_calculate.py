"""The calculation finds short tactics, keeps the books straight and leaves the board alone."""
import chess
import numpy as np
import pytest
import torch

from styleengine.brain import history
from styleengine.calculate import Net, Tree, calculate
from styleengine.model import load
from styleengine.movematch import WEIGHTS

pytestmark = pytest.mark.skipif(not WEIGHTS.exists(), reason="no weights")


def values(fen, moves, looks=60):
    net, b = Net(load(WEIGHTS, "cpu").eval(), torch.zeros(512)), chess.Board(fen)
    T = [Tree(b, chess.Move.from_uci(m), history(b)) for m in moves]
    q = calculate(T, net, looks, at=(10,))
    assert b.fen() == fen and all(t.visits == looks and len(t.b.move_stack) == 1 for t in T)
    assert set(q) == {10, looks} and all(0 <= x <= 1 for x in q[looks])
    return q[looks]


def test_mate_and_hanging_queen():
    q = values("6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1", ["a1a8", "a1b1"])
    assert q[0] == 1 and q[1] < .95
    q = values("rnbqkbnr/pppppp1p/6p1/8/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2", ["d1h5", "d2d4"])       # the pawn takes the queen
    assert q[0] < .25 and q[1] > .4


def test_sees_mate_against_itself():
    q = values("rnbqkbnr/pppp1ppp/8/4p3/8/5P2/PPPPP1PP/RNBQKBNR w KQkq - 0 2", ["g2g4", "e2e4"])       # g4 allows Qh4 mate
    assert q[0] < .15 and q[1] > .3


def test_history_rows_match_the_encoder():
    b = chess.Board()
    for u in "e2e4 e7e5 g1f3".split():
        b.push_uci(u)
    t = Tree(b, chess.Move.from_uci("b8c6"), history(b))
    h, legal = t.descend()
    c = b.copy()
    c.push_uci("b8c6")
    assert np.array_equal(h, history(c)) and len(legal) == c.legal_moves.count()


def test_focus_goes_deeper_only_into_the_best():
    from styleengine.calculate import study

    class Flat:                                                 # every move alike, every position level
        dev = "cpu"

        def __call__(self, H, legal, owner=None):
            return [np.full(len(a), 1 / len(a)) for a in legal], np.full(len(legal), .5)
    b = chess.Board()
    mv = list(b.legal_moves)[:6]
    h = history(b)
    T = [Tree(b, m, h) for m in mv + mv]
    prior = [0, 5, 0, 4, 0, 0, 9, 0, 0, 0, 0, 8]
    q = study(T, Flat(), 4, (2, 10), [0] * 6 + [1] * 6, prior, 1.)
    assert [t.visits for t in T] == [4, 10, 4, 10, 4, 4, 10, 4, 4, 4, 4, 10]
    assert len(q) == 12 and np.allclose(q, .5)


def test_a_fresh_judge_ranks_positions_like_the_network_it_was_copied_from():
    import torch
    from styleengine.model import Judge, PolicyNet, load_judge
    torch.manual_seed(0)
    net = PolicyNet()
    torch.nn.init.normal_(net.gab, std=.02)
    net.eval()
    x, e, s = torch.randint(0, 2, (6, 64, 96)).float(), torch.full((6,), 2800.), torch.zeros(6, 512)
    j = load_judge(net, dict(start=6, judge=Judge(net, 6).state_dict()))
    with torch.no_grad():
        (p, v), (q, w) = net(x, e, e, s), net(x, e, e, s, j)
    old, w = w
    assert torch.equal(p, q) and torch.equal(v, old) and torch.allclose(w, v[:, 2] - v[:, 0], atol=1e-4)       # same moves, and at first the same verdict
