"""Referee for engine games. Runs engines as separate programs and trusts nothing they say.

Every move is checked for legality, every reply is timed on the referee's own
clock, and crashes, illegal moves and time losses are recorded, never retried.
"""
from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from queue import Empty, Queue

import chess
import chess.pgn
import pandas as pd

from .extract import cfg
from .names import ROOT
from .selfplay import ended


class Fault(Exception):
    pass


class Player:
    def __init__(self, cmd: list[str], options: dict, name: str):
        self.name, self.lat, self.last = name, [], []
        self.err = open(ROOT / "reports/arena_stderr.log", "a", encoding="utf8")
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err, text=True, bufsize=1, cwd=ROOT)
        self.q = Queue()
        threading.Thread(target=self._read, daemon=True).start()
        self.send("uci")
        self.wait("uciok", 30)
        for k, v in options.items():
            self.send(f"setoption name {k} value {v}")
        self.sync(90)

    def crash(self) -> Fault:
        try:
            code = self.p.wait(5)
        except subprocess.TimeoutExpired:
            code = "still running"
        return Fault(f"crash in exit code {code}, last output {self.last}")

    def _read(self):
        for line in self.p.stdout:
            self.q.put((time.perf_counter(), line.strip()))
        self.q.put((time.perf_counter(), None))

    def send(self, s: str):
        try:
            self.p.stdin.write(s + "\n")
            self.p.stdin.flush()
        except OSError:
            raise self.crash()

    def wait(self, word: str, timeout: float) -> tuple[float, str]:
        end = time.perf_counter() + timeout
        while True:
            try:
                t, line = self.q.get(timeout=max(0.001, end - time.perf_counter()))
            except Empty:
                raise Fault("no reply")
            if line is None:
                raise self.crash()
            self.last = [*self.last[-4:], line]
            if line.split()[:1] == [word]:
                return t, line

    def sync(self, timeout=30):
        self.send("isready")
        self.wait("readyok", timeout)

    def move(self, b: chess.Board, start: str, clock: dict) -> tuple[chess.Move, float]:
        self.send(f"position {start}" + (" moves " + " ".join(m.uci() for m in b.move_stack) if b.move_stack else ""))
        t0 = time.perf_counter()
        self.send("go " + " ".join(f"{k} {v}" for k, v in clock.items()))
        t, line = self.wait("bestmove", 60)
        dt = t - t0
        self.lat.append(dt)
        try:
            m = chess.Move.from_uci(line.split()[1])
        except (ValueError, IndexError):
            raise Fault(f"unreadable move {line!r}")
        if not b.is_legal(m):
            raise Fault(f"illegal move {m.uci()} in {b.fen()}")
        return m, dt

    def close(self):
        try:
            self.send("quit")
            self.p.wait(10)
        except (Fault, subprocess.TimeoutExpired):
            self.p.kill()
        self.err.close()


def play(white: Player, black: Player, opening: list[str] | str, base: float, inc: float, max_plies=600) -> dict:
    """opening: a list of moves, or a FEN to start from."""
    fen = opening if isinstance(opening, str) else None
    b = chess.Board(fen) if fen else chess.Board()
    for u in [] if fen else opening:
        b.push_uci(u)
    start = f"fen {fen}" if fen else "startpos"
    clock, low, fault, loser, end = {True: base, False: base}, base, None, None, None
    for p in (white, black):
        p.send("ucinewgame")
        p.sync()
    while (o := ended(b)) is None and len(b.move_stack) < max_plies:
        p = white if b.turn else black
        try:
            m, dt = p.move(b, start, dict(wtime=int(clock[True] * 1000), btime=int(clock[False] * 1000), winc=int(inc * 1000), binc=int(inc * 1000)))
            clock[b.turn] -= dt
            low = min(low, clock[b.turn])
            if clock[b.turn] < 0:
                raise Fault("time loss")
            clock[b.turn] += inc
        except Fault as e:
            fault, loser = str(e), b.turn
            break
        b.push(m)
    if fault:
        result, end = "0-1" if loser else "1-0", "fault"
    else:
        result, end = (o.result(), o.termination.name.lower()) if o else ("1/2-1/2", "move limit")
    return dict(white=white.name, black=black.name, result=result, end=end, fault=fault, faulty=(white if loser else black).name if fault else None,
                plies=len(b.move_stack), low_clock=round(low, 3), base=base, inc=inc, start=start, moves=" ".join(m.uci() for m in b.move_stack))


# Special-move positions: castling both ways, promotions, en passant, bare endings, near the 50-move limit.
FENS = ["r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", "n1n5/PPPk4/8/8/8/8/4Kppp/5N1N b - - 0 1",
        "8/P7/8/1k6/8/8/6Kp/8 w - - 0 1", "rnbqkbnr/ppp1p1pp/8/3pPp2/8/8/PPPP1PPP/RNBQKBNR w KQkq f6 0 3",
        "8/8/4k3/8/8/3QK3/8/8 w - - 80 120", "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1", "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1",
        "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1"]
CLOCKS = [(1.0, 0.05), (3.0, 0.0), (10.0, 0.1), (20.0, 0.2)]


def schedule(n: int, seed: int) -> list[dict]:
    """Half self-play, half against limited Stockfish; mixed clocks; openings from real master games, plus special positions."""
    r = random.Random(seed)
    g = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["moves", "split", "online"])
    pool = sorted(g[(g.split == "val") & ~g.online].moves)
    out = []
    for i in range(n):
        k = i // 2
        if i % 2 == 0:
            o = FENS[k // 4 % len(FENS)] if k % 4 == 3 else r.choice(pool).split()[: r.choice((0, 2, 4, 8))]
        base, inc = CLOCKS[k % 4]
        foe = "self" if k % 2 == 0 else ("Stockfish 1800", "Stockfish 2400")[k // 2 % 2]
        out.append(dict(i=i, opening=o, base=base, inc=inc, foe=foe, engine_white=i % 2 == 0))
    return out


def worker(jobs: Queue, out, device: str, seed: int, who: str = "Base"):
    sf = str(ROOT / cfg()["stockfish"]["path"])
    exe = [sys.executable, "-m", "styleengine.uci"]
    mk = {"us": lambda: Player(exe, dict(Device=device, Personality=who, Seed=seed), "StyleEngine"),
          "self": lambda: Player(exe, dict(Device=device, Personality=who, Seed=seed + 1000), "StyleEngine B"),
          "Stockfish 1800": lambda: Player([sf], dict(Threads=1, Hash=16, UCI_LimitStrength="true", UCI_Elo=1800), "Stockfish 1800"),
          "Stockfish 2400": lambda: Player([sf], dict(Threads=1, Hash=16, UCI_LimitStrength="true", UCI_Elo=2400), "Stockfish 2400")}
    P, lat = {}, []
    while True:
        try:
            j = jobs.get_nowait()
        except Empty:
            break
        for k in ("us", j["foe"]):
            if k not in P:
                P[k] = mk[k]()
        a, b = P["us"], P[j["foe"]]
        g = play(*((a, b) if j["engine_white"] else (b, a)), j["opening"], j["base"], j["inc"])
        out(g | dict(i=j["i"], foe=j["foe"], engine_white=j["engine_white"], device=device))
        if g["fault"]:                              # restart both, so one fault cannot hide or cause another
            for k in ("us", j["foe"]):
                lat += P[k].lat if "Style" in P[k].name else []
                P.pop(k).close()
    for p in P.values():
        lat += p.lat if "Style" in p.name else []
        p.close()
    return lat


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=200)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--device", default="auto")
    ap.add_argument("--seed", type=int, default=20261227)
    ap.add_argument("--out", default="reports/gate2_games.jsonl")
    ap.add_argument("--personality", default="Base")
    a = ap.parse_args()
    q, lock, rows, t0 = Queue(), threading.Lock(), [], time.time()
    for j in schedule(a.games, a.seed):
        q.put(j)
    f = open(ROOT / a.out, "w", encoding="utf8")

    def out(g):
        with lock:
            rows.append(g)
            f.write(json.dumps(g) + "\n")
            f.flush()
            if g["fault"] or len(rows) % 20 == 0:
                print(f"{len(rows)} games, {time.time() - t0:.0f}s" + (f"  FAULT by {g['faulty']}: {g['fault']}" if g["fault"] else ""), flush=True)

    with ThreadPoolExecutor(a.workers) as ex:
        lat = sorted(x for r in ex.map(lambda k: worker(q, out, a.device, a.seed % 10**6 + k, a.personality), range(a.workers)) for x in r)
    f.close()
    print(f"\n{len(rows)} of {a.games} games in {time.time() - t0:.0f}s; faults: {Counter((g['faulty'], g['fault'].split(' in ')[0]) for g in rows if g['fault']) or 'none'}")
    print("endings:", dict(Counter(g["end"] for g in rows)))
    print(f"engine moves {len(lat):,}; reply time median {1000 * lat[len(lat) // 2]:.0f} ms, 99% {1000 * lat[int(.99 * len(lat))]:.0f} ms, worst {1000 * lat[-1]:.0f} ms")
    for foe in ("Stockfish 1800", "Stockfish 2400"):
        r = [{"1-0": 1, "0-1": 0}.get(g["result"], .5) if g["engine_white"] else {"1-0": 0, "0-1": 1}.get(g["result"], .5) for g in rows if g["foe"] == foe]
        if r:
            print(f"score v {foe}: {sum(r)}/{len(r)}")


if __name__ == "__main__":
    main()
