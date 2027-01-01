"""GPU batches must equal what the engine itself computes from a board."""
import chess
import numpy as np
import pandas as pd
import pytest

from styleengine.moves import encode_board, encode_move
from styleengine.names import ROOT
from styleengine.posdata import DIR, Positions

pytestmark = pytest.mark.skipif(not (DIR / "pos.npz").exists(), reason="positions not built")


def test_batches_match_boards():
    P = Positions("cpu")
    mv = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["game_id", "moves"]).set_index("game_id").moves
    r = np.random.default_rng(0)
    ix = np.concatenate([r.integers(0, len(P.move), 150), np.flatnonzero(P.ply < 4)[:20]])
    X, M, Y = P.take(ix)
    for x, m, y, i in zip(X, M, Y, ix):
        g, t = P.games.iloc[P.game[i]], int(P.ply[i])
        b, u = chess.Board(), mv[g.game_id].split()
        for k in u[:t]:
            b.push_uci(k)
        assert np.array_equal(x.numpy(), encode_board(b).astype(np.float32))
        assert set(np.flatnonzero(~m.numpy())) == {encode_move(k, b.turn) for k in b.legal_moves}
        assert int(y) == encode_move(chess.Move.from_uci(u[t]), b.turn) and P.white[i] == b.turn
        assert P.split[i] == {"train": 0, "val": 1, "test": 2}[g.split]
