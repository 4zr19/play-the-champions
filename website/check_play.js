// Lets a player think about the positions in data/check/<player>_normal.json and compares him with the original. ?who=tal&from=0&to=24&looks=384
import { Board, uci } from "./engine/chess.js";
import { Player, Shared, divide } from "./engine/player.js";
const say = (x) => { document.getElementById("out").textContent += x + "\n"; }, q = new URLSearchParams(location.search), who = q.get("who") || "tal";
addEventListener("unhandledrejection", (e) => say("ERROR " + (e.reason.stack || e.reason)));
const get = async (k) => { const r = await fetch(`data/check/${who}_${k}.json`); return r.ok ? r.json() : []; };
export const apart = (a, b) => Object.keys(a).reduce((s, k) => s + Math.abs(a[k] - b[k]), 0) / 2;      // how much probability sits on other moves: 0 to 1
const first = (p) => Object.keys(p).reduce((a, b) => (p[b] > p[a] ? b : a)), most = (a, b) => Math.max(...Object.keys(a).map((k) => Math.abs(a[k] - (b[k] ?? NaN))));
const normal = await get("normal"), full = await get("full");
const shared = await Shared.load("data"), tal = await Player.load(shared, who);
say(`${who}, card ${shared.dev.card.vendor} ${shared.dev.card.architecture}, ${shared.dev.half ? 16 : 32} bits`);
await tal.choose(new Board(), { plan: { shortlist: 2, looks: 1, focus: null } });
const all = (window.results = []);
for (let i = +(q.get("from") || 0); i < Math.min(normal.length, +(q.get("to") || 99)); i++) {
  const r = normal[i], f = full[i], b = new Board();
  for (const u of r.moves) b.push(b.legal().find((m) => uci(m) === u));
  tal.nodes = 0;
  const t = performance.now(), c = await tal.choose(b, { plan: q.has("looks") ? divide(+q.get("looks"), tal.own) : tal.own }), s = (performance.now() - t) / 1000, p = Object.fromEntries(c.moves.map((m, k) => [uci(m), c.p[k]])), calc = Object.fromEntries(c.top.map((k, n) => [uci(c.moves[k]), c.calc[n]]));
  const o = { i, ply: r.moves.length, same: first(p) === first(r.p), apart: apart(p, r.p), noise: f ? apart(f.p, r.p) : NaN, noiseSame: f ? first(f.p) === first(r.p) : null, apartFull: f ? apart(p, f.p) : NaN, calc: most(calc, r.calc), calcNoise: f ? most(f.calc, r.calc) : NaN, seconds: s, positions: tal.nodes, browser: p };
  all.push(o);
  say(`${String(i).padStart(2)} ply ${String(o.ply).padStart(3)}  first move ${first(p)} ${o.same ? "same" : "original " + first(r.p)}  apart ${o.apart.toFixed(3)} (rounding alone ${o.noise.toFixed(3)}, to full ${o.apartFull.toFixed(3)})  calculation ${o.calc.toFixed(3)} (${o.calcNoise.toFixed(3)})  ${s.toFixed(1)} s, ${tal.nodes} positions`);
}
const m = (k) => all.reduce((a, o) => a + o[k], 0) / all.length;
say(`same first move ${all.filter((o) => o.same).length} of ${all.length}, rounding alone ${all.filter((o) => o.noiseSame).length}; apart ${m("apart").toFixed(3)}, rounding alone ${m("noise").toFixed(3)}, to full ${m("apartFull").toFixed(3)}; ${m("seconds").toFixed(1)} s a move`);
say("DONE");
