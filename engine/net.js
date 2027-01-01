// The network on the graphics card, written for WebGPU. Same arithmetic as src/styleengine/model.py.
const D = 512, H = 16, GEN = 128, BLOCKS = 8;
export const MOST = 64;                                       // positions at once

// Numbers are kept in 16 bits where the card can, otherwise 32. Eight 16-bit numbers are read at once as four 32-bit words (reading them
// one by one is several times slower on small cards). S: four stored numbers, P: eight; un and up go from and to 32 bits.
const HEAD = { true: `enable f16; alias V = vec4<f16>; alias S = vec2u; alias P = vec4u;
fn un(x: S) -> vec4f { return vec4f(bitcast<V>(x)); } fn up(x: vec4f) -> S { return bitcast<S>(V(x)); }
fn lo(x: P) -> V { return bitcast<V>(x.xy); } fn hi(x: P) -> V { return bitcast<V>(x.zw); }
`, false: `alias V = vec4f; alias S = vec4f; alias P = array<vec4f, 2>;
fn un(x: S) -> vec4f { return x; } fn up(x: vec4f) -> S { return x; }
fn lo(x: P) -> V { return x[0]; } fn hi(x: P) -> V { return x[1]; }
` };
const ACT = {
  none: "fn act(x: vec4f) -> vec4f { return x; }", relu: "fn act(x: vec4f) -> vec4f { return max(x, vec4f(0)); }",
  gelu: `fn act(x: vec4f) -> vec4f {
    let z = abs(x) * 0.70710678118; let t = 1 / (1 + 0.5 * z);
    let e = t * exp(-z * z - 1.26551223 + t * (1.00002368 + t * (0.37409196 + t * (0.09678418 + t * (-0.18628806 + t * (0.27886807 + t * (-1.13520398 + t * (1.48851587 + t * (-0.82215223 + t * 0.17087277)))))))));
    return select(0.5 * x * e, x * (1 - 0.5 * e), x >= vec4f(0)); }`,
};
const seq = (n) => Array.from({ length: n }, (_, i) => i);

// Y = act(X W + b) for many rows; W is stored as in the original, output by input. Four rows by eight outputs at a time.
const dense = (n, m, act, bias) => `
@group(0) @binding(0) var<storage, read> X: array<P>;
@group(0) @binding(1) var<storage, read_write> Y: array<S>;
@group(0) @binding(2) var<storage, read> W: array<P>;
${bias ? "@group(0) @binding(3) var<storage, read> B: array<S>;" : ""}
${ACT[act]}
const K = ${n / 8}u; const J = ${m / 4}u;
@compute @workgroup_size(16) fn main(@builtin(workgroup_id) g: vec3u, @builtin(local_invocation_index) l: u32) {
  let j = g.y * 2; let r = (g.x * 16 + l) * 4; let a = r * K; let w = g.y * 8 * K;
  ${seq(4).map((i) => `var s${i} = V(); var t${i} = V();`).join(" ")}
  for (var k = 0u; k < K; k++) {
    ${seq(4).map((i) => `let p${i} = X[a + ${i} * K + k]; let x${i} = lo(p${i}); let y${i} = hi(p${i});`).join(" ")}
    ${seq(8).map((i) => `let q${i} = W[w + ${i} * K + k]; let u${i} = lo(q${i}); let v${i} = hi(q${i});`).join(" ")}
    ${seq(4).map((i) => ["s", "t"].map((o, h) => `${o}${i} += V(${seq(4).map((e) => `dot(x${i}, u${4 * h + e}) + dot(y${i}, v${4 * h + e})`).join(", ")});`).join(" ")).join("\n    ")}
  }
  ${seq(4).map((i) => ["s", "t"].map((o, h) => `Y[(r + ${i}) * J + j + ${h}] = up(act(vec4f(${o}${i})${bias ? ` + un(B[j + ${h}])` : ""}));`).join(" ")).join("\n  ")}
}`;

// The same for a single row per position: sixteen lanes share the inputs of eight outputs.
const dense_one = (n, m, act, bias) => `
@group(0) @binding(0) var<storage, read> X: array<P>;
@group(0) @binding(1) var<storage, read_write> Y: array<S>;
@group(0) @binding(2) var<storage, read> W: array<P>;
${bias ? "@group(0) @binding(3) var<storage, read> B: array<S>;" : ""}
${ACT[act]}
const K = ${n / 8}u; const J = ${m / 4}u;
var<workgroup> part: array<vec4f, 32>;
@compute @workgroup_size(16) fn main(@builtin(workgroup_id) g: vec3u, @builtin(local_invocation_index) l: u32) {
  let w = g.y * 8 * K; var s = vec4f(); var t = vec4f();
  for (var k = l; k < K; k += 16) {
    let p = X[g.x * K + k]; let x = lo(p); let y = hi(p);
    ${seq(8).map((i) => `let q${i} = W[w + ${i} * K + k];`).join(" ")}
    ${["s", "t"].map((o, h) => `${o} += vec4f(V(${seq(4).map((e) => `dot(x, lo(q${4 * h + e})) + dot(y, hi(q${4 * h + e}))`).join(", ")}));`).join(" ")}
  }
  part[l] = s; part[l + 16] = t; workgroupBarrier();
  if (l < 2) { var v = vec4f(); for (var k = 0u; k < 16; k++) { v += part[l * 16 + k]; } Y[g.x * J + g.y * 2 + l] = up(act(v${bias ? " + un(B[g.y * 2 + l])" : ""})); }
}`;

// Layer norm of a single row per position, 64 lanes to a row.
const norm_one = (n) => `
@group(0) @binding(0) var<storage, read> X: array<S>;
@group(0) @binding(1) var<storage, read_write> Y: array<S>;
@group(0) @binding(2) var<storage, read> W: array<S>;
@group(0) @binding(3) var<storage, read> B: array<S>;
const K = ${n / 4}u;
var<workgroup> a: array<vec2f, 64>; var<workgroup> b: array<vec2f, 8>;
@compute @workgroup_size(64) fn main(@builtin(workgroup_id) g: vec3u, @builtin(local_invocation_index) l: u32) {
  let o = g.x * K; var s = vec2f();
  for (var k = l; k < K; k += 64) { let x = un(X[o + k]); s += vec2f(dot(x, vec4f(1)), dot(x, x)); }
  a[l] = s; workgroupBarrier();
  if (l < 8) { var t = vec2f(); for (var k = 0u; k < 8; k++) { t += a[l * 8 + k]; } b[l] = t; }
  workgroupBarrier();
  var t = vec2f(); for (var k = 0u; k < 8; k++) { t += b[k]; }
  t /= ${n}.0; let f = inverseSqrt(t.y - t.x * t.x + 1e-5);
  for (var k = l; k < K; k += 64) { Y[o + k] = up((un(X[o + k]) - t.x) * f * un(W[k]) + un(B[k])); }
}`;

// Y = norm(X + R) * w + b, row by row.
const norm = (n, layer, add) => `
@group(0) @binding(0) var<storage, read> X: array<S>;
@group(0) @binding(1) var<storage, read_write> Y: array<S>;
@group(0) @binding(2) var<storage, read> W: array<S>;
${layer ? "@group(0) @binding(3) var<storage, read> B: array<S>;" : ""}
${add ? `@group(0) @binding(${layer ? 4 : 3}) var<storage, read> R: array<S>;` : ""}
const K = ${n / 4}u;
fn at(i: u32) -> vec4f { return un(X[i])${add ? " + un(R[i])" : ""}; }
@compute @workgroup_size(64) fn main(@builtin(global_invocation_id) g: vec3u) {
  let o = g.x * K; var mean = 0.0; var v = 0.0;
  ${layer ? `for (var k = 0u; k < K; k++) { mean += dot(at(o + k), vec4f(1)); } mean /= ${n}.0;` : ""}
  for (var k = 0u; k < K; k++) { let x = at(o + k) - mean; v += dot(x, x); }
  let f = inverseSqrt(v / ${n}.0 + ${layer ? "1e-5" : "1.1920929e-7"});
  for (var k = 0u; k < K; k++) { Y[o + k] = up((at(o + k) - mean) * f * un(W[k])${layer ? " + un(B[k])" : ""}); }
}`;

// One head on one position; every lane is the square that looks. The softmax is done on the way, scaled by the largest score so far.
const attention = `
@group(0) @binding(0) var<storage, read> Q: array<P>;
@group(0) @binding(1) var<storage, read_write> Y: array<S>;
@group(0) @binding(2) var<storage, read> G: array<S>;
@compute @workgroup_size(64) fn main(@builtin(workgroup_id) w: vec3u, @builtin(local_invocation_index) i: u32) {
  let h = w.x; let b = w.y * 64; let q = (b + i) * 192 + h * 4; let bias = (w.y * 16 + h) * 1024 + i * 16;
  ${seq(4).map((c) => `let p${c} = Q[q + ${c}]; let q${c} = lo(p${c}); let r${c} = hi(p${c}); var o${c} = V(); var u${c} = V();`).join("\n  ")}
  var top = -1e30; var sum = 0.0; var four = vec4f();
  for (var j = 0u; j < 64; j++) {
    if (j % 4 == 0) { four = un(G[bias + j / 4]); }
    let k = (b + j) * 192 + 64 + h * 4;
    ${seq(4).map((c) => `let k${c} = Q[k + ${c}]; let v${c} = Q[k + 64 + ${c}];`).join(" ")}
    let s = (${seq(4).map((c) => `dot(q${c}, lo(k${c})) + dot(r${c}, hi(k${c}))`).join(" + ")});
    let a = f32(s) * 0.17677669529663687 + four[j % 4];
    if (a > top) { let f = exp(top - a); sum *= f; let g = V(vec4f(f)); ${seq(4).map((c) => `o${c} *= g; u${c} *= g;`).join(" ")} top = a; }
    let e = exp(a - top); sum += e; let g = V(vec4f(e));
    ${seq(4).map((c) => `o${c} += g * lo(v${c}); u${c} += g * hi(v${c});`).join(" ")}
  }
  let at = (b + i) * 128 + h * 8;
  ${seq(4).map((c) => `Y[at + ${2 * c}] = up(vec4f(o${c}) / sum); Y[at + ${2 * c + 1}] = up(vec4f(u${c}) / sum);`).join(" ")}
}`;

// Eight past boards of 12 piece maps per square, plus what is the same everywhere: both ratings, who plays, when.
const embed = `
@group(0) @binding(0) var<storage, read> X: array<u32>;
@group(0) @binding(1) var<storage, read_write> Y: array<S>;
@group(0) @binding(2) var<storage, read> W: array<S>;
@group(0) @binding(3) var<storage, read> C: array<S>;
@compute @workgroup_size(128) fn main(@builtin(workgroup_id) w: vec3u, @builtin(local_invocation_index) j: u32) {
  let s = w.x; let b = w.y * 192; var v = un(C[j]);
  for (var p = 0u; p < 96; p++) { if (((X[b + 2 * p + (s >> 5)] >> (s & 31)) & 1) == 1) { v += un(W[p * 128 + j]); } }
  Y[(w.y * 64 + s) * 128 + j] = up(v);
}`;

const mean = `
@group(0) @binding(0) var<storage, read> X: array<S>;
@group(0) @binding(1) var<storage, read_write> Y: array<S>;
@compute @workgroup_size(128) fn main(@builtin(workgroup_id) w: vec3u, @builtin(local_invocation_index) j: u32) {
  var v = vec4f(0); for (var s = 0u; s < 64; s++) { v += un(X[(w.x * 64 + s) * 128 + j]); } Y[w.x * 128 + j] = up(v / 64);
}`;

// Every from-square against every to-square.
const pairs = `
@group(0) @binding(0) var<storage, read> X: array<S>;
@group(0) @binding(1) var<storage, read_write> Y: array<S>;
@group(0) @binding(2) var<storage, read> T: array<S>;
@compute @workgroup_size(16) fn main(@builtin(workgroup_id) w: vec3u, @builtin(local_invocation_index) j: u32) {
  let f = (w.y * 64 + w.x) * 128; var v = vec4f(0);
  for (var k = 0u; k < 128; k++) { let x = un(X[f + k]); let t = (w.y * 64 + 4 * j) * 128 + k; v += vec4f(dot(x, un(T[t])), dot(x, un(T[t + 128])), dot(x, un(T[t + 256])), dot(x, un(T[t + 384]))); }
  Y[(w.y * 64 + w.x) * 16 + j] = up(v * 0.04419417382415922);
}`;

function half(u) {                                            // 16-bit to 32-bit numbers
  const out = new Float32Array(u.length), bits = new Uint32Array(out.buffer);
  for (let i = 0; i < u.length; i++) {
    const h = u[i], s = (h & 0x8000) << 16, e = (h >> 10) & 31, m = h & 1023;
    if (e) bits[i] = s | (e + 112) << 23 | m << 13; else out[i] = (s ? -1 : 1) * m * 2 ** -24;
  }
  return out;
}

function small(a) {                                           // 32-bit to 16-bit numbers, rounded to the nearest
  if (globalThis.Float16Array) return new Uint16Array(new Float16Array(a).buffer);
  const u = new Uint32Array(a.buffer, a.byteOffset, a.length), out = new Uint16Array(a.length);
  for (let i = 0; i < a.length; i++) {
    const s = (u[i] >>> 16) & 0x8000, x = Math.abs(a[i]);
    if (x < 2 ** -14) out[i] = s | Math.round(x * 2 ** 24); else { const r = (u[i] & 0x7fffffff) - (112 << 23), h = r >>> 13, e = r & 0x1fff; out[i] = s | Math.min(0x7c00, h + (e > 0x1000 || (e === 0x1000 && h & 1) ? 1 : 0)); }
  }
  return out;
}

export async function read(path, told = () => {}) {
  const list = await (await fetch(path + ".json")).json(), r = await fetch(path + ".bin"), parts = [];
  if (!r.ok) throw new Error("Could not load " + path);
  let n = 0;
  for (const s = r.body.getReader(); ;) { const { done, value } = await s.read(); if (done) break; parts.push(value); told(n += value.length); }
  const raw = new Uint8Array(n); n = 0;
  for (const p of parts) { raw.set(p, n); n += p.length; }
  const T = {};
  for (const [k, { at, shape, type }] of Object.entries(list.tensors)) {
    const size = shape.reduce((a, b) => a * b, 1);
    T[k] = Object.assign(type === "f2" ? half(new Uint16Array(raw.buffer, at, size)) : new Float32Array(raw.buffer, at, size), { shape });
  }
  return { ...list, T };
}

// A player's own network: the shared one plus his changes.
export function personal(base, own) {
  const T = { ...base };
  for (const k of Object.keys(own)) if (k.endsWith(":b")) {
    const key = k.slice(0, -2), b = own[k], a = own[key + ":a"], [n, r] = b.shape, m = a.shape[1], w = Object.assign(base[key].slice(), { shape: base[key].shape });
    for (let i = 0; i < n; i++) for (let c = 0; c < r; c++) { const f = b[i * r + c]; for (let j = 0; j < m; j++) w[i * m + j] += f * a[c * m + j]; }
    T[key] = w;
  }
  return T;
}

export async function open({ half: may16 = true } = {}) {
  const gpu = navigator.gpu && await navigator.gpu.requestAdapter({ powerPreference: "high-performance" });
  if (!gpu) throw new Error("This browser cannot use the graphics card, which the players need. Try the newest Chrome or Edge on a computer.");
  const want = ["shader-f16", "timestamp-query"].filter((f) => gpu.features.has(f) && (f !== "shader-f16" || may16)), half = want.includes("shader-f16");
  const device = await gpu.requestDevice({ requiredFeatures: want });
  device.addEventListener("uncapturederror", (e) => { console.error(e.error.message); device.broken = e.error.message; });
  return Object.assign(device, { card: gpu.info, half });
}

const shared = new WeakMap();                                 // device -> compiled programs and work space for 16 and for 32 bits, used by all networks

export class Net {
  // T: weights. style: who plays and when, 512 numbers. start: where the judge's own last blocks begin, if it is wanted.
  constructor(dev, T, style, rating, start = null, half = dev.half) {
    this.dev = dev; this.half = half;
    if (!shared.has(dev)) shared.set(dev, { true: { code: new Map(), room: new Map() }, false: { code: new Map(), room: new Map() } });
    Object.assign(this, shared.get(dev)[half]);
    const e = T["embed.weight"], w = Math.min(Math.max(rating, 0), 5000) / 5000, c = (this.plain = new Float32Array(D)), lo = T["elo_low.weight"], hi = T["elo_high.weight"];
    for (let j = 0; j < D; j++) { let s = T["embed.bias"][j]; for (let k = 0; k < 256; k++) s += e[j * 352 + 96 + k] * (w * lo[k % 128] + (1 - w) * hi[k % 128]); c[j] = s; }
    this.own = [];                                             // the tables of this network, to give their memory back
    this.always = this.load(c); this.dress(style);
    const first = new Float32Array(96 * D);
    for (let j = 0; j < D; j++) for (let k = 0; k < 96; k++) first[k * D + j] = e[j * 352 + k];

    this.input = this.space("input", MOST * 192);
    const S = (this.steps = []), R = (k, n) => this.space(k, MOST * n);
    S.push(this.step(embed, [this.input, R("x0", 64 * D), this.load(first), this.always], (n) => [64, n]));
    const rows = (k) => (n) => [Math.ceil(n * k / 64)];
    const line = (x, y, key, act = "none", many = 1, t = T, outs = 0) => {
      const w = t[key + ".weight"] || t[key], [m, n] = w.shape, b = t[key + ".bias"], pad = Math.ceil(m / 8) * 8;
      const fill = (a, size) => { const o = new Float32Array(size); o.set(a); return o; };
      const all = [x, y, this.load(fill(w, pad * n)), ...(b ? [this.load(fill(b, pad))] : [])];
      return many === 1 ? this.step(dense_one(n, pad, act, !!b), all, (k) => [k, pad / 8]) : this.step(dense(n, pad, act, !!b), all, (k) => [Math.ceil(k * many / 64), pad / 8]);
    };
    const level = (x, y, key, n, layer, many, add, t = T) => many === 1 ? this.step(norm_one(n), [x, y, this.load(t[key + ".weight"]), this.load(t[key + ".bias"])], (k) => [k]) : this.step(norm(n, layer, !!add), [x, y, this.load(t[key + ".weight"]), ...(layer ? [this.load(t[key + ".bias"])] : []), ...(add ? [add] : [])], rows(many));
    const block = (x, y, k, t, L) => {
      const a = k + ".attn.";
      L.push(line(x, R("a1", 64 * 32), a + "sm1", "none", 64, t), line(R("a1", 0), R("a2", 128), a + "sm2", "gelu", 1, t), level(R("a2", 0), R("a3", 128), a + "ln1", 128, true, 1, null, t),
        line(R("a3", 0), R("a4", H * GEN), a + "sm3", "gelu", 1, t), level(R("a4", 0), R("a5", H * GEN), a + "ln2", H * GEN, true, 1, null, t), line(R("a5", 0), R("bias", H * 4096), "gab", "none", H, t),
        line(x, R("qkv", 64 * 3 * D), a + "qkv", "none", 64, t), this.step(attention, [R("qkv", 0), R("o1", 64 * D), R("bias", 0)], (n) => [H, n]), line(R("o1", 0), R("o2", 64 * D), a + "out", "none", 64, t),
        level(x, R("n1", 64 * D), k + ".norm1", D, false, 64, R("o2", 0), t), line(R("n1", 0), R("u", 128 * D), k + ".up", "gelu", 64, t), line(R("u", 0), R("d", 64 * D), k + ".down", "none", 64, t),
        level(R("n1", 0), y, k + ".norm2", D, false, 64, R("d", 0), t));
    };
    const ends = (x, t, L, out, tag) => {                     // the position as a whole
      L.push(level(x, R("f" + tag, 64 * D), "norm", D, true, 64, null, t), this.step(mean, [R("f" + tag, 0), R("m" + tag, D)], (n) => [n]), level(R("m" + tag, 0), R("g" + tag, D), "last", D, true, 1, null, t),
        line(R("g" + tag, 0), R("h" + tag, D), "value_hid", "relu", 1, t), line(R("h" + tag, 0), R("v" + tag, 8), out, "none", 1, t));
    };
    const at = (i) => (start === i ? "early" : "x" + (i % 2));
    for (let i = 0; i < BLOCKS; i++) block(R(at(i), 64 * D), R(at(i + 1), 64 * D), "blocks." + i, T, S);
    ends(R(at(BLOCKS), 64 * D), T, S, "value", "");
    this.moves = [line(R("f", 0), R("from", 64 * D), "src", "none", 64), line(R("f", 0), R("to", 64 * D), "dst", "none", 64),
      this.step(pairs, [R("from", 0), R("pairs", 4096), R("to", 0)], (n) => [64, n]), line(R("to", 0), R("promo", 64 * 8), "promo", "none", 64)];
    this.judge = [];
    if (start !== null) {
      const J = Object.fromEntries(Object.entries(T).filter(([k]) => k.startsWith("judge.")).map(([k, v]) => [k.slice(6), v]));
      for (let i = start; i < BLOCKS; i++) block(R(i === start ? "early" : "j" + (i % 2), 64 * D), R("j" + ((i + 1) % 2), 64 * D), "blocks." + (i - start), J, this.judge);
      ends(R("j" + (BLOCKS % 2), 0), J, this.judge, "out", "j");
    }
  }

  space(name, n) {
    if (!this.room.has(name)) this.room.set(name, this.dev.createBuffer({ size: n * (name === "input" || !this.half ? 4 : 2), usage: GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_SRC | GPUBufferUsage.COPY_DST }));
    return this.room.get(name);
  }

  // Changes who plays and when. The masters' network is the same for all players but for this.
  dress(style) {
    if (this.style === style) return;
    this.style = style;
    let a = this.plain.map((x, j) => x + style[j]);
    if (this.half) a = small(a);
    this.dev.queue.writeBuffer(this.always, 0, a.buffer, a.byteOffset, a.byteLength);
  }

  forget() { for (const b of this.own) b.destroy(); this.own = []; }

  load(a) {
    if (this.half) a = small(a);
    const b = this.dev.createBuffer({ size: a.byteLength, usage: GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_DST });
    this.dev.queue.writeBuffer(b, 0, a.buffer, a.byteOffset, a.byteLength);
    this.own.push(b);
    return b;
  }

  step(code, buffers, size) {
    if (!this.code.has(code)) this.code.set(code, this.dev.createComputePipeline({ layout: "auto", compute: { module: this.dev.createShaderModule({ code: HEAD[this.half] + code }), entryPoint: "main" } }));
    const program = this.code.get(code);
    return { code, program, size, bind: this.dev.createBindGroup({ layout: program.getBindGroupLayout(0), entries: buffers.map((buffer, binding) => ({ binding, resource: { buffer } })) }) };
  }

  // X: 192 words per position (8 boards, oldest first). want: which of moves, judge, pooled are needed besides the result.
  async run(X, want = {}) {
    const n = X.length / 192, out = { n, value: new Float32Array(8 * n) };
    if (want.moves) { out.pairs = new Float32Array(4096 * n); out.promo = new Float32Array(512 * n); }
    if (want.judge) out.verdict = new Float32Array(8 * n);
    if (want.pooled) out.pooled = new Float32Array(D * n);
    for (let a = 0; a < n; a += MOST) await this.some(X.subarray(a * 192, Math.min(n, a + MOST) * 192), want, out, a);
    if (this.dev.broken) throw new Error(this.dev.broken);
    return out;
  }

  async some(X, want, out, first) {
    const n = X.length / 192, { dev } = this, get = [["v", 8, "value"]];
    if (want.moves) get.push(["pairs", 4096, "pairs"], ["promo", 512, "promo"]);
    if (want.judge) get.push(["vj", 8, "verdict"]);
    if (want.pooled) get.push(["g", D, "pooled"]);
    dev.queue.writeBuffer(this.input, 0, X.buffer, X.byteOffset, X.byteLength);
    const c = dev.createCommandEncoder(), p = c.beginComputePass();
    for (const s of [...this.steps, ...(want.moves ? this.moves : []), ...(want.judge ? this.judge : [])]) { p.setPipeline(s.program); p.setBindGroup(0, s.bind); p.dispatchWorkgroups(...s.size(n)); }
    p.end();
    const size = this.half ? 2 : 4, total = get.reduce((a, g) => a + g[1] * n * size, 0);
    this.room.back ||= dev.createBuffer({ size: MOST * 4 * (8 + 4096 + 512 + 8 + D), usage: GPUBufferUsage.MAP_READ | GPUBufferUsage.COPY_DST });
    let at = 0;
    for (const [k, m] of get) { c.copyBufferToBuffer(this.room.get(k), 0, this.room.back, at, m * n * size); at += m * n * size; }
    dev.queue.submit([c.finish()]);
    await this.room.back.mapAsync(GPUMapMode.READ, 0, total);
    const range = this.room.back.getMappedRange(0, total), r = this.half ? half(new Uint16Array(range)) : new Float32Array(range); at = 0;
    for (const [, m, k] of get) { out[k].set(r.subarray(at, at + m * n), first * m); at += m * n; }
    this.room.back.unmap();
  }
}

// The score of move number i for position b.
export function score(out, b, i) {
  if (i < 4096) return out.pairs[b * 4096 + i];
  const r = i - 4096, t = r >> 2 & 7;
  return out.pairs[b * 4096 + (48 + (r >> 5)) * 64 + 56 + t] + out.promo[b * 512 + (56 + t) * 8 + (r & 3)] * Math.sqrt(D);
}
