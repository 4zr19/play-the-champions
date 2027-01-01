"""Stockfish evaluation of every position of selected games. Resumable.

Games come in a fixed order that interleaves players and same-era controls, so
stopping at any time leaves a balanced random sample.
"""
from __future__ import annotations

import argparse
import ctypes
import os
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from queue import Queue

import chess
import chess.engine

from .names import ROOT, cfg, players

OUT = ROOT / "data/interim/evals"
FAST = ("blitz", "rapid", "bullet", "correspondence")


def on_battery() -> bool:
    """True when a laptop is running unplugged (Windows only, otherwise False)."""
    class Status(ctypes.Structure):
        _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("pct", ctypes.c_ubyte), ("sys", ctypes.c_ubyte),
                    ("life", ctypes.c_ulong), ("full", ctypes.c_ulong)]
    try:
        st = Status()
        return bool(ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(st))) and st.ac == 0
    except AttributeError:
        return False


def keep_awake(on: bool):
    try:        # ES_CONTINUOUS | ES_SYSTEM_REQUIRED: the screen may still turn off
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)
    except AttributeError:
        pass


def full_speed(pid: int) -> bool:
    """Let one of our own processes use the fast cores, but always after the user's programs.

    Windows moves background work to the slow efficiency cores while the user is busy. This turns that
    off for the process and lowers its priority instead, so foreground programs still go first.
    """
    class State(ctypes.Structure):
        _fields_ = [("version", ctypes.c_ulong), ("control", ctypes.c_ulong), ("state", ctypes.c_ulong)]
    try:
        k = ctypes.windll.kernel32
        k.OpenProcess.restype = ctypes.c_void_p
        h = ctypes.c_void_p(k.OpenProcess(0x0200, False, pid))          # may set information, nothing else
        st = State(1, 1, 0)                                             # execution speed throttling: explicitly off
        ok = bool(h) and bool(k.SetProcessInformation(h, 4, ctypes.byref(st), ctypes.sizeof(st))) and bool(k.SetPriorityClass(h, 0x4000))
        if h:
            k.CloseHandle(h)
        return ok
    except AttributeError:
        return False


def wait_for_power():
    """Hold long work while the laptop is unplugged. Call it often: it costs microseconds when plugged in."""
    if not getattr(wait_for_power, "fast", False):
        wait_for_power.fast = full_speed(os.getpid()) or True
    if "STYLEENGINE_IGNORE_BATTERY" in os.environ:         # tests are short
        return
    if on_battery():
        keep_awake(False)
        while on_battery():
            time.sleep(10)
    keep_awake(True)


def next_window(start: str, minutes: float, now: datetime) -> tuple[datetime, datetime]:
    """The current nightly window if we are inside it, otherwise the next one."""
    h, m = map(int, start.split(":"))
    a = now.replace(hour=h, minute=m, second=0, microsecond=0) - timedelta(days=1)
    while a + timedelta(minutes=minutes) <= now:
        a += timedelta(days=1)
    return a, a + timedelta(minutes=minutes)


def power_guard(stop: threading.Event):
    """Hold the PC awake only while plugged in. The request belongs to this thread."""
    while not stop.is_set():
        keep_awake(not on_battery())
        stop.wait(15)
    keep_awake(False)


def queue(c: dict) -> pd.DataFrame:
    import pandas as pd
    """(game_id, group) in processing order. Serious games only."""
    g = pd.read_parquet(ROOT / "data/processed/games.parquet")
    g = g[~g.online & ~g.time_class.isin(FAST) & (g.event_kind == "normal") & ~g.versus_computer & (g.plies >= 20) & ~g.parse_error]
    parts = []
    for p, w in c["player_window"].items():
        lo, hi = players()[p]["era"]
        m = (g.w_target.eq(p) | g.b_target.eq(p))
        inn = g[m & g.year.between(lo, hi)]
        out = g[m & ~g.year.between(lo, hi)]
        parts += [(f"player:{p}", inn, 0), (f"player:{p}", out, 1)]
    for w, (lo, hi) in c["windows"].items():
        m = g.w_target.isna() & g.b_target.isna() & g.year.between(lo, hi)
        parts.append((f"control:{w}", g[m], 0))
    rows = []
    for name, d, tier in parts:
        ids = sorted(d.game_id)
        random.Random(f"{c['seed']}-eval-{name}-{tier}").shuffle(ids)
        rows += [(i, name, tier, k) for k, i in enumerate(ids)]
    q = pd.DataFrame(rows, columns=["game_id", "group", "tier", "k"]).sort_values(["tier", "k", "group"])
    return q.drop_duplicates("game_id").reset_index(drop=True)


def _score(info, turn):
    wdl = info["wdl"].pov(turn)
    s = info["score"].pov(turn)
    return round(wdl.expectation(), 4), (s.score() if not s.is_mate() else None), s.mate()


def eval_game(eng, moves: list[str], c: dict, gid: str) -> list[dict]:
    b, rows = chess.Board(), []
    lim = chess.engine.Limit(nodes=c["stockfish"]["nodes"])
    for ply in range(len(moves) + 1):
        r = dict(game_id=gid, ply=ply)
        if b.is_checkmate():
            r |= dict(e1=0.0, mate1=0)
        elif b.is_stalemate() or b.is_insufficient_material():
            r |= dict(e1=0.5, cp1=0)
        else:
            infos = eng.analyse(b, lim, multipv=c["stockfish"]["multipv"], game=gid)
            for i, inf in enumerate(infos, 1):
                r[f"e{i}"], r[f"cp{i}"], r[f"mate{i}"] = _score(inf, b.turn)
                r[f"m{i}"] = inf["pv"][0].uci() if inf.get("pv") else None
        rows.append(r)
        if ply < len(moves):
            b.push_uci(moves[ply])
    return rows


COLS = ["game_id", "ply"] + [f"{k}{i}" for i in (1, 2, 3) for k in ("e", "cp", "mate", "m")]


def run(minutes: float, workers: int, max_games: int | None = None, allow_battery: bool = False, start: str | None = None, gentle: bool = False,
        only: str | None = None):
    import pandas as pd
    c = cfg()
    OUT.mkdir(parents=True, exist_ok=True)
    say = lambda x: print(f"{datetime.now():%a %H:%M:%S} {x}", flush=True)
    stop = threading.Event()
    threading.Thread(target=power_guard, args=(stop,), daemon=True).start()
    begin, end = next_window(start, minutes, datetime.now()) if start else (datetime.now(), datetime.now() + timedelta(minutes=minutes))
    blocked = lambda: not allow_battery and on_battery()
    say(f"window {begin:%a %H:%M} to {end:%a %H:%M}, on battery: {on_battery()}")
    while datetime.now() < end and (datetime.now() < begin or blocked()):
        time.sleep(15)
    if datetime.now() >= end:
        stop.set()
        say("window ended before the run could start (no charger?)")
        return

    done = set()
    for f in OUT.glob("*.parquet"):
        done |= set(pd.read_parquet(f, columns=["game_id"]).game_id)
    q = queue(c)
    if only:                                            # e.g. tal:val,test
        who, sp = only.split(":")
        g = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["game_id", "split"]).set_index("game_id").split
        q = q[(q.group == f"player:{who}") & g.reindex(q.game_id).isin(sp.split(",")).to_numpy()]
    todo = [i for i in q.game_id if i not in done][:max_games]
    mv = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["game_id", "moves"]).set_index("game_id").moves
    say(f"started with {workers} engines: queue {len(q):,}, done {len(done):,}, to do {len(todo):,}")

    def new_engine():
        e = chess.engine.SimpleEngine.popen_uci(str(ROOT / c["stockfish"]["path"]), timeout=60,
                                                   **({"creationflags": 0x40} if gentle else {}))   # Windows idle priority
        if not gentle:
            full_speed(e.transport.get_pid())
        e.configure({"Threads": 1, "Hash": c["stockfish"]["hash_mb"], "UCI_ShowWDL": True})
        return e

    pool = Queue()
    for _ in range(workers):
        pool.put(new_engine())
    t0, buf, n, bad = time.time(), [], 0, 0

    def job(gid):
        while blocked() and datetime.now() < end:
            time.sleep(15)
        if datetime.now() >= end:
            return None
        e = pool.get()
        try:
            return eval_game(e, mv[gid].split(), c, gid)
        except (chess.engine.EngineError, TimeoutError) as x:       # skip this game, replace the engine
            say(f"engine problem on {gid}: {x!r}")
            try:
                e.close()
            except Exception:
                pass
            e = new_engine()
            return []
        finally:
            pool.put(e)

    def flush():
        nonlocal buf
        if buf:
            tmp = OUT / f"tmp-{time.time_ns()}"
            pd.DataFrame(buf).reindex(columns=COLS).to_parquet(tmp)
            tmp.rename(OUT / f"ev-{time.time_ns()}.parquet")     # atomic: a crash never leaves half a file
            buf = []

    try:
        with ThreadPoolExecutor(workers) as ex:
            for f in as_completed([ex.submit(job, g) for g in todo]):
                r = f.result()
                if r is None:
                    continue
                if not r:
                    bad += 1
                    continue
                buf += r
                n += 1
                if n % 20 == 0:
                    flush()
                    say(f"{n} games, {n / (time.time() - t0) * 3600:.0f}/h")
    finally:
        flush()
        stop.set()
        while not pool.empty():
            pool.get().close()
    say(f"finished {n} games ({bad} skipped) in {(time.time() - t0) / 60:.1f} min")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=470)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--max-games", type=int)
    ap.add_argument("--allow-battery", action="store_true")
    ap.add_argument("--start", help="wait for this time of day, e.g. 22:00")
    ap.add_argument("--gentle", action="store_true", help="lowest priority, for running while the PC is in use")
    ap.add_argument("--only", help="one player's games in some splits, e.g. tal:val,test")
    a = ap.parse_args()
    run(a.minutes, a.workers, a.max_games, a.allow_battery, a.start, a.gentle, a.only)
