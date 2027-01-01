// Compares the browser's network with the original's answers in data/check/net.json, and times it.
import * as N from "./engine/net.js";
const say = (...a) => { document.getElementById("out").textContent += a.map((x) => (typeof x === "string" ? x : JSON.stringify(x))).join(" ") + "\n"; };
const soft = (a) => { const m = Math.max(...a), e = a.map((x) => Math.exp(x - m)), s = e.reduce((p, q) => p + q, 0); return e.map((x) => x / s); };
addEventListener("unhandledrejection", (e) => say("ERROR", String(e.reason)));
let t = performance.now();
const lap = (k) => { say(k, Math.round(performance.now() - t), "ms"); t = performance.now(); };
const dev = await N.open({ half: !location.search.includes("f32") }); dev.lost.then((i) => say("LOST", i.reason, i.message));
lap(`card ${dev.card.vendor} ${dev.card.architecture}:`);
const base = await N.read("data/base"), tal = await N.read("data/tal"); lap("read");
const own = new N.Net(dev, N.personal(base.T, tal.T), tal.T.style, 2800); lap("own network built");
const master = new N.Net(dev, base.T, tal.T.opponent, 2800, base.start); lap("masters' network built");
const ref = await (await fetch("data/check/net.json")).json(), n = ref.x.length, X = new Uint32Array(ref.x.flat()); lap("reference read");
await own.run(X.slice(0, 192), { moves: true }); lap("first run (programs compiled)");
for (const [k, net] of [["net", own], ["base", master]]) {
  const o = await net.run(X, { moves: true, judge: k === "base", pooled: k === "base" }); lap(k + " run");
  let dp = 0, dv = 0, top = 0, dj = 0, dg = 0;
  for (let b = 0; b < n; b++) {
    let bi = 0, br = 0, bs = -1e9, rs = -1e9;
    for (let i = 0; i < 4352; i++) { const s = N.score(o, b, i), r = ref[k].p[b][i]; dp = Math.max(dp, Math.abs(s - r)); if (s > bs) { bs = s; bi = i; } if (r > rs) { rs = r; br = i; } }
    top += bi === br;
    const a = soft([...o.value.subarray(8 * b, 8 * b + 3)]), c = soft(ref[k].v[b]);
    for (let i = 0; i < 3; i++) dv = Math.max(dv, Math.abs(a[i] - c[i]));
    if (k === "base") { dj = Math.max(dj, Math.abs(o.verdict[8 * b] - ref.judge[b])); for (let i = 0; i < 512; i++) dg = Math.max(dg, Math.abs(o.pooled[512 * b + i] - ref.pooled[b][i])); }
  }
  say(k, { positions: n, largestMoveScoreDifference: dp, largestResultDifference: dv, sameFirstMove: top, judgeDifference: dj, pooledDifference: dg }); t = performance.now();
}
for (const m of [1, 3, 14, 64]) {
  const x = X.slice(0, 192 * m), T = [];
  for (let i = 0; i < 12; i++) { const a = performance.now(); await master.run(x, { moves: true, judge: true }); if (i > 1) T.push(performance.now() - a); }
  T.sort((a, b) => a - b); say("batch", m, "median ms", +T[5].toFixed(2));
}
say("broken:", dev.broken || "no", "DONE");
