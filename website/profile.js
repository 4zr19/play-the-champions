// How long each kind of step takes on the graphics card. ?f32 ?plain ?n=3
import * as N from "./engine/net.js";
const say = (x) => { document.getElementById("out").textContent += x + "\n"; }, q = new URLSearchParams(location.search), n = +(q.get("n") || 3);
addEventListener("unhandledrejection", (e) => say("ERROR " + e.reason));
const dev = await N.open({ half: !q.has("f32") });
say(JSON.stringify({ n, half: dev.half }));
const base = await N.read("data/base"), tal = await N.read("data/tal"), net = new N.Net(dev, base.T, tal.T.opponent, 2800, base.start);
const X = new Uint32Array(192 * n).map(() => Math.random() * 2 ** 32 & Math.random() * 2 ** 32 & Math.random() * 2 ** 32);
for (let i = 0; i < 5; i++) await net.run(X, { moves: true, judge: true });
const T = []; for (let i = 0; i < 10; i++) { const a = performance.now(); await net.run(X, { moves: true, judge: true }); T.push(performance.now() - a); }
T.sort((a, b) => a - b); say("whole run, median ms " + T[5].toFixed(2));
{ const b = dev.createBuffer({ size: 16, usage: GPUBufferUsage.MAP_READ | GPUBufferUsage.COPY_DST }), T = [];
  for (let i = 0; i < 30; i++) { const a = performance.now(), c = dev.createCommandEncoder(); c.clearBuffer(b); dev.queue.submit([c.finish()]); await b.mapAsync(GPUMapMode.READ); b.unmap(); T.push(performance.now() - a); }
  T.sort((a, b) => a - b); say("empty round trip, median ms " + T[15].toFixed(2)); }
const steps = [...net.steps, ...net.moves, ...net.judge], m = steps.length, sum = {};
const set = dev.createQuerySet({ type: "timestamp", count: 2 * m }), a = dev.createBuffer({ size: 16 * m, usage: GPUBufferUsage.QUERY_RESOLVE | GPUBufferUsage.COPY_SRC }), b = dev.createBuffer({ size: 16 * m, usage: GPUBufferUsage.MAP_READ | GPUBufferUsage.COPY_DST });
for (let round = 0; round < 6; round++) {
  const c = dev.createCommandEncoder();
  steps.forEach((s, i) => { const p = c.beginComputePass({ timestampWrites: { querySet: set, beginningOfPassWriteIndex: 2 * i, endOfPassWriteIndex: 2 * i + 1 } }); p.setPipeline(s.program); p.setBindGroup(0, s.bind); p.dispatchWorkgroups(...s.size(n)); p.end(); });
  c.resolveQuerySet(set, 0, 2 * m, a, 0); c.copyBufferToBuffer(a, 0, b, 0, 16 * m); dev.queue.submit([c.finish()]); await b.mapAsync(GPUMapMode.READ);
  const t = new BigInt64Array(b.getMappedRange()); if (round) steps.forEach((s, i) => { const k = (s.code.match(/const K = .*?;( const J = .*?;)?/) || [""])[0] + (s.code.includes("act(x: vec4f) -> vec4f {\n") ? " gelu" : "") + (s.code.includes("let h = w.x") ? "attention" : s.code.includes("var<workgroup> a") ? " layer one" : s.code.includes("part:") ? " one" : s.code.includes("mean +=") ? " layer" : s.code.includes("fn at(") ? " rms" : "") + " " + JSON.stringify(s.size(n)); const e = (sum[k] ||= [0, 0]); e[0]++; e[1] += Number(t[2 * i + 1] - t[2 * i]) / 1e6; }); b.unmap();
}
let all = 0; for (const [k, [c, t]] of Object.entries(sum).sort((x, y) => y[1][1] - x[1][1])) { all += t / 5; if (t / 5 > 0.05) say((t / 5).toFixed(2).padStart(8) + " ms  " + (c / 5) + " x  " + k); }
say("all steps " + all.toFixed(2) + " ms DONE");
