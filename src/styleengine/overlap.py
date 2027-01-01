"""Second duplicate pass: compare the positions reached, not names or move order."""
from __future__ import annotations

from collections import Counter, defaultdict
from difflib import SequenceMatcher
from multiprocessing import Pool

from .leakage import _keys

FAMILY = 8          # shared positions after move 10 that force two games into one split


def similar_names(a: str, b: str) -> bool:
    if not a or not b:
        return False
    s, l = sorted((a, b), key=len)
    return (len(s) >= 4 and l.startswith(s)) or SequenceMatcher(None, a, b).ratio() >= 0.65


def shared(games: list[tuple[str, bool, str]], workers: int = 6) -> list[tuple[int, int, int, float]]:
    """games: (moves, target is White, target id). Returns (i, j, shared positions, share of the shorter game)."""
    with Pool(workers) as p:
        K = p.map(_keys, [(m, w) for m, w, _ in games], chunksize=200)
    inv = defaultdict(set)
    for i, ks in enumerate(K):
        for k in ks:
            inv[(games[i][2], games[i][1], k)].add(i)
    n = Counter()
    for v in inv.values():
        if 1 < len(v) <= 40:
            v = sorted(v)
            for x in range(len(v)):
                for y in range(x):
                    n[(v[y], v[x])] += 1
    return [(i, j, c, c / min(len(set(K[i])), len(set(K[j])))) for (i, j), c in n.items() if c >= 5]


def same_game(n: int, share: float, names_alike: bool, years_close: bool, far: bool, vague: bool) -> bool:
    if far or not (years_close or (vague and share >= 0.9 and n >= 15)):
        return False
    if names_alike:
        return (n >= 7 and share >= 0.6) or n >= 20
    return n >= 25 and share >= 0.75
