// The rules of chess, in the same form the networks were trained on. Squares 0 = a1 to 63 = h8, pieces 1 to 6 (pawn to king), negative for Black.
// A move is from | to << 6 | promotion << 12.
export const START = 8;
const KNIGHT = [], KING = [], RAYS = [];                     // RAYS[square]: 4 straight lines, then 4 diagonals
for (let s = 0; s < 64; s++) {
  const x = s & 7, y = s >> 3, on = (a, b) => a >= 0 && a < 8 && b >= 0 && b < 8;
  const jump = (L) => L.filter(([a, b]) => on(x + a, y + b)).map(([a, b]) => s + a + 8 * b);
  KNIGHT.push(jump([[1, 2], [2, 1], [2, -1], [1, -2], [-1, -2], [-2, -1], [-2, 1], [-1, 2]]));
  KING.push(jump([[0, 1], [1, 1], [1, 0], [1, -1], [0, -1], [-1, -1], [-1, 0], [-1, 1]]));
  RAYS.push([[0, 1], [1, 0], [0, -1], [-1, 0], [1, 1], [1, -1], [-1, -1], [-1, 1]].map(([a, b]) => {
    const r = [];
    for (let k = 1; on(x + a * k, y + b * k); k++) r.push(s + k * (a + 8 * b));
    return r;
  }));
}
const KEYS = new Uint32Array(2 * (13 * 64 + 16 + 64 + 1));       // random numbers to recognise a repeated position
let seed = 0x9e3779b9;
for (let i = 0; i < KEYS.length; i++) { seed ^= seed << 13; seed ^= seed >>> 17; seed ^= seed << 5; KEYS[i] = seed >>> 0; }
const RIGHTS = new Uint8Array(64).fill(15);
RIGHTS[0] = 13; RIGHTS[4] = 12; RIGHTS[7] = 14; RIGHTS[56] = 7; RIGHTS[60] = 3; RIGHTS[63] = 11;     // 1 and 2: White short and long, 4 and 8: Black

const LETTERS = ".PNBRQK";
export const name = (s) => "abcdefgh"[s & 7] + ((s >> 3) + 1);
export const uci = (m) => name(m & 63) + name((m >> 6) & 63) + (m >> 12 ? LETTERS[m >> 12].toLowerCase() : "");

export class Board {
  constructor() {
    this.p = new Int8Array(64);
    const back = [4, 2, 3, 5, 6, 3, 2, 4];
    for (let f = 0; f < 8; f++) { this.p[f] = back[f]; this.p[8 + f] = 1; this.p[48 + f] = -1; this.p[56 + f] = -back[f]; }
    this.turn = 1; this.castle = 15; this.ep = -1; this.half = 0; this.ply = 0;
    this.k = [4, 60];                                        // where the kings stand
    this.undo = []; this.keys = [];
    this.keys.push(this.key());
  }

  // A copy that remembers the last `past` moves for repetitions, as the original does.
  copy(past = 1e9) {
    const b = Object.create(Board.prototype);
    Object.assign(b, { p: this.p.slice(), turn: this.turn, castle: this.castle, ep: this.ep, half: this.half, ply: this.ply, k: this.k.slice(), undo: [], keys: this.keys.slice(-past - 1) });
    return b;
  }

  // From a packed board seen by the mover, who becomes White. Castling counts as possible if the pieces stand ready.
  static unpack(w) {
    const b = Object.create(Board.prototype), p = new Int8Array(64);
    for (let i = 0; i < 12; i++) for (let s = 0; s < 64; s++) if ((w[2 * i + (s >> 5)] >>> (s & 31)) & 1) p[s] = i < 6 ? i + 1 : 5 - i;
    const c = (p[4] === 6 ? (p[7] === 4 ? 1 : 0) | (p[0] === 4 ? 2 : 0) : 0) | (p[60] === -6 ? (p[63] === -4 ? 4 : 0) | (p[56] === -4 ? 8 : 0) : 0);
    return Object.assign(b, { p, turn: 1, castle: c, ep: -1, half: 0, ply: 0, k: [p.indexOf(6), p.indexOf(-6)], undo: [], keys: [] });
  }

  // 24 words: 12 piece boards of 64 squares, own pieces first, seen from `view`.
  pack(view = this.turn) {
    const w = new Uint32Array(24);
    for (let s = 0; s < 64; s++) {
      const q = this.p[s];
      if (q) {
        const t = view > 0 ? s : s ^ 56, i = (q * view > 0 ? 0 : 6) + Math.abs(q) - 1;
        w[2 * i + (t >> 5)] |= 1 << (t & 31);
      }
    }
    return w;
  }

  attacked(s, by) {
    const p = this.p, x = s & 7;
    const d = by > 0 ? s - 8 : s + 8;                        // where a pawn would stand
    if (d >= 0 && d < 64 && ((x > 0 && p[d - 1] === by) || (x < 7 && p[d + 1] === by))) return true;
    for (const t of KNIGHT[s]) if (p[t] === 2 * by) return true;
    for (const t of KING[s]) if (p[t] === 6 * by) return true;
    for (let r = 0; r < 8; r++) for (const t of RAYS[s][r]) {
      const q = p[t];
      if (q) { if (q === 5 * by || q === (r < 4 ? 4 : 3) * by) return true; break; }
    }
    return false;
  }

  check() { return this.attacked(this.k[this.turn > 0 ? 0 : 1], -this.turn); }

  pseudo() {
    const { p, turn: c } = this, out = [], add = (f, t) => out.push(f | t << 6);
    for (let s = 0; s < 64; s++) {
      const q = p[s] * c;
      if (q <= 0) continue;
      if (q === 1) {
        const up = s + 8 * c, x = s & 7, last = (up >> 3) === (c > 0 ? 7 : 0);
        const go = (t) => { if (last) for (const k of [5, 4, 3, 2]) out.push(s | t << 6 | k << 12); else add(s, t); };
        if (!p[up]) { go(up); if ((s >> 3) === (c > 0 ? 1 : 6) && !p[up + 8 * c]) add(s, up + 8 * c); }
        for (const dx of [-1, 1]) if (x + dx >= 0 && x + dx < 8) { const t = up + dx; if (p[t] * c < 0 || t === this.ep) go(t); }
      } else if (q === 2) { for (const t of KNIGHT[s]) if (p[t] * c <= 0) add(s, t); }
      else if (q === 6) {
        for (const t of KING[s]) if (p[t] * c <= 0) add(s, t);
        const r = c > 0 ? this.castle & 3 : this.castle >> 2;
        if (r && !this.attacked(s, -c)) {
          if (r & 1 && !p[s + 1] && !p[s + 2] && !this.attacked(s + 1, -c)) add(s, s + 2);
          if (r & 2 && !p[s - 1] && !p[s - 2] && !p[s - 3] && !this.attacked(s - 1, -c)) add(s, s - 2);
        }
      } else for (let r = q === 3 ? 4 : 0; r < (q === 4 ? 4 : 8); r++) for (const t of RAYS[s][r]) {
        if (p[t] * c <= 0) add(s, t);
        if (p[t]) break;
      }
    }
    return out;
  }

  move(m) {                                                   // without looking whether it is legal
    const { p, turn: c } = this, f = m & 63, t = (m >> 6) & 63, q = p[f], kind = Math.abs(q), hit = p[t];
    this.undo.push([m, hit, this.castle, this.ep, this.half]);
    p[f] = 0; p[t] = m >> 12 ? (m >> 12) * c : q;
    if (kind === 1 && t === this.ep) p[t - 8 * c] = 0;
    if (kind === 6) {
      this.k[c > 0 ? 0 : 1] = t;
      if (t - f === 2) { p[t + 1] = 0; p[t - 1] = 4 * c; } else if (f - t === 2) { p[t - 2] = 0; p[t + 1] = 4 * c; }
    }
    this.castle &= RIGHTS[f] & RIGHTS[t];
    this.ep = kind === 1 && Math.abs(t - f) === 16 ? (f + t) >> 1 : -1;
    this.half = kind === 1 || hit ? 0 : this.half + 1;
    this.turn = -c; this.ply++;
  }

  back() {
    const [m, hit, castle, ep, half] = this.undo.pop(), { p } = this, f = m & 63, t = (m >> 6) & 63, c = this.turn = -this.turn;
    const q = m >> 12 ? c : p[t], kind = Math.abs(q);
    p[f] = q; p[t] = hit;
    if (kind === 1 && t === ep) p[t - 8 * c] = -c;
    if (kind === 6) {
      this.k[c > 0 ? 0 : 1] = f;
      if (t - f === 2) { p[t + 1] = 4 * c; p[t - 1] = 0; } else if (f - t === 2) { p[t - 2] = 4 * c; p[t + 1] = 0; }
    }
    Object.assign(this, { castle, ep, half }); this.ply--;
  }

  legal() {
    const me = this.turn;
    return this.pseudo().filter((m) => { this.move(m); const ok = !this.attacked(this.k[me > 0 ? 0 : 1], -me); this.back(); return ok; });
  }

  key() {
    let a = 0, b = 0;
    const mix = (i) => { a ^= KEYS[2 * i]; b ^= KEYS[2 * i + 1]; };
    for (let s = 0; s < 64; s++) if (this.p[s]) mix((this.p[s] + 6) * 64 + s);
    mix(13 * 64 + this.castle);
    if (this.ep >= 0 && this.legal().some((m) => ((m >> 6) & 63) === this.ep && Math.abs(this.p[m & 63]) === 1)) mix(13 * 64 + 16 + this.ep);
    if (this.turn < 0) mix(13 * 64 + 80);
    return (a >>> 0) * 2097152 + (b >>> 11);
  }

  push(m) { this.move(m); this.keys.push(this.key()); }
  pop() { this.keys.pop(); this.back(); }

  repeated(times) {                                           // has this position been here `times` times, now included?
    const now = this.keys[this.keys.length - 1];
    let n = 0;
    for (let i = this.keys.length - 1, k = 0; i >= 0 && k <= this.half; i -= 2, k += 2) if (this.keys[i] === now && ++n >= times) return true;
    return false;
  }

  tooFew() {                                                  // neither side has enough left to give mate
    const n = { 1: new Array(7).fill(0), [-1]: new Array(7).fill(0) }, shade = [0, 0];
    for (let s = 0; s < 64; s++) { const q = this.p[s]; if (q) { n[Math.sign(q)][Math.abs(q)]++; if (Math.abs(q) === 3) shade[((s >> 3) + s) & 1]++; } }
    const lacks = (c) => {
      const a = n[c], o = n[-c];
      if (a[1] || a[4] || a[5]) return false;
      if (a[2]) return a[2] + a[3] + a[6] <= 2 && !(o[1] || o[2] || o[3] || o[4]);
      if (a[3]) return !(shade[0] && shade[1]) && !(a[1] || o[1] || a[2] || o[2]);
      return true;
    };
    return lacks(1) && lacks(-1);
  }

  san(m) {
    const f = m & 63, t = (m >> 6) & 63, kind = Math.abs(this.p[f]), hit = this.p[t] || (kind === 1 && t === this.ep), legal = this.legal();
    let s;
    if (kind === 6 && Math.abs(t - f) === 2) s = t > f ? "O-O" : "O-O-O";
    else if (kind === 1) s = (hit ? name(f)[0] + "x" : "") + name(t) + (m >> 12 ? "=" + LETTERS[m >> 12] : "");
    else {
      const twins = legal.filter((o) => o !== m && ((o >> 6) & 63) === t && Math.abs(this.p[o & 63]) === kind).map((o) => o & 63);
      const file = twins.some((o) => (o & 7) === (f & 7)), rank = twins.some((o) => o >> 3 === f >> 3);
      s = LETTERS[kind] + (!twins.length ? "" : !file ? name(f)[0] : !rank ? name(f)[1] : name(f)) + (hit ? "x" : "") + name(t);
    }
    this.move(m);
    if (this.check()) s += this.legal().length ? "+" : "#";
    this.back();
    return s;
  }
}

// The network's number for a move: from * 64 + to seen by the mover, promotions after that.
export function number(m, turn) {
  const x = turn > 0 ? 0 : 56, f = (m & 63) ^ x, t = ((m >> 6) & 63) ^ x, q = m >> 12;
  return q ? 4096 + ((f & 7) * 8 + (t & 7)) * 4 + (5 - q) : f * 64 + t;
}

// The key under which the opening book knows a position (the common "polyglot" numbers).
export function bookKey(b, random) {
  let h = 0n;
  const order = (q) => (Math.abs(q) - 1) * 2 + (q > 0 ? 1 : 0);
  for (let s = 0; s < 64; s++) if (b.p[s]) h ^= random[64 * order(b.p[s]) + s];
  for (let i = 0; i < 4; i++) if (b.castle >> i & 1) h ^= random[768 + i];
  if (b.ep >= 0) {
    const r = b.ep - 8 * b.turn, x = b.ep & 7;
    if ((x > 0 && b.p[r - 1] === b.turn) || (x < 7 && b.p[r + 1] === b.turn)) h ^= random[772 + x];
  }
  if (b.turn > 0) h ^= random[780];
  return h.toString(16).padStart(16, "0");
}
