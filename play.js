// The board. Rules, networks and calculation all run in this page; nothing about the game is sent anywhere.
import { Board, name, uci } from "./engine/chess.js";
import { Player, Shared, divide } from "./engine/player.js";
const $ = (q) => document.querySelector(q), KIND = ".PNBRQK", WORD = ["", "pawn", "knight", "bishop", "rook", "queen", "king"];
const CORNER = ["", "bR", "bK", "", "", "bP", "", "bP", "", "", "wN", "", "", "wQ", "", ""], SLOW = 20;      // seconds a move from which the quicker look is suggested
let all = {}, who = "", short = "", shared = null, him = null, speed = null, wish = null;
let b = new Board(), you = 1, up = 1, line = [], sans = [], picked = -1, busy = true, game = 0, men = [], idle = Promise.resolve();

const xy = (s) => (up > 0 ? [s & 7, 7 - (s >> 3)] : [7 - (s & 7), s >> 3]);
const say = (t, state = "") => { $("#status").textContent = t; $("#status").className = state; };
function ending() {
  const L = b.legal();
  if (!L.length) return b.check() ? (b.turn === you ? `Checkmate. ${short} wins.` : "Checkmate. You win.") : "Draw: stalemate.";
  return b.tooFew() ? "Draw: neither side can give mate." : b.repeated(3) ? "Draw: the position came up three times." : b.half >= 100 ? "Draw: fifty moves without a capture or pawn move." : "";
}

function draw() {
  const mine = !busy && b.turn === you && !ending(), goals = mine && picked >= 0 ? b.legal().filter((m) => (m & 63) === picked).map((m) => (m >> 6) & 63) : [], last = line[line.length - 1], king = b.check() ? b.k[b.turn > 0 ? 0 : 1] : -1;
  for (const q of $("#squares").children) {
    const s = +q.dataset.s, [x, y] = xy(s), p = b.p[s];
    q.style.order = y * 8 + x;
    q.className = ["", ((s >> 3) + s) % 2 ? "" : "dark", last !== undefined && ((last & 63) === s || ((last >> 6) & 63) === s) ? "last" : "", picked === s ? "picked" : "", king === s ? "check" : "", goals.includes(s) ? "goal" : "", goals.includes(s) && p ? "taken" : ""].join(" ");
    q.setAttribute("aria-label", name(s) + (p ? `, ${p > 0 ? "white" : "black"} ${WORD[Math.abs(p)]}` : "") + (goals.includes(s) ? ", can move here" : ""));
    q.innerHTML = (x === 0 ? `<i class="rank">${(s >> 3) + 1}</i>` : "") + (y === 7 ? `<i class="file">${"abcdefgh"[s & 7]}</i>` : "");
  }
  const old = men, used = new Set(); men = [];                 // a man that moved slides from where he stood
  const need = [...b.p].map((p, s) => [s, p]).filter(([, p]) => p);
  for (const exact of [true, false]) for (const [s, p] of need) {
    if (men.some((m) => m.s === s)) continue;
    let m = old.find((o) => !used.has(o) && o.p === p && (!exact || o.s === s));
    if (!m && exact) continue;
    if (!m) { m = { p, img: new Image() }; m.img.src = `data/pieces/${p > 0 ? "w" : "b"}${KIND[Math.abs(p)]}.svg`; m.img.className = p > 0 ? "w" : "b"; m.img.alt = ""; $("#pieces").append(m.img); }
    used.add(m); men.push({ ...m, s }); const [x, y] = xy(s); m.img.style.transform = `translate(${x * 100}%, ${y * 100}%)`;
  }
  for (const o of old) if (!used.has(o)) o.img.remove();
  $("#moves").innerHTML = sans.length ? "" : `<li class="none">${mine ? "Click a piece to begin." : ""}</li>`;
  sans.forEach((t, i) => { if (i % 2 === 0) { const li = document.createElement("li"); li.innerHTML = `<span>${i / 2 + 1}.</span>`; $("#moves").append(li); } $("#moves").lastChild.append(Object.assign(document.createElement("span"), { textContent: t })); });
  $("#moves").scrollTop = 1e9;
  $("#undo").disabled = !him || sans.length < (you > 0 ? 1 : 2);
}

function play(m) { sans.push(b.san(m)); b.push(m); line.push(m); picked = -1; }

async function reply() {
  const now = game;
  if (ending()) { busy = false; draw(); return say(ending()); }
  if (b.turn === you) { busy = false; draw(); return say(b.check() ? "Check. Your move." : "Your move."); }
  busy = true; draw(); say(`${short} is thinking`, "thinking"); $("#bar").hidden = false; $("#bar").value = 0;
  const t = performance.now(), want = $("#depth").value;
  try {
    const c = await him.choose(b.copy(), { plan: plans()[want], told: (x) => { if (now !== game) throw new Error("stopped"); $("#bar").value = x; } });
    if (now !== game) return;
    play(c.move); $("#card").textContent = `His last move took ${((performance.now() - t) / 1000).toFixed(1)} seconds${c.source === "book" ? " and comes from his own openings" : ""}.`;
  } catch (e) { if (now !== game) return; busy = false; draw(); $("#bar").hidden = true; return say(`Something went wrong: ${e.message} Reload the page to try again.`, "bad"); }
  $("#bar").hidden = true; return reply();
}

const plans = () => ({ own: him.own, 384: divide(384, him.own), 0: divide(0, him.own) });
const words = (x) => (x < 1.5 ? "about a second" : x < 50 ? `about ${Math.round(x)} seconds` : x < 100 ? "about a minute" : `about ${Math.round(x / 60)} minutes`);

// Seconds for a few positions at a time, from which the time of a whole move follows.
async function measure() {
  const time = async (n) => { const T = [], X = new Uint32Array(192 * n).fill(0x01010101); for (let i = 0; i < 6; i++) { const t = performance.now(); await shared.masters.run(X, { moves: true, judge: true }); T.push(performance.now() - t); } return T.sort((a, c) => a - c)[2] / 1000; };
  await time(1); speed = [[3, await time(3)], [6, await time(6)], [13, await time(13)]];
}
function guess({ shortlist, looks, focus }) {
  const at = (n) => { const [[a, x], [c, y]] = n <= 6 ? speed.slice(0, 2) : speed.slice(1); return x + (y - x) * (n - a) / (c - a); };
  return 7 * at(13) + looks * at(shortlist) + (focus ? (focus[1] - looks) * at(focus[0]) : 0);
}
function depths() {
  const p = plans(), s = Object.fromEntries(Object.entries(p).map(([k, x]) => [k, guess(x)]));
  $("#depth").replaceChildren(...[["own", "His tested setting"], ["384", "A quicker look"], ["0", "Instinct only"]].map(([k, t]) => new Option(`${t}, ${words(s[k])} a move`, k)));
  $("#depth").value = wish || (s.own > SLOW ? "384" : "own"); $("#depth").disabled = false;
}

const loading = (what, size) => (n) => { $("#bar").value = Math.min(1, n / size); say(`Loading ${what}, ${Math.round(n / 1e6)} of ${Math.round(size / 1e6)} MB`); };
// Stops what is going on, then starts a game. The old thinking ends at its next look.
function begin(id, side, moves = []) {
  const now = ++game;
  idle = idle.then(async () => {
    if (now !== game) return;
    busy = true; you = side; b = new Board(); line = []; sans = []; picked = -1; $("#promote").hidden = true; $("#card").textContent = "";
    for (const m of moves) play(m);
    draw();
    try {
      if (!him || him.name !== id) {
        him?.forget(); him = null; $("#depth").disabled = true; $("#bar").hidden = false; draw(); say("Loading");
        if (!shared) { const s = await Shared.load("data", loading("the players", 57.5e6)); await (shared = s).masters.run(new Uint32Array(192)); say("Measuring how fast this computer is"); await measure(); }
        him = await Player.load(shared, id);
        if (now !== game) return;
        depths();
      }
    } catch (e) { $("#bar").hidden = true; return say(e.message, "bad"); }
    $("#bar").hidden = true;
    await reply();
  });
}

function pick(s) {
  if (busy || b.turn !== you || ending()) return;
  const ways = b.legal().filter((m) => (m & 63) === picked && ((m >> 6) & 63) === s);
  if (!ways.length) { picked = b.p[s] * you > 0 && picked !== s ? s : -1; return draw(); }
  const go = (m) => { $("#promote").hidden = true; play(m); busy = true; idle = reply(); };
  if (ways.length === 1) return go(ways[0]);
  $("#promote").replaceChildren(...ways.map((m) => { const q = document.createElement("button"); q.innerHTML = `<img src="data/pieces/${you > 0 ? "w" : "b"}${KIND[m >> 12]}.svg" alt="${WORD[m >> 12]}" width="100%">`; q.onclick = (e) => { e.stopPropagation(); go(m); }; return q; }));
  $("#promote").hidden = false; $("#promote").firstChild.focus();
}

function show(start) {
  $("#start").hidden = !start; $("#play").hidden = start; $("#return").hidden = !who;
  document.body.dataset.theme = start ? "neutral" : who; document.title = start ? "Play the Champions" : `Play ${short}`;
  scrollTo(0, 0);
}
function cards() {
  $(".cards").replaceChildren(...Object.entries(all).map(([id, p], n) => {
    const c = document.createElement("label"), mini = document.createElement("span"), text = document.createElement("span");
    c.className = "card"; c.dataset.theme = id; mini.className = "mini"; mini.setAttribute("aria-hidden", "true");
    CORNER.forEach((k, i) => { const d = document.createElement("span"); d.className = (i + (i >> 2)) % 2 ? "dark" : ""; if (k) d.append(Object.assign(new Image(), { src: `data/pieces/${k}.svg`, alt: "", className: k[0] })); mini.append(d); });
    for (const [tag, t] of [["b", p.name], ["small", p.years], ["em", p.about]]) text.append(Object.assign(document.createElement(tag), { textContent: t }));
    c.append(Object.assign(document.createElement("input"), { type: "radio", name: "who", value: id, checked: n === 0, onchange: label }), mini, text);
    return c;
  }));
  label();
}
const label = () => { $("#begin").textContent = `Play ${all[$("#start").who.value].name.split(" ").pop()}`; };

for (let s = 0; s < 64; s++) { const q = document.createElement("button"); q.dataset.s = s; q.onclick = () => pick(s); $("#squares").append(q); }
$("#promote").onclick = () => { $("#promote").hidden = true; picked = -1; draw(); };
$("#depth").onchange = () => { wish = $("#depth").value; };
$("#flip").onclick = () => { up = -up; draw(); };
$("#again").onclick = () => show(true);
$("#return").onclick = () => show(false);
$("#undo").onclick = () => begin(who, you, line.slice(0, line.length - (b.turn === you ? 2 : 1)));
$("#start").onsubmit = (e) => {
  e.preventDefault();
  const f = $("#start"), side = f.color.value === "random" ? (Math.random() < 0.5 ? 1 : -1) : f.color.value === "white" ? 1 : -1;
  who = f.who.value; short = all[who].name.split(" ").pop(); up = side;
  $("#name").textContent = all[who].name; $("#years").textContent = all[who].years;
  show(false); begin(who, side);
};
const list = await (await fetch("data/players.json")).json();
all = Object.fromEntries(["tal", "nezhmetdinov", "fischer", "kasparov", "carlsen"].filter((k) => list[k]).map((k) => [k, list[k]]));
cards();
