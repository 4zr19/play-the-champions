import random
import re

import pytest

import styleengine.index_pgn as ix


def _pgn(n):
    r = random.Random(1)
    return "\n".join(
        f'[Event "E{i}"]\n[White "W{i}"]\n[Black "Bø{i}"]\n\n1. e4 {"e5 2. Nf3 " * r.randrange(30)}*\n' for i in range(n))


@pytest.mark.parametrize("chunk", [97, 1000, 1 << 20])
@pytest.mark.parametrize("parts", [1, 7, 40])
def test_every_game_once_with_right_offset(tmp_path, monkeypatch, chunk, parts):
    monkeypatch.setattr(ix, "CHUNK", chunk)
    p = tmp_path / "a.pgn"
    data = _pgn(200).encode()
    p.write_bytes(data)
    b = [len(data) * i // parts for i in range(parts + 1)]
    seen = []
    for i in range(parts):
        for off, g in ix._iter_games(str(p), b[i], b[i + 1]):
            assert data[off:off + len(g)] == g
            seen.append(int(re.match(rb'\[Event "E(\d+)"', g)[1]))
    assert sorted(seen) == list(range(200))
