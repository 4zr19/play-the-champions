// Whole games, a player with a quick look against random moves, to catch errors up to the last move. ?who=tal&games=3
import { Board, uci } from "./engine/chess.js";
import { Player, Shared, divide } from "./engine/player.js";
const say = (x) => { document.getElementById("out").textContent += x + "\n"; };
addEventListener("unhandledrejection", (e) => say("ERROR " + (e.reason.stack || e.reason)));
const q = new URLSearchParams(location.search), who = q.get("who") || "tal", most = +(q.get("games") || 3), tal = await Player.load(await Shared.load("data"), who), end = performance.now() + 45000; let games = 0;
while (performance.now() < end && games < most) {
  const b = new Board(), side = games % 2 ? -1 : 1, line = []; let why = "time";
  while (performance.now() < end) {
    const L = b.legal(); if (!L.length) { why = b.check() ? `mate, ${b.turn === side ? "player lost" : "player won"}` : "stalemate"; break; }
    if (b.tooFew() || b.half >= 100 || b.repeated(3)) { why = "draw"; break; }
    let m = L[Math.floor(Math.random() * L.length)];
    if (b.turn === side) { const c = await tal.choose(b.copy(), { plan: divide(200, tal.own) }); const s = c.p.reduce((a, x) => a + x, 0); if (!L.includes(c.move) || Math.abs(s - 1) > 1e-6 || !(c.score >= 0 && c.score <= 1)) throw new Error("bad answer " + uci(c.move) + " " + s); m = c.move; }
    line.push(b.san(m)); b.push(m);
  }
  games++; say(`${who} game ${games}: ${why} after ${line.length} moves: ${line.slice(-8).join(" ")}`);
}
say("DONE");
