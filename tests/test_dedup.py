import random
from datetime import date

from styleengine.dedup import Rec, cluster, families, parse_day

R = random.Random(3)


def mv(n, seed=0):
    r = random.Random(seed)
    return tuple(f"{r.choice('abcdefgh')}{r.randint(1, 8)}{r.choice('abcdefgh')}{r.randint(1, 8)}" for _ in range(n))


def rec(m, w="tal", b="x", final=None, **k):
    return Rec(w, b, tuple(m), final or str(hash(tuple(m))), **k)


def same(a, b):
    c = cluster([a, b])
    return c[0] == c[1]


A = mv(80)


def test_exact_copy_with_other_spelling_or_date_precision():
    assert same(rec(A, year=1960), rec(A, year=1960, day=date(1960, 5, 1)))
    assert same(rec(A, b="korcnoi"), rec(A, b="kortsnoi"))


def test_truncated_and_typo_copies():
    assert same(rec(A, year=1960), rec(A[:60], year=1960))
    t = list(A); t[50] = "a1a2"
    assert same(rec(A, year=1960), rec(t, year=1960))
    assert same(rec(A, b="p", year=1960), rec(A[:70], b="q", year=1960))


def test_shared_theory_is_not_a_duplicate():
    x, y = A[:36] + mv(40, 1), A[:36] + mv(40, 2)
    assert not same(rec(x, year=1987, day=date(1987, 10, 1)), rec(y, year=1987, day=date(1987, 10, 20)))
    assert not same(rec(x, b="p", year=1987), rec(y, b="q", year=1987))


def test_repeated_short_draw_in_another_event_is_kept():
    s = A[:24]
    assert not same(rec(s, year=1970, day=date(1970, 1, 1)), rec(s, year=1974, day=date(1974, 1, 1)))
    assert not same(rec(s, b="p"), rec(s, b="q"))


def test_short_game_continuing_differently_far_apart_is_kept():
    assert not same(rec(A[:24], year=1970, day=date(1970, 1, 1)), rec(A, year=1970, day=date(1970, 9, 1)))


def test_blitz_games_same_day_same_opening_are_kept():
    x, y = A[:24] + mv(30, 1), A[:24] + mv(30, 2)
    d = date(2020, 1, 1)
    assert not same(rec(x, day=d, year=2020, fast=True, round="1.1"), rec(y, day=d, year=2020, fast=True, round="1.2"))


def test_parse_day():
    assert parse_day("1960.05.??") is None and parse_day("1960.02.30") is None
    assert parse_day("1960.05.07") == date(1960, 5, 7)


def test_misdated_copy_is_merged_but_real_repeat_is_kept():
    assert same(rec(A[:30], year=1965), rec(A[:30], year=1961))
    assert same(rec(A, year=1987), rec(A[:-1], year=1984, day=date(1984, 5, 25)))
    d = A[:57]
    assert not same(rec(d, year=2020, day=date(2020, 5, 26)), rec(d, year=2021, day=date(2021, 2, 13)))


def test_repeats_share_a_family():
    x, y = rec(A[:57]), rec(A[:50] + mv(9, 5))
    f = families([x, y, rec(A[:14] + mv(60, 7))])
    assert f[0] == f[1] != f[2]
