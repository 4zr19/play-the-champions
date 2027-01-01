"""Group records of the same real game, by moves plus players."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date

FAR_DAYS = 45


@dataclass
class Rec:
    white: str            # folded surname key, or target id
    black: str
    moves: tuple
    final: str
    year: int | None = None
    day: date | None = None
    round: str | None = None
    result: str = "*"
    fast: bool = False    # blitz, rapid or bullet: many similar games per day


class Union:
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def join(self, a, b):
        a, b = self.find(a), self.find(b)
        if a != b:
            self.p[max(a, b)] = min(a, b)


def parse_day(s: str | None) -> date | None:
    m = re.fullmatch(r"(\d{4})\.(\d{1,2})\.(\d{1,2})", s if isinstance(s, str) else "")
    try:
        return date(int(m[1]), int(m[2]), int(m[3])) if m else None
    except ValueError:
        return None


def years_ok(a: Rec, b: Rec) -> bool:
    return a.year is None or b.year is None or abs(a.year - b.year) <= 1


def far_apart(a: Rec, b: Rec) -> bool:
    return bool(a.day and b.day and abs((a.day - b.day).days) > FAR_DAYS)


def _round(s):
    m = re.match(r"(\d+(?:\.\d+)?)", s or "")
    return m[1] if m and m[1] != "0" else None


def rounds_conflict(a: Rec, b: Rec) -> bool:
    x, y = _round(a.round), _round(b.round)
    if not x or not y:
        return False
    if "." in x and "." in y:
        return x != y
    return x.split(".")[0] != y.split(".")[0]


def lcp(a, b) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def bag_sim(a, b) -> float:
    """Shared moves by side, as a share of the longer game. Tolerates move-order typos."""
    ca, cb = Counter((i & 1, m) for i, m in enumerate(a)), Counter((i & 1, m) for i, m in enumerate(b))
    return sum((ca & cb).values()) / max(len(a), len(b), 1)


def same_exact(a: Rec, b: Rec) -> bool:
    """a and b have identical moves."""
    n = len(a.moves)
    if (a.white, a.black) == (b.white, b.black):
        # Short identical draws between the same players do happen in different events.
        if n >= 28 and not (a.day and b.day):       # one copy only carries a (wrong) year
            return True
        return (n >= 60) or not (far_apart(a, b) or not years_ok(a, b))
    share = a.white == b.white or a.black == b.black or (a.white, a.black) == (b.black, b.white)
    return (share and n >= 40) or n >= 60


def same_similar(a: Rec, b: Rec) -> bool:
    """Same two players, same colours, different move lists."""
    if a.moves == b.moves:
        return same_exact(a, b)
    s, l = sorted((a.moves, b.moves), key=len)
    if not years_ok(a, b):
        # Long and nearly identical, with at least one vague date: a misdated copy.
        return len(s) >= 40 and not (a.day and b.day) and bag_sim(s, l) >= 0.9
    if len(s) < 20:
        return False
    if a.fast and b.fast and (rounds_conflict(a, b) and len(s) < 40):
        return False
    pre = lcp(s, l)
    if pre == len(s):
        return len(s) >= 60 or not far_apart(a, b)
    if far_apart(a, b):
        return False
    if len(s) >= 30 and a.final == b.final:
        return True
    sim = bag_sim(s, l)
    if len(s) >= 30 and sim >= 0.8:
        return True
    return bool(a.day and a.day == b.day and a.result == b.result and not (a.fast or b.fast)
                and not rounds_conflict(a, b) and pre >= 16 and sim >= 0.5)


def families(recs: list[Rec]) -> list[int]:
    """Looser grouping of distinct games that repeat most of an earlier one.

    They stay separate games but must share a split, or they would leak.
    """
    u, pair = Union(len(recs)), defaultdict(list)
    for i, r in enumerate(recs):
        if len(r.moves) >= 20:
            pair[(r.white, r.black)].append(i)
    for ids in pair.values():
        for x in range(len(ids)):
            for y in range(x):
                a, b = recs[ids[x]].moves, recs[ids[y]].moves
                if lcp(a, b) >= 10 and bag_sim(a, b) >= 0.55:
                    u.join(ids[x], ids[y])
    return [u.find(i) for i in range(len(recs))]


def cluster(recs: list[Rec]) -> list[int]:
    u = Union(len(recs))
    exact = defaultdict(list)
    for i, r in enumerate(recs):
        exact[r.moves].append(i)
    for ids in exact.values():
        for x in range(len(ids)):
            for y in range(x):
                if u.find(ids[x]) != u.find(ids[y]) and same_exact(recs[ids[x]], recs[ids[y]]):
                    u.join(ids[x], ids[y])

    # One representative per (pair, moves, year, day) is enough for the fuzzy step.
    pair, head = defaultdict(dict), defaultdict(dict)
    for i, r in enumerate(recs):
        k = (r.moves, r.year, r.day)
        pair[(r.white, r.black)].setdefault(k, i)
        if len(r.moves) >= 40:
            head[r.moves[:30]].setdefault((r.white, r.black, *k), i)
    for d in pair.values():
        ids = list(d.values())
        for x in range(len(ids)):
            for y in range(x):
                a, b = ids[x], ids[y]
                if u.find(a) != u.find(b) and same_similar(recs[a], recs[b]):
                    u.join(a, b)
    # Same opening 15 moves, one shared player, opponent spelled differently.
    for d in head.values():
        ids = list(d.values())
        for x in range(len(ids)):
            for y in range(x):
                a, b = recs[ids[x]], recs[ids[y]]
                if (a.white == b.white) == (a.black == b.black) or u.find(ids[x]) == u.find(ids[y]):
                    continue
                if years_ok(a, b) and not far_apart(a, b):
                    s, l = sorted((a.moves, b.moves), key=len)
                    if lcp(s, l) == len(s) or bag_sim(s, l) >= 0.9:
                        u.join(ids[x], ids[y])
    return [u.find(i) for i in range(len(recs))]
