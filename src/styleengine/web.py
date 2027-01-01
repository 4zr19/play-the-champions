"""The whole app in the browser: the board, Guess the Player (/quiz) and the hidden opponent (/hidden). Everything stays on this computer.

python -m styleengine.web [--port 8765] [--no-browser]
The engine runs as its own process and is spoken to in UCI, exactly as a chess program would.
"""
from __future__ import annotations

import argparse
import datetime
import json
import random
import re
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import chess
import chess.pgn
import chess.svg
import yaml

from .names import ROOT

FILES = Path(__file__).parent / "web_files"
CLOCKS = {"none": None, "5+3": (300., 3.), "15+10": (900., 10.), "30+20": (1800., 20.)}       # seconds each, and seconds added per move
THINKING = ("own", "384", "0")                          # his tested setting, a quick look, pure instinct
VARIETY = ("own", "0", "0.5", "1")


class Player:
    """The engine process. Started again by itself if it ever dies."""

    def __init__(self, device="auto"):
        self.p, self.options, self.device = None, {}, device
        self.sent, self.lock = {}, threading.RLock()    # options the process already has
        self.game = None                                # the game it thought about last

    def send(self, line: str):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()

    def until(self, word: str) -> list[str]:
        out = []
        for line in self.p.stdout:
            out.append(line.strip())
            if line.startswith(word):
                return out
        raise RuntimeError("the engine stopped")

    def alive(self) -> bool:
        return self.p is not None and self.p.poll() is None

    def start(self):
        with self.lock:
            self._start()

    def _start(self):
        if not self.alive():
            self.sent = {}
            (ROOT / "reports").mkdir(exist_ok=True)
            log = open(ROOT / "reports/web_engine.log", "w", encoding="utf-8")
            self.p = subprocess.Popen([sys.executable, "-m", "styleengine.uci"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=log, text=True, encoding="utf-8", cwd=ROOT)
            log.close()
            self.send(f"setoption name Device value {self.device}")
        if self.sent != self.options:
            self.sent = dict(self.options)
            for k, v in self.sent.items():
                self.send(f"setoption name {k} value {v}")
        self.send("isready")
        self.until("readyok")

    def move(self, moves: list[str], clock: str = "") -> dict:
        self.start()
        self.send("position startpos moves " + " ".join(moves) if moves else "position startpos")
        self.send("go" + clock)
        out = self.until("bestmove")
        seen = [re.match(r"info string (\S+) chance ([\d.]+)% \((\w+)\)", l) for l in out]
        cp = next((int(m[1]) for l in out if (m := re.search(r"score cp (-?\d+)", l))), 0)
        return dict(move=out[-1].split()[1], thoughts=[(m[1], float(m[2]), m[3]) for m in seen if m],
                    score=1 / (1 + 10 ** (-cp / 400)), resigns="info string would resign here" in out, draw="info string offers a draw" in out)

    def new_game(self):
        self.start()
        self.send("ucinewgame")

    def close(self):
        if self.alive():
            self.p.stdin.close()                        # end of input: the engine shuts itself and Stockfish down
            try:
                self.p.wait(10)
            except subprocess.TimeoutExpired:
                self.p.kill()


class Game:
    """The one game on the board. The page only shows it; the rules are applied here."""

    def __init__(self, player: Player, who: str | None = None):
        self.cfg = yaml.safe_load((ROOT / "configs/engine.yaml").read_text("utf-8"))["personalities"]
        self.player, self.lock = player, threading.RLock()
        self.new(dict(who=who or next(iter(self.cfg)), color="white"))
        self.begun = False                              # the page opens with the choice of an opponent

    def new(self, a: dict):
        who, era = a.get("who", self.__dict__.get("who")), a.get("era", "Prime")
        color = a.get("color", "white")
        clock, think, vary = a.get("clock", "none"), a.get("thinking", "own"), a.get("variety", "own")
        if who not in self.cfg or era not in ("Prime", "Career") or color not in ("white", "black", "random") or clock not in CLOCKS or think not in THINKING or vary not in VARIETY:
            raise ValueError("unknown choice")
        self.you = random.choice((True, False)) if color == "random" else color == "white"
        self.who, self.era, self.board, self.result = who, era, chess.Board(), None
        self.thoughts, self.offer, self.said, self.score, self.asked = [], False, "", .5, -99
        self.view = None                                # his own view of the game, known after a move he thought about
        self.changed = dict(a) if {think, vary} != {"own"} or False in (a.get("book"), a.get("guard")) else {}
        self.options = dict(Personality=who, Era=era, SearchNodes=think, Temperature=vary, OwnBook=str(a.get("book", True) is not False).lower(),
                            BlunderGuard=str(a.get("guard", True) is not False).lower())                # takes effect before his next move
        self.clock, self.since = CLOCKS[clock], None    # since: when your clock started to run
        self.left = {c: self.clock[0] for c in (True, False)} if self.clock else None
        self.fresh = self.begun = True

    @property
    def name(self):
        return self.cfg[self.who].get("name", self.who)

    @property
    def short(self):
        return self.name.split()[-1]

    @property
    def theme(self):
        return self.who.lower() if self.cfg[self.who].get("years") else "neutral"

    def remaining(self, c: bool) -> float:
        return self.left[c] - (time.monotonic() - self.since if c == self.you and self.since is not None else 0)

    def spend(self, c: bool, seconds: float, first: bool) -> bool:
        """Take the time of one move off a clock. The first move of each side is free. True if the time has run out."""
        if not self.clock or first:
            return False
        self.left[c] -= seconds
        if self.left[c] <= 0:
            self.left[c], self.since = 0., None
            if self.board.has_insufficient_material(not c):
                self.result = ("1/2-1/2", "Draw: the time ran out, but the other side cannot give mate.")
            else:
                self.result = ("0-1" if c else "1-0", f"Your time ran out. {self.short} wins." if c == self.you else f"{self.short} ran out of time. You win.")
            return True
        self.left[c] += self.clock[1]
        return False

    def flag(self, a: dict):
        """The page saw your clock reach zero. Only this clock decides."""
        if self.clock and not self.result and self.since is not None and self.remaining(self.you) <= 0:
            self.spend(self.you, time.monotonic() - self.since, False)

    def finish(self):
        """End the game if the rules say so."""
        b = self.board
        if b.is_checkmate():
            self.result = ("0-1" if b.turn else "1-0", "Checkmate. " + (f"{self.short} wins." if b.turn == self.you else "You win."))
        else:
            for over, why in ((b.is_stalemate(), "stalemate"), (b.is_insufficient_material(), "neither side can give mate"),
                              (b.is_repetition(3), "the position came up three times"), (b.is_fifty_moves(), "fifty moves without a capture or pawn move")):
                if over:
                    self.result = ("1/2-1/2", f"Draw: {why}.")
                    break

    def move(self, a: dict):
        if self.result or self.board.turn != self.you:
            raise ValueError("it is not your move")
        m = chess.Move.from_uci(str(a.get("move")))
        if m not in self.board.legal_moves:
            raise ValueError("that move is not legal")
        if self.clock and self.spend(self.you, time.monotonic() - self.since if self.since is not None else 0., self.since is None):
            return
        self.since = None
        self.board.push(m)
        self.offer, self.said = False, ""
        self.finish()

    def reply(self, a: dict):
        if self.result or self.board.turn == self.you:
            return
        moves, clock = [m.uci() for m in self.board.move_stack], ""
        if self.clock:
            w, b = (max(1, int(1000 * self.left[c])) for c in (True, False))
            clock = f" wtime {w} btime {b} winc {int(1000 * self.clock[1])} binc {int(1000 * self.clock[1])}"
        with self.player.lock:                          # one engine for all games: one thinks at a time
            self.player.options = self.options
            if self.switch():
                self.player.new_game()
                self.fresh, self.player.game = False, self
            t = time.monotonic()
            r = self.player.move(moves, clock)
            t = time.monotonic() - t
        if self.spend(not self.you, t, len(moves) < 2):
            return
        self.score, self.view = r["score"], None if any(s == "book" for _, _, s in r["thoughts"]) else r["score"]
        if r["resigns"]:
            self.thoughts = []
            self.result = ("1-0" if self.you else "0-1", f"{self.short} resigns. You win.")
            return
        self.thoughts = [dict(san=self.board.san(chess.Move.from_uci(u)), chance=p, book=s == "book", played=u == r["move"]) for u, p, s in r["thoughts"]]
        self.board.push_uci(r["move"])
        self.offer = r["draw"]
        self.finish()
        self.offer &= self.result is None
        if self.clock and not self.result and self.board.ply() >= 2:
            self.since = time.monotonic()

    def switch(self) -> bool:
        """The engine has to start on this game, or come back to it from another one."""
        return self.fresh or self.player.game is not self

    def takeback(self, a: dict):
        if len(self.board.move_stack) <= (not self.you):
            raise ValueError("there is no move to take back")
        if self.clock and min(self.left.values()) <= 0:
            raise ValueError("the time has run out")
        if self.since is not None:
            self.left[self.you] = self.remaining(self.you)
        self.board.pop()
        while self.board.turn != self.you:
            self.board.pop()
        self.result, self.thoughts, self.offer, self.said, self.view = None, [], False, "", None
        self.since = time.monotonic() if self.clock and self.board.ply() >= 2 else None

    def resign(self, a: dict):
        if not self.result:
            self.result, self.offer = ("0-1" if self.you else "1-0", f"You resigned. {self.short} wins."), False

    def draw(self, a: dict):
        """Take his offer, or make one. How often he said yes when asked is not in game records, so this is a plain rule:
        yes when he is worse, or when the game is level and long enough to be fizzling out; and he can be asked every ten moves."""
        if self.result or self.board.turn != self.you:
            raise ValueError("offer a draw on your own move")
        n = self.board.ply()
        if self.offer:
            self.result = ("1/2-1/2", "Draw agreed.")
        elif n - self.asked < 20 and self.asked >= 0 and n >= self.asked:
            self.said = f"{self.short} has just declined. Ask again later."
        elif n >= 20 and (self.score < .42 or (self.score < .55 and (n > 80 or chess.popcount(self.board.occupied) < 14))):
            self.result = ("1/2-1/2", f"{self.short} accepts. Draw agreed.")
        else:
            self.asked, self.said = n, f"{self.short} declines the draw."
        self.offer = False

    def state(self) -> dict:
        b = chess.Board()
        rows, sans, moves = [b.board_fen()], [], []
        checks = [None]
        for m in self.board.move_stack:
            sans.append(b.san(m))
            b.push(m)
            rows.append(b.board_fen())
            moves.append(m.uci())
            checks.append(chess.square_name(b.king(b.turn)) if b.is_check() else None)
        mine = b.turn == self.you and not self.result
        if self.result and self.since is not None:      # the clocks stop with the game
            self.left[self.you], self.since = self.remaining(self.you), None
        return dict(who=self.who, name=self.name, short=self.short, era=self.era, you="w" if self.you else "b", turn="w" if b.turn else "b",
                    positions=rows, moves=moves, sans=sans, checks=checks, legal=[m.uci() for m in b.legal_moves] if mine else [],
                    result=self.result, offer=self.offer, said=self.said, thoughts=self.thoughts, begun=self.begun, theme=self.theme, chance=self.view, changed=bool(self.changed),
                    eraname=self.cfg[self.who].get("eras", {}).get(self.era, ""),
                    clock=dict(you=max(0., self.remaining(self.you)), he=self.left[not self.you], running=self.since is not None) if self.clock else None,
                    players=[dict(id=k, name=v.get("name", k), years=v.get("years", ""), about=v.get("about", ""), eras=v.get("eras", {})) for k, v in self.cfg.items()])

    def actions(self) -> dict:
        """What the page may ask for. Each answers with the state of the game."""
        return dict(new=self.new, move=self.move, reply=self.reply, takeback=self.takeback, resign=self.resign, draw=self.draw, flag=self.flag)

    def pgn(self) -> str:
        g = chess.pgn.Game.from_board(self.board)
        names = ("You", self.name + " (engine)")
        g.headers.update(Event="Game against the style engine", Site="Local", Date=datetime.date.today().strftime("%Y.%m.%d"), Round="-",
                         White=names[not self.you], Black=names[self.you], Result=self.result[0] if self.result else "*")
        return str(g) + "\n"


def handler(games: dict, port: int, answers=None, states=None):
    """games: address -> game. answers: actions with an answer of their own. states: further things to ask for."""
    hosts = {f"{h}:{port}" for h in ("127.0.0.1", "localhost")}
    pages = {"/": ("index.html", "text/html"), "/hidden": ("index.html", "text/html"), "/quiz": ("blind.html", "text/html"),
             "/board.js": ("board.js", "text/javascript"), "/blind.js": ("blind.js", "text/javascript"), "/board.css": ("board.css", "text/css"), "/blind.css": ("blind.css", "text/css")}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def out(self, code: int, body, kind="application/json", **head):
            body = (json.dumps(body) if kind == "application/json" else body).encode()
            self.send_response(code)
            for k, v in {"Content-Type": kind + "; charset=utf-8", "Content-Length": len(body), "Cache-Control": "no-store",
                         "Content-Security-Policy": "default-src 'self'; style-src 'self'; script-src 'self'; frame-ancestors 'none'",
                         "X-Content-Type-Options": "nosniff", **{k.replace("_", "-"): v for k, v in head.items()}}.items():
                self.send_header(k, str(v))
            self.end_headers()
            self.wfile.write(body)

        def allowed(self) -> bool:                      # other websites open in the browser must not reach the game
            origin = self.headers.get("Origin")
            return self.headers.get("Host") in hosts and (origin is None or origin.removeprefix("http://") in hosts)

        def do_GET(self):
            if not self.allowed():
                return self.out(403, dict(error="not allowed"))
            path = self.path.split("?")[0]
            at, what = path.rsplit("/", 1)
            game = games.get(at)
            if game and what == "state":
                with game.lock:
                    return self.out(200, game.state())
            if path in (states or {}):
                return self.out(200, states[path]())
            if game and what == "game.pgn":
                with game.lock:
                    return self.out(200, game.pgn(), "application/x-chess-pgn", Content_Disposition='attachment; filename="my game.pgn"')
            if m := re.fullmatch(r"/pieces/([wb])([KQRBNP])\.svg", path):
                g = chess.svg.PIECES[m[2] if m[1] == "w" else m[2].lower()]
                return self.out(200, f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 45 45">{g}</svg>', "image/svg+xml")
            name = pages.get(path)
            if name is None:
                return self.out(404, dict(error="not found"))
            self.out(200, (FILES / name[0]).read_text("utf-8"), name[1])

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(min(n, 10000))
            at, what = self.path.rsplit("/", 1) if "/" in self.path else ("?", "")
            game = games.get(at)
            act = game.actions().get(what) if game else None
            if not self.allowed() or self.headers.get("Content-Type") != "application/json" or n > 10000:
                self.close_connection = True
                return self.out(403, dict(error="not allowed"))
            own = (answers or {}).get(self.path)
            if act is None and own is None:
                return self.out(404, dict(error="not found"))
            try:
                a = json.loads(raw or b"{}")
                if not isinstance(a, dict):
                    raise ValueError("expected an object")
                if own:
                    return self.out(200, own(a))
                with game.lock:
                    act(a)
                    return self.out(200, game.state())
            except ValueError as e:
                self.out(400, dict(error=str(e)))
            except (RuntimeError, OSError) as e:
                self.out(500, dict(error=f"{e}. Details are in reports/web_engine.log"))

        def log_message(self, *a):
            pass

    return Handler


class Server(ThreadingHTTPServer):
    allow_reuse_address = False                         # on Windows reuse would let two servers share the port
    daemon_threads = True


def serve(port=8765, device="auto", who=None, folder=None) -> tuple[Server, Game]:
    from . import blind
    test = blind.Test(folder or blind.DIR)
    player = Player(device)
    s = Server(("127.0.0.1", port), BaseHTTPRequestHandler)
    s.game, s.hidden, s.test = Game(player, who), blind.Hidden(player, test), test
    s.RequestHandlerClass = handler({"": s.game, "/hidden": s.hidden}, s.server_address[1], test.answers_to(), {"/test": test.show})
    return s, s.game


def running(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/state", timeout=2) as r:
            return "positions" in json.load(r)
    except (OSError, ValueError):
        return False


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-browser", action="store_true")
    a = p.parse_args()
    url = f"http://127.0.0.1:{a.port}/"
    if running(a.port):
        print("Already running. Opening the board.")
        return a.no_browser or webbrowser.open(url)
    s, game = serve(a.port)

    def warm():                                         # load him while the page opens
        try:
            game.player.start()
        except (RuntimeError, OSError):
            pass                                        # the page reports it at his first move

    threading.Thread(target=warm, daemon=True).start()
    print(f"Play the Champions is at {url}\n\nKeep this window open while you play. Close it to stop.", flush=True)
    if not a.no_browser:
        webbrowser.open(url)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        game.player.close()


if __name__ == "__main__":
    main()
