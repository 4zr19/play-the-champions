"""Our network against the official Maia-3 code, on the real weights."""
import importlib
import random
import sys
from collections import deque
from types import SimpleNamespace

import chess
import pytest
import torch

from styleengine.model import load
from styleengine.moves import encode_board, encode_move
from styleengine.names import ROOT

CKPT, SRC = ROOT / "models/maia3-23m/maia3-23m.pt", ROOT / "tools/maia3-src"
pytestmark = pytest.mark.skipif(not CKPT.exists() or not SRC.exists(), reason="Maia-3 not downloaded")


@pytest.fixture(scope="module")
def official():
    sys.path.insert(0, str(SRC))
    try:
        reg, uci, ds, ut = (importlib.import_module(f"maia3.{m}") for m in ("model_registry", "uci", "dataset", "utils"))
    finally:
        sys.path.remove(str(SRC))
    cfg = SimpleNamespace(device="cpu", checkpoint_path=CKPT, trust_checkpoint=False)
    reg.apply_model_config(cfg, reg.resolve_model_spec("maia3-23m"))
    cfg.device, cfg.checkpoint_path = "cpu", CKPT
    return SimpleNamespace(cfg=cfg, net=uci.load_model(cfg), ds=ds, ut=ut)


def positions():
    r, out = random.Random(3), []
    for f in (chess.STARTING_FEN, "n1n5/PPPk4/8/8/8/8/4Kppp/5N1N b - - 0 1"):
        for n in (0, 1, 5, 20, 31):
            b = chess.Board(f)
            for _ in range(n):
                if b.is_game_over():
                    break
                b.push(r.choice(list(b.legal_moves)))
            if not b.is_game_over():
                out.append(b)
    return out


def test_same_as_official(official):
    net, index = load(CKPT), {m: i for i, m in enumerate(official.ut.get_all_possible_moves())}
    X, Y = [], []
    for b in positions():
        root, hist = b.root(), deque(maxlen=8)
        hist.append(official.ds.tokenize_board(root))
        for m in b.move_stack:
            root.push(m)
            hist.append(official.ds.tokenize_board(root))
        Y.append(official.ds.get_historical_tokens(hist, official.cfg, 0., 0., 0., 0.))
        X.append(torch.from_numpy(encode_board(b)).float())
        for m in b.legal_moves:
            u = m.uci() if b.turn else official.ut.mirror_move(m.uci())
            assert index[u] == encode_move(m, b.turn)
    X, Y = torch.stack(X), torch.stack(Y)
    assert torch.equal(X, Y[:, :, :96])
    own, opp = torch.full((len(X),), 2600), torch.full((len(X),), 2400)
    with torch.no_grad():
        p, v = net(X, own, opp)
        op, ov, _ = official.net(Y, own, opp)
    assert torch.allclose(p, op, atol=2e-3) and torch.allclose(v, ov, atol=2e-3)
    assert (p.argmax(1) == op.argmax(1)).all()
