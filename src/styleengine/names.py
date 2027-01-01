"""Decide whether a PGN name is one of the target players."""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
_FOLD = str.maketrans({"ø": "o", "Ø": "O", "ł": "l", "Ł": "L", "đ": "d", "Đ": "D", "ß": "ss", "æ": "ae", "Æ": "Ae"})


@lru_cache(maxsize=1 << 18)
def norm(name: str | None) -> str:
    s = unicodedata.normalize("NFKD", (name or "").translate(_FOLD))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"\s+", " ", s).strip(" ,")


def cfg() -> dict:
    return yaml.safe_load((ROOT / "configs/phase1.yaml").read_text("utf-8"))


@lru_cache
def players() -> dict:
    return yaml.safe_load((ROOT / "configs/players.yaml").read_text("utf-8"))


def typical_year(player: str) -> float:
    """The year his engine is set to: the middle of the chosen years, unless stated otherwise."""
    p = players()[player]
    return float(p.get("typical_year", sum(p["era"]) / 2))


@lru_cache
def _rules():
    def comp(pats):
        return re.compile("|".join(f"(?:{p})" for p in pats)) if pats else None
    return {k: {f: comp(v.get(f)) for f in ("accept", "ambiguous", "pgnmentor")} for k, v in players().items()}


@lru_cache(maxsize=None)
def match(name: str, source: str = "gigabase") -> tuple[str, str] | None:
    """Return (player, 'accept'|'ambiguous') or None."""
    n = norm(name)
    for p, r in _rules().items():
        if r["accept"].fullmatch(n) or (source == "pgnmentor" and r["pgnmentor"] and r["pgnmentor"].fullmatch(n)):
            return p, "accept"
        if r["ambiguous"].fullmatch(n):
            return p, "ambiguous"
    return None


_COMPUTER = re.compile(r"\b(comp|computer|deep blue|deep junior|deep fritz|fritz|x3d|chess system|stockfish|genius|turbo)\b")


def is_computer(name: str) -> bool:
    return bool(_COMPUTER.search(norm(name)))


@lru_cache(maxsize=1 << 18)
def opponent_key(name: str) -> str:
    """Surname only, folded so transliterations collide more often than not."""
    n = norm(name)
    if "," in n:
        s = n.split(",")[0]
    else:
        parts = [x for x in re.split(r"[ .]+", n) if len(x) > 2]
        s = parts[-1] if parts else n
    s = re.sub(r"[^a-z]", "", s)
    for a, b in (("sch", "s"), ("sh", "s"), ("zh", "z"), ("tch", "c"), ("ch", "c"), ("kh", "h"), ("w", "v"),
                 ("y", "i"), ("j", "i"), ("ph", "f"), ("x", "ks")):
        s = s.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", s)
