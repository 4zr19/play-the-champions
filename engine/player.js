// One personality choosing moves in the browser. The same steps as brain.py and calculate.py; only the Stockfish blunder guard is left out.
import { Board, number, bookKey, uci } from "./chess.js";
import { Net, open, personal, read, score } from "./net.js";

const PAST = 8, C = 1.5, DROP = 0.15, BOOK_MOVES = 40;
const order = (v) => Array.from(v, (_, i) => i).sort((a, b) => v[b] - v[a]);
const mean = (v) => v.reduce((a, b) => a + b, 0) / v.length;
const logsum = (v) => { const m = Math.max(...v); return m + Math.log(v.reduce((a, x) => a + Math.exp(x - m), 0)); };
export const softmax = (v, t = 1) => { const m = Math.max(...v), e = Array.from(v, (x) => Math.exp((x - m) / t)), s = e.reduce((a, b) => a + b, 0); return e.map((x) => x / s); };
const gelu = (x) => { const z = Math.abs(x) * Math.SQRT1_2, t = 1 / (1 + 0.5 * z), e = t * Math.exp(-z * z - 1.26551223 + t * (1.00002368 + t * (0.37409196 + t * (0.09678418 + t * (-0.18628806 + t * (0.27886807 + t * (-1.13520398 + t * (1.48851587 + t * (-0.82215223 + t * 0.17087277))))))))); return x >= 0 ? x * (1 - 0.5 * e) : 0.5 * x * e; };

// Eight packed boards, oldest first, each seen by the side to move then; a short history repeats its oldest.
export function history(b) {
  const c = b.copy(); c.undo = b.undo.slice();
  const out = [c.pack()];
  while (out.length < PAST && c.undo.length) { c.back(); out.push(c.pack()); }
  while (out.length < PAST) out.push(out[out.length - 1]);
  return out.reverse();
}

// Expected score of the side to move if the game has ended, otherwise null. legal: its moves.
export function over(b, legal) {
  if (!legal.length) return b.check() ? 0 : 0.5;
  return b.tooFew() || b.half >= 100 || b.repeated(2) ? 0.5 : null;
}

const input = (H) => { const x = new Uint32Array(H.length * 192); H.forEach((h, i) => h.forEach((w, k) => x.set(w, i * 192 + k * 24))); return x; };
const result = (out, i) => softmax([out.value[8 * i], out.value[8 * i + 1], out.value[8 * i + 2]]);      // loss, draw, win

class Node { constructor(bits) { this.bits = bits; this.moves = this.p = this.n = this.w = this.kids = this.v = null; this.seen = 0; } }

class Tree {
  constructor(board, move, past) {
    this.b = board.copy(12); this.b.push(move);
    this.past = past; this.root = new Node(this.b.pack()); this.total = this.visits = 0;
  }

  descend() {                                                  // to a new position; null if the line ended by itself
    const { b } = this, path = (this.path = []), seen = [this.root.bits];
    let nd = this.root;
    while (nd.moves) {
      const s = C * Math.sqrt(nd.seen + 1);
      let best = -Infinity, i = 0;
      for (let k = 0; k < nd.moves.length; k++) { const n = nd.n[k], u = (n ? nd.w[k] / n : nd.v - DROP) + s * nd.p[k] / (1 + n); if (u > best) { best = u; i = k; } }
      path.push([nd, i]); b.push(nd.moves[i]);
      nd = nd.kids[i] ||= new Node(b.pack());
      seen.push(nd.bits);
    }
    this.leaf = nd;
    if (nd.v === null) { this.mv = b.legal(); nd.v = over(b, this.mv); }
    if (nd.v !== null) { this.back(nd.v); return null; }
    return { h: [...this.past, ...seen].slice(-PAST), legal: this.mv.map((m) => number(m, b.turn)) };
  }

  grow(p, v) {
    const nd = this.leaf, k = p.length;
    Object.assign(nd, { moves: this.mv, p, v, n: new Float64Array(k), w: new Float64Array(k), kids: new Array(k).fill(null) });
    this.back(v);
  }

  back(v) {
    for (let k = this.path.length - 1; k >= 0; k--) { const [nd, i] = this.path[k]; v = 1 - v; nd.n[i]++; nd.w[i] += v; nd.seen++; this.b.pop(); }
    this.total += 1 - v; this.visits++;
  }
}

// How his looks are divided if there are fewer of them than usual; as in uci.py.
export function divide(want, { shortlist, looks, focus }) {
  const n = want >= shortlist * looks ? shortlist : Math.min(shortlist, 6);
  const each = Math.floor(Math.min(looks * Math.max(1, want / (shortlist * looks + focus[0] * (focus[1] - looks))), want / n));
  const deep = each ? Math.floor(Math.min(focus[1] * Math.max(1, each / looks), each + (want - n * each) / focus[0])) : 0;
  return { shortlist: n, looks: each, focus: deep > each ? [focus[0], deep] : null };
}

export class Shared {                                          // the part all players have in common
  static async load(folder = "data", told) {
    const s = new Shared();
    s.dev = await open(); s.folder = folder;
    s.base = await read(folder + "/base", told);
    s.random = s.base.random.map((x) => BigInt("0x" + x));
    s.masters = new Net(s.dev, s.base.T, new Float32Array(512), 2800, s.base.start);
    return s;
  }
}

export class Player {
  static async load(shared, who, told) {
    const p = new Player(), own = await read(`${shared.folder}/${who}`, told), s = (p.set = own.settings);
    p.name = who; p.dev = shared.dev; p.random = shared.random; p.opening = own.book; p.T = own.T; p.nodes = 0;
    p.net = new Net(shared.dev, personal(shared.base.T, own.T), own.T.style, s.rating, null, false);        // in full precision: rounded scores would tie
    if (s.rating !== 2800) throw new Error("The masters' network was prepared for another rating.");
    p.base = shared.masters;
    p.own = { shortlist: s.shortlist, looks: s.looks, focus: s.focus };
    return p;
  }

  forget() { this.net.forget(); }                             // gives back his memory on the card

  async ask(net, H, want) { this.nodes += H.length; return net.run(input(H), want); }

  // The masters' view of many positions: how likely each legal move is, and the mover's expected score.
  async masters(H, legal, share) {
    const o = await this.ask(this.base, H, { moves: legal !== null, judge: share > 0 }), P = [], V = [];
    for (let i = 0; i < H.length; i++) {
      const [, d, w] = result(o, i);
      V.push((1 - share) * (w + d / 2) + (share ? share / (1 + Math.exp(-o.verdict[8 * i])) : 0));
      if (legal) P.push(softmax(legal[i].map((m) => score(o, i, m))));
    }
    return [P, V];
  }

  // How much he himself likes the position after a move, from what the masters' network sees in it.
  taste(g, at, r) {
    return mean(Array.from({ length: this.set.heads }, (_, n) => this.head(n, g, at, r)));
  }

  head(n, g, at, r) {
    const T = this.T, x = new Float64Array(515), D = 515, h = `head.${n}.f.`;
    for (let i = 0; i < 512; i++) x[i] = g[at + i];
    x.set(r, 512);
    const m = mean(x), v = mean(x.map((a) => (a - m) ** 2)), f = 1 / Math.sqrt(v + 1e-5), a = T[h + "0.weight"], b = T[h + "0.bias"], A = T[h + "2.weight"], B = T[h + "2.bias"], Z = T[h + "5.weight"];
    for (let i = 0; i < D; i++) x[i] = (x[i] - m) * f * a[i] + b[i];
    let s = T[h + "5.bias"][0];
    for (let j = 0; j < 64; j++) { let y = B[j]; for (let i = 0; i < D; i++) y += A[j * D + i] * x[i]; s += Z[j] * gelu(y); }
    return s;
  }

  async preference(b, moves) {
    const H = [], end = new Map();
    for (const [i, m] of moves.entries()) {
      b.push(m);
      if (!b.legal().length) end.set(i, b.check() ? 3 : 0); else if (b.tooFew()) end.set(i, 0);
      H.push(history(b)); b.pop();
    }
    const o = await this.ask(this.base, H, { moves: true }), owner = [], weight = [], next = [];
    H.forEach((h, i) => {                                       // the four likeliest replies
      const c = Board.unpack(h[7]), L = c.legal();
      if (!L.length) { owner.push(i); weight.push(1); next.push(h); return; }
      const l = L.map((m) => score(o, i, number(m, 1))), top = order(l).slice(0, 4), q = softmax(top.map((k) => l[k]));
      top.forEach((k, n) => { c.move(L[k]); owner.push(i); weight.push(q[n]); next.push([...h.slice(1), c.pack()]); c.back(); });
    });
    const d = await this.ask(this.base, next, { pooled: true }), g = new Float64Array(H.length * 512), r = H.map(() => [0, 0, 0]);
    owner.forEach((i, k) => { for (let j = 0; j < 512; j++) g[i * 512 + j] += weight[k] * d.pooled[k * 512 + j]; result(d, k).forEach((x, j) => (r[i][j] += weight[k] * x)); });
    const u = H.map((_, i) => this.taste(g, i * 512, r[i]));
    if (end.size) {                                              // finished games have no reply: mate is best, a dead draw average
      const rest = u.filter((_, i) => !end.has(i)); if (!rest.length) rest.push(0);
      for (const [i, x] of end) u[i] = x ? Math.max(...rest) + x : mean(rest);
    }
    return u;
  }

  // Up to two moves outside his usual candidates that look clearly better than all of those at a first glance.
  async noticed(b, moves, top) {
    const h = history(b), c = b.copy(12), q = [], ask = [], H = [];
    moves.forEach((m, i) => { c.push(m); const x = over(c, c.legal()); if (x !== null) q[i] = 1 - x; else { ask.push(i); H.push([...h.slice(1), c.pack()]); } c.pop(); });
    if (H.length) (await this.masters(H, null, 1))[1].forEach((v, k) => (q[ask[k]] = 1 - v));
    if (q.length <= top.length) return [];
    const best = Math.max(...top.map((i) => q[i])) + this.set.notice;
    return order(q).slice(0, 2 + top.length).filter((i) => !top.includes(i) && q[i] > best).slice(0, 2);
  }

  async look(trees, looks, told) {
    for (let t = 0; t < looks; t++) {
      const ask = [], who = [];
      for (const tr of trees) { const a = tr.descend(); if (a) { ask.push(a); who.push(tr); } }
      if (ask.length) { const [P, V] = await this.masters(ask.map((a) => a.h), ask.map((a) => a.legal), this.set.judge_share); who.forEach((tr, k) => tr.grow(P[k], V[k])); }
      told && told(trees.length);
    }
    return trees.map((tr) => tr.total / tr.visits);
  }

  // His moves with a number each (the softmax of which is how likely he plays them) and (loss, draw, win).
  async weigh(b, plan = this.own, told = null) {
    this.base.dress(this.T.opponent);
    const { set } = this, h = history(b), moves = b.legal(), o = await this.ask(this.net, [h], { moves: true }), e = await this.ask(this.base, [h], {});
    const l = moves.map((m) => score(o, 0, number(m, b.turn))), wdl = result(e, 0);
    if (!l.every(Number.isFinite)) throw new Error("The network returned invalid numbers.");
    let top = order(l).slice(0, plan.shortlist);
    let add = (await this.preference(b, top.map((i) => moves[i]))).map((x) => set.value_strength * x), calc = null;
    if (plan.looks) {
      const extra = set.notice ? await this.noticed(b, moves, top) : [], m = mean(add);
      top = [...top, ...extra]; add = [...add, ...extra.map(() => m)];
      const T = top.map((i) => new Tree(b, moves[i], h)), all = top.length * plan.looks + (plan.focus ? plan.focus[0] * (plan.focus[1] - plan.looks) : 0);
      let done = 0; const step = told && ((n) => told((done += n) / all));
      calc = await this.look(T, plan.looks, step);
      if (plan.focus) {
        const s = top.map((i, k) => l[i] + add[k] + set.calculation * calc[k]), keep = order(s).slice(0, plan.focus[0]).sort((a, c) => a - c);
        (await this.look(keep.map((k) => T[k]), plan.focus[1] - plan.looks, step)).forEach((v, n) => (calc[keep[n]] = v));
      }
      add = add.map((x, k) => x + set.calculation * calc[k]);
    }
    const before = logsum(top.map((i) => l[i])), m = mean(add);
    top.forEach((i, k) => (l[i] += add[k] - m));
    const after = logsum(top.map((i) => l[i]));
    top.forEach((i) => (l[i] += before - after));
    return { moves, l, wdl, top, calc };
  }

  // dice: a function that returns a random number from 0 to 1.
  async choose(b, { plan = this.own, temperature = this.set.temperature, book = true, dice = Math.random, told = null } = {}) {
    const w = await this.weigh(b, plan, told), best = w.l.indexOf(Math.max(...w.l));
    let p = temperature >= 0.01 ? softmax(w.l, temperature) : w.l.map((_, i) => +(i === best)), source = "policy";
    const c = book && b.ply < BOOK_MOVES && this.opening[bookKey(b, this.random)];
    if (c) {
      const n = w.moves.map((m) => c[uci(m)] || 0), s = n.reduce((a, x) => a + x, 0), k = this.set.book_k;
      p = p.map((x, i) => (n[i] + k * x) / (s + k)); source = s < 5 * k ? "mixed" : "book";
    }
    let r = dice(), i = 0;
    while (i < p.length - 1 && (r -= p[i]) >= 0) i++;
    return { ...w, move: w.moves[i], p, source, score: w.wdl[2] + w.wdl[1] / 2 };
  }
}
