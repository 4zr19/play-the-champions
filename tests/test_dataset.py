"""Integrity checks on the real processed dataset (skipped when it is absent)."""
import pandas as pd
import pytest

from styleengine.dedup import bag_sim, lcp
from styleengine.names import ROOT, match, opponent_key, players

G, PG = ROOT / "data/processed/games.parquet", ROOT / "data/processed/player_games.parquet"
pytestmark = pytest.mark.skipif(not G.exists(), reason="dataset not built")


@pytest.fixture(scope="module")
def g():
    return pd.read_parquet(G)


@pytest.fixture(scope="module")
def pg():
    return pd.read_parquet(PG)


def test_one_split_per_game(g, pg):
    assert g.game_id.is_unique
    assert pg.groupby("game_id").split.nunique().max() == 1
    both = pg[pg.opponent_target.notna()]
    assert len(both) and (both.groupby("game_id").size() == 2).all()


def test_no_long_game_in_two_splits(g):
    x = g[g.plies >= 40]
    pair = [(t if isinstance(t, str) else opponent_key(n)) for n, t in zip(x.white, x.w_target)]
    assert x.groupby([x.moves, pd.Series(pair, index=x.index)]).split.nunique().max() == 1


def test_no_near_duplicate_across_splits(g):
    x = g[(g.w_target.notna() | g.b_target.notna()) & (g.plies >= 30)]
    k = [(a if isinstance(a, str) else opponent_key(n), b if isinstance(b, str) else opponent_key(m))
         for n, m, a, b in zip(x.white, x.black, x.w_target, x.b_target)]
    bad = 0
    for _, d in x.groupby(pd.Series([f'{a}|{b}' for a, b in k], index=x.index)):
        r = [(m.split(), s) for m, s in zip(d.moves, d.split)]
        for i in range(len(r)):
            for j in range(i):
                if r[i][1] != r[j][1] and lcp(r[i][0], r[j][0]) >= 10 and bag_sim(r[i][0], r[j][0]) >= .55:
                    bad += 1
    assert bad == 0


def test_player_fields(g, pg):
    m = pg.merge(g[["game_id", "white", "black", "year"]], on="game_id")
    for p, spec in players().items():
        d = m[m.player == p]
        y = d.year.dropna()
        assert len(d) and y.between(spec["first_year"], spec["last_year"]).all(), p
        own = d.white.where(d.colour == "white", d.black)
        assert not [n for n in own.unique() if not (match(n) or match(n, "pgnmentor"))], p
    assert (pg.groupby("player").split.value_counts(normalize=True).unstack().test.between(.09, .11)).all()


def test_no_shared_late_positions_across_splits():
    """The check that found duplicates hidden behind other spellings and move orders."""
    from styleengine import overlap
    g = pd.read_parquet(G)
    items = [(m, c == "w_target", t, s) for c in ("w_target", "b_target")
             for m, t, s, o in zip(g.moves, g[c], g.split, g.online) if isinstance(t, str) and not o]
    pairs = overlap.shared([x[:3] for x in items], workers=4)
    assert not [(i, j) for i, j, n, _ in pairs if n >= overlap.FAMILY and items[i][3] != items[j][3]]


def test_famous_sacrifices_are_detected():
    """Real queen, rook and exchange sacrifices the style profile must see."""
    import chess
    from styleengine.features import material, sacrifices
    from styleengine.names import opponent_key
    g = pd.read_parquet(G)
    for player, opp, year, me, result, size in (("nezhmetdinov", "Chernikov", 1962, True, "1-0", 6),
                                                ("nezhmetdinov", "Polugaevsky", 1958, False, "0-1", 8),
                                                ("kasparov", "Topalov", 1999, True, "1-0", 4)):
        mine, other = ("w_target", "black") if me else ("b_target", "white")
        m = g[(g.year == year) & (g[mine] == player) & (g.result == result) & (g[other].map(opponent_key) == opponent_key(opp))]
        best = 0
        for moves in m.moves:
            b, diff, cap = chess.Board(), [0], []
            for u in moves.split():
                k = chess.Move.from_uci(u)
                cap.append(0 if b.is_castling(k) else b.piece_type_at(k.to_square) or int(b.is_en_passant(k)))
                b.push(k)
                diff.append(material(b, me) - material(b, not me))
            best = max([best] + [s["size"] for s in sacrifices(diff, cap, me, len(cap), True)])
        assert best >= size, (player, opp)
