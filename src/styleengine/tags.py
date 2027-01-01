"""Infer time class, event kind and online play from PGN headers."""
from __future__ import annotations

import re

from .names import norm

_BULLET = re.compile(r"\bbullet\b|\bultra ?bullet\b|\b1m\+1spm\b|\b1\+[01]\b")
_BLITZ = re.compile(r"\bblitz|\b[35]m\+\d+spm|speed ?chess|\bspeed\b|\bbliz\b|\b5 ?min|armageddon|\bpro ?league|\b3\+2\b|titled tue")
_RAPID = re.compile(r"\brapid|\bactive|\b(15|25|30) ?min|melody amber|\bamber\b|\bquick ?play|champions chess tour|meltwater|tour final|\brapidplay|\bschnell|\bcct\b|esports|champions battle|\bshowdown\b")
_CORR = re.compile(r"\bcorr\b|correspondence|\bcorresp|\bfernschach")
_SIMUL = re.compile(r"\bsimul|\bsim\b|\bsimultan|\bs\.?imul|\bclock ?simul|\bdisplay\b|\b\d{1,3} ?b(oards?)?\b(?! ?(group|gr))")
_BLIND = re.compile(r"blindfold|\bblind\b|\bblindf")
_CONS = re.compile(r"consult|\ballies\b|tandem|\bhand.?and.?brain")
_EXH = re.compile(r"\bexhib|\bshow\b|\bfriendly|\boffhand|\bcasual|\btv\b|\btelevis|\btelechess|\bskittles")
_ONLINE = re.compile(r"chess\.com|lichess|chess24|playchess|\bicc\b|internet|\bonline\b|\bint\b|champions chess tour|meltwater|banter|tour final|"
                     r"\bspeedchess|bullet chess|pro ?league|magnus.?alireza|legends of chess|titled tue|clutch chess|ftx crypto|mrdodgy|\bwww\b|opera euro|"
                     r"skilling open|airthings|chessable masters|steinitz memorial|magnus carlsen inv|lindores abbey rapid|carlsen.?tang|katara bullet")


def _numeric_class(tc: str) -> str | None:
    m = re.fullmatch(r"(\d+)(?:\+(\d+))?", tc)
    if not m:
        m2 = re.match(r"\d+/(\d+)", tc)
        if not m2:
            return None
        base, inc = int(m2[1]), 0
        if base < 200:          # e.g. "40/100:0" is given in minutes
            base *= 60
        return "classical" if base >= 3600 else "rapid" if base >= 600 else "blitz"
    base, inc = int(m[1]), int(m[2] or 0)
    if base <= 180 and not (base in (60, 120, 180) and m[2] is None):
        base *= 60              # small numbers with an increment are minutes
    est = base + 40 * inc
    return "bullet" if est < 180 else "blitz" if est < 600 else "rapid" if est < 3600 else "classical"


def time_class(event: str, site: str, tag: str | None) -> str:
    t = f"{norm(event)} | {norm(site)}"
    # Words in the event name are more specific than the database's own tag.
    for rx, name in ((_CORR, "correspondence"), (_BULLET, "bullet"), (_BLITZ, "blitz"), (_RAPID, "rapid")):
        if rx.search(t):
            return name
    tag = (tag or "").strip()
    if tag.lower() in ("classical", "rapid", "blitz", "bullet"):
        return tag.lower()
    return (_numeric_class(tag) if tag else None) or "unknown"


def event_kind(event: str, site: str) -> str:
    t = f"{norm(event)} | {norm(site)}"
    for rx, name in ((_CONS, "consultation"), (_BLIND, "blindfold"), (_SIMUL, "simul"), (_EXH, "exhibition")):
        if rx.search(t):
            return name
    return "normal"


def is_online(event: str, site: str, year: int | None) -> bool:
    return bool((year or 0) >= 1998 and _ONLINE.search(f"{norm(event)} | {norm(site)}"))
