"""Book mixing, vetoes, behaviour and game bookkeeping, with a stand-in network."""
import chess
import numpy as np
import pytest

from styleengine import behaviour, selfplay
from styleengine.brain import Brain, Choice, history
from styleengine.guard import Guard
from styleengine.moves import encode_board
from styleengine.names import ROOT

SF = (ROOT / "tools/stockfish-19").exists()


def test_history_bytes_match_encoder():
    b = chess.Board()
    for u in "e2e4 c7c5 g1f3 d7d6 d2d4 c5d4 f3d4 g8f6 b1c3 a7a6".split():
        b.push_uci(u)
        bits = np.unpackbits(history(b).reshape(8, 12, 8), axis=2, bitorder="little").reshape(96, 64).T
        assert np.array_equal(bits, encode_board(b))


@pytest.mark.skipif(not SF, reason="no Stockfish")
def test_guard_vetoes_only_unlikely_blunders():
    b = chess.Board("rnbqkbnr/pppppp1p/6p1/8/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2")        # Qh5 loses the queen to a pawn
    mv = list(b.legal_moves)
    bad, good = chess.Move.from_uci("d1h5"), chess.Move.from_uci("d2d4")

    def ask(p_bad, accept):
        p = np.zeros(len(mv))
        p[mv.index(bad)], p[mv.index(good)] = p_bad, 1 - p_bad
        c = Choice(bad, p_bad, "policy")
        c.dist = (mv, p)
        g = Guard(dict(prob=.25, nodes=5000, accept=[1, 1, 1] + [accept] * 4))
        g([b], [c], [np.random.default_rng(0)])
        g.close()
        return c
    v = ask(.05, 0)
    assert v.move == good and v.vetoed[0][0] == bad and v.vetoed[0][1] > .1
    assert ask(.05, 1).move == bad and ask(.6, 0).move == bad       # accepted by the table; a likely, human blunder is left alone
    assert b.fen().startswith("rnbqkbnr/pppppp1p")


def test_behaviour_shapes_and_limits():
    x, y = behaviour.x_resign(np.array([.1, .3]), np.array([.1, .4]), np.array([60, 80])), behaviour.x_draw(np.array([.5]), np.array([.5]), np.array([60]), np.array([20]))
    assert x.shape == (2, behaviour.SHAPE["resign"]) and y.shape == (1, behaviour.SHAPE["draw"])
    h = behaviour.Behaviour([0, 5, 0, 0, 0], [10] + [0] * 6)
    assert h.resigns(.02, .02, 60) > .9 and h.resigns(.6, .6, 60) == 0 and h.draws(.5, .5, chess.Board()) > .9 and h.draws(.95, .9, chess.Board()) == 0


class Random:
    def choose(self, boards, rngs):
        return [Choice(r.choice(list(b.legal_moves)), .1, "policy") for b, r in zip(boards, rngs)]


def test_selfplay_records_are_legal_and_complete():
    G = selfplay.play(Random(), Random(), 12, 3, max_plies=120, log=lambda *a, **k: None)
    assert [g["i"] for g in G] == list(range(12))
    for g in G:
        b = chess.Board()
        for u in g["moves"].split():
            b.push_uci(u)
        o = b.outcome(claim_draw=True)
        assert (o.result() if o else "1/2-1/2") == g["result"]
        assert len(g["source"].split()) == sum((t % 2 == 0) == g["a_white"] for t in range(g["plies"]))


def test_a_free_queen_is_noticed_even_if_he_would_not_think_of_it():
    """With a judge that only counts material; the network itself has random weights."""
    import torch
    from styleengine.model import PolicyNet
    torch.manual_seed(0)
    net = PolicyNet()
    torch.nn.init.normal_(net.gab, std=.02)
    s = torch.zeros(512)
    br = Brain(dict(net=net.state_dict(), styles={"Prime": s, "opponent Prime": s}, temperature=.5), device="cpu")

    class Count(torch.nn.Module):
        start = 0

        def forward(self, x):
            return self.v[:len(x)]
    br.judge, br.notice = Count(), .1
    b = chess.Board("4k3/8/8/3q4/4P3/8/PPPP1PPP/4K3 w - - 0 1")
    worth = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}
    P = br.policy([b])[0]
    v = []
    for m in P[0][0]:
        b.push(m)
        d = sum(worth[q.piece_type] * (1 if q.color == b.turn else -1) for q in b.piece_map().values())
        v.append(d / 4.)
        b.pop()
    br.judge.v = torch.tensor(v)
    take = P[0][0].index(chess.Move.from_uci("e4d5"))
    six = np.array([i for i in range(len(v)) if i != take][:6])
    assert list(br.noticed([b], P, [six])[0]) == [take]
    assert not len(br.noticed([b], P, [np.r_[six[:5], take]])[0])           # already among his candidates: nothing to add


def test_the_shortlist_length_is_a_setting():
    """Only the moves on it may change their logits; without the setting it holds six."""
    import torch
    from styleengine.model import PolicyNet
    torch.manual_seed(0)
    net = PolicyNet()
    torch.nn.init.normal_(net.gab, std=.02)
    s, b = torch.zeros(512), chess.Board()
    for given, n in (({}, 6), ({"shortlist": 12}, 12)):
        br = Brain(dict(net=net.state_dict(), styles={"Prime": s, "opponent Prime": s}, temperature=.5, looks=2, calculation=50., **given), device="cpu")
        before, after = br.policy([b])[0][0][1], br.logits([b])[0][0][1]
        rest = np.argsort(-before)[n:]
        assert np.array_equal(before[rest], after[rest]) and np.abs(before - after).max() > 1e-6
        assert abs(np.logaddexp.reduce(before) - np.logaddexp.reduce(after)) < 1e-6


def test_draw_rules_from_before_the_early_draw_feature_still_work():
    old = [-1., -1., -1., 0., 0., -2., -2.]
    a, z = behaviour.Behaviour([0.] * 5, old), behaviour.Behaviour([0.] * 5, old + [-9.])
    b = chess.Board()
    assert a.draws(.5, .5, b) > 0 and z.draws(.5, .5, b) < a.draws(.5, .5, b) * .01         # the new weight only counts before move 25
