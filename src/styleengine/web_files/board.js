"use strict";
// Shows the game the server holds. The rules and the engine live there.
const $ = (q) => document.querySelector(q);
const AT = location.pathname === "/hidden" ? "/hidden/" : "/";            // which of the two games this page shows
const NAMES = { K: "king", Q: "queen", R: "rook", B: "bishop", N: "knight", P: "pawn" };
let game = null, view = 0, thinking = null, starting = false, picked = null, turned = false, busy = false, error = "", men = [], drag = null, sure = false;

const xy = (sq) => {
  const f = sq.charCodeAt(0) - 97, r = +sq[1] - 1;
  return turned ? [7 - f, r] : [f, 7 - r];
};
const place = (img, sq) => { const [x, y] = xy(sq); img.style.transform = `translate(${x * 100}%, ${y * 100}%)`; };

function read(fen) {
  const at = {};
  fen.split("/").forEach((row, i) => {
    let f = 0;
    for (const c of row) {
      if (c >= "1" && c <= "8") f += +c;
      else at["abcdefgh"[f++] + (8 - i)] = (c < "a" ? "w" : "b") + c.toUpperCase();
    }
  });
  return at;
}

function setMen(at) {
  // Men that stayed keep their picture; a man that moved slides from where he stood.
  const need = Object.entries(at), old = men, stay = new Set();
  men = [];
  const rest = need.filter(([sq, k]) => {
    const m = old.find((o) => o.sq === sq && o.k === k && !stay.has(o));
    if (m) { stay.add(m); men.push(m); }
    return !m;
  });
  for (const [sq, k] of rest) {
    let m = old.find((o) => o.k === k && !stay.has(o));
    if (!m) {
      m = { k, img: new Image() };
      m.img.src = `/pieces/${k}.svg`; m.img.className = k[0]; m.img.alt = ""; m.img.draggable = false;
      $("#pieces").append(m.img);
    }
    m.sq = sq; stay.add(m); men.push(m);
  }
  for (const o of old) if (!stay.has(o)) o.img.remove();
  for (const m of men) { m.img.classList.remove("held"); place(m.img, m.sq); }
}

const live = () => game && view === game.positions.length - 1;
const goals = (sq) => (live() && !busy ? game.legal.filter((m) => m.startsWith(sq)).map((m) => m.slice(2, 4)) : []);

function draw() {
  if (!game) return;
  $("#start").hidden = !starting; $("#play").hidden = starting;
  document.body.dataset.theme = starting ? "neutral" : game.theme;
  if (starting) { document.title = game.blind ? "Hidden opponent" : "Play the Champions"; return; }
  const at = read(game.positions[view]), last = view ? game.moves[view - 1] : "", to = picked ? goals(picked) : [];
  setMen(at);
  for (const b of $("#squares").children) {
    const sq = b.dataset.sq, [x, y] = xy(sq), k = at[sq];
    b.style.order = y * 8 + x;
    b.className = (sq.charCodeAt(0) + +sq[1]) % 2 ? "" : "dark";
    b.classList.toggle("last", !!last && (last.startsWith(sq) || last.slice(2, 4) === sq));
    b.classList.toggle("picked", picked === sq);
    b.classList.toggle("check", game.checks[view] === sq);
    b.classList.toggle("goal", to.includes(sq));
    b.classList.toggle("taken", to.includes(sq) && !!k);
    b.setAttribute("aria-label", sq + (k ? `, ${k[0] === "w" ? "white" : "black"} ${NAMES[k[1]]}` : "") + (to.includes(sq) ? ", can move here" : ""));
    b.innerHTML = (x === 0 ? `<i class="rank">${sq[1]}</i>` : "") + (y === 7 ? `<i class="file">${sq[0]}</i>` : "");
  }

  $("#name").textContent = game.name;
  $("#years").textContent = game.blind && game.blind.open ? "One of the five champions" : game.eraname;
  $("#me").textContent = `You play ${game.you === "w" ? "White" : "Black"}`;
  ticking();
  document.title = game.blind ? "Hidden opponent" : `Play ${game.short}`;
  const mine = game.turn === game.you, s = $("#status");
  s.classList.toggle("bad", !!error);
  s.textContent = error || (game.result ? game.result[1] : game.said ||
    (!live() ? "Looking back. Press the right arrow key to return." : mine ? (game.checks[view] ? "Check. Your move." : "Your move.") : `${game.short} is thinking`));
  s.classList.toggle("thinking", !error && !game.result && live() && !mine);
  $("#offer").hidden = !game.offer || busy;
  $("#offer p").textContent = `${game.short} offers a draw.`;

  const q = game.blind, over20 = q && q.moves >= 20;
  $("#guess").hidden = !q || (q.open && !game.result);
  if (q) {                              // round 3 of Guess the Player
    $("#guess p").textContent = !q.open ? `It was ${q.truth}.` : over20 ? "Who was it?" : "Too short to tell. Start a new game.";
    $("#guess div").replaceChildren(...(q.open && over20 ? Object.entries(q.names).map(([v, t]) => {
      const b = document.createElement("button");
      b.textContent = t; b.disabled = busy; b.onclick = () => send("guess", { answer: v });
      return b;
    }) : q.open ? [] : [Object.assign(document.createElement("a"), { href: "/quiz", textContent: "Back to Guess the Player" })]));
  }

  const ol = $("#moves");
  ol.replaceChildren();
  if (!game.sans.length) ol.innerHTML = `<li class="none">${mine ? "Click or drag a piece to begin." : ""}</li>`;
  game.sans.forEach((san, i) => {
    if (i % 2 === 0) { const li = document.createElement("li"); li.innerHTML = `<span>${i / 2 + 1}.</span>`; ol.append(li); }
    const b = document.createElement("button");
    b.textContent = san; b.onclick = () => look(i + 1);
    if (i + 1 === view) { b.className = "now"; b.setAttribute("aria-current", "true"); }
    ol.lastChild.append(b);
  });
  const now = ol.querySelector(".now");
  if (now) ol.scrollTop = now.offsetTop - ol.offsetTop - ol.clientHeight + now.offsetHeight + 4;

  $("#advanced").hidden = !!q;
  const known = game.chance !== null;
  $("#eval").hidden = !!q || !$("#show").checked;
  $("#eval").firstChild.firstChild.textContent = known ? `${game.short}'s own view` : "He gives his view once he is out of his known openings.";
  $("#eval").firstChild.lastChild.textContent = known ? `${Math.round(100 * game.chance)}% for him` : "";
  $("#eval meter").value = known ? game.chance : 0;
  $("#used").textContent = game.changed ? "This game uses changed settings, so he may play less like himself." : "This game uses his tested settings.";
  const t = $("#thoughts");
  t.hidden = !game.thoughts.length;
  t.querySelector("h2").textContent = `What ${game.short} considered${game.thoughts.some((m) => m.book) ? " (from his openings)" : ""}`;
  t.querySelector("ul").replaceChildren(...game.thoughts.map((m) => {
    const li = document.createElement("li");
    li.className = m.played ? "played" : "";
    li.innerHTML = `<span></span><meter max="100" value="${m.chance}"></meter><span>${m.chance < 1 ? "under 1" : Math.round(m.chance)}%</span>`;
    li.querySelector("span").textContent = m.san + (m.played ? ", played" : "");
    return li;
  }));

  const over = !!game.result, own = game.sans.length > (game.you === "w" ? 0 : 1);
  $("[data-act=takeback]").disabled = busy || !own;
  $("#ask").disabled = busy || over || !mine || !game.sans.length || game.offer;
  $("#resign").disabled = busy || over || !game.sans.length;
  $("#resign").textContent = sure ? "Really resign?" : "Resign";
  $("#resign").classList.toggle("sure", sure);
  $("#again").disabled = busy;
  $("#save").setAttribute("aria-disabled", !game.sans.length);
}

// The server keeps the time. The page only counts along between two answers.
const face = (s) => { s = Math.max(0, Math.ceil(s)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
function ticking() {
  const c = game && game.clock, past = (performance.now() - got) / 1000, his = thinking && game.moves.length > 1;
  $("#he").hidden = $("#mine").hidden = !c;
  if (!c) return;
  const you = c.you - (c.running ? past : 0), he = c.he - (his ? past : 0);
  for (const [q, s, on] of [["#he", he, his], ["#mine", you, c.running]]) { $(q).textContent = face(s); $(q).classList.toggle("on", !!on); $(q).classList.toggle("low", s < 30); }
  if (c.running && you <= 0 && !busy) send("flag");
}
let got = 0;
setInterval(ticking, 250);

function look(i) {
  view = Math.max(0, Math.min(i, game.positions.length - 1));
  picked = null;
  draw();
}

async function call(act, body = {}) {
  const r = await fetch(AT + act, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const d = await r.json();
  if (!r.ok) throw new Error(d.error);
  game = d; got = performance.now(); view = d.positions.length - 1;
}

async function send(act, body) {
  if (busy) return;
  busy = true; error = ""; picked = null; sure = false;
  try {
    if (act) await call(act, body);
    if (act === "new") turned = game.you === "b";
    draw();
    if (!game.result && game.turn !== game.you) { thinking = true; draw(); await call("reply"); }
  } catch (e) {
    error = e instanceof TypeError ? "The engine window is closed. Start it again, then reload this page." : `Something went wrong: ${e.message}. Reload the page to try again.`;
  }
  busy = false; thinking = null;
  draw();
}

function tryMove(from, to) {
  const ways = game.legal.filter((m) => m.slice(0, 4) === from + to);
  if (!ways.length || busy || !live()) return false;
  if (ways.length === 1) { send("move", { move: ways[0] }); return true; }
  const box = $("#promote");
  box.replaceChildren(...["q", "r", "b", "n"].map((p) => {
    const b = document.createElement("button");
    b.innerHTML = `<img src="/pieces/${game.you + p.toUpperCase()}.svg" alt="${NAMES[p.toUpperCase()]}" width="100%">`;
    b.onclick = (e) => { e.stopPropagation(); box.hidden = true; send("move", { move: from + to + p }); };
    return b;
  }));
  box.hidden = false; box.firstChild.focus();
  return true;
}

// Squares are real buttons, so Tab and Enter work too.
for (let r = 8; r; r--) for (const f of "abcdefgh") {
  const b = document.createElement("button");
  b.dataset.sq = f + r;
  b.onclick = (e) => { if (e.detail === 0) choose(f + r); };       // keyboard only; the mouse is handled below
  $("#squares").append(b);
}
function choose(sq) {
  if (picked && picked !== sq && tryMove(picked, sq)) return;
  picked = picked !== sq && goals(sq).length ? sq : null;
  draw();
}

const board = $("#board"), under = (e) => {
  const q = board.getBoundingClientRect(), x = Math.floor((e.clientX - q.left) / q.width * 8), y = Math.floor((e.clientY - q.top) / q.height * 8);
  if (x < 0 || y < 0 || x > 7 || y > 7) return null;
  return turned ? "hgfedcba"[x] + (y + 1) : "abcdefgh"[x] + (8 - y);
};
board.addEventListener("pointerdown", (e) => {
  if (e.button || !game || !$("#promote").hidden) return;
  const sq = under(e);
  if (picked && picked !== sq && tryMove(picked, sq)) return;
  const was = picked === sq;
  picked = goals(sq).length ? sq : null;
  draw();
  if (picked) { drag = { sq, was, m: men.find((m) => m.sq === sq), x: e.clientX, y: e.clientY, far: false }; board.setPointerCapture(e.pointerId); }
});
board.addEventListener("pointermove", (e) => {
  if (!drag) return;
  if (!drag.far && Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 5) return;
  drag.far = true;
  const q = board.getBoundingClientRect(), s = q.width / 8;
  drag.m.img.classList.add("held");
  drag.m.img.style.transform = `translate(${e.clientX - q.left - s / 2}px, ${e.clientY - q.top - s / 2}px)`;
});
const drop = (e) => {
  if (!drag) return;
  const d = drag, to = e.type === "pointerup" ? under(e) : null;
  drag = null;
  if (d.far) { if (!to || to === d.sq || !tryMove(d.sq, to)) { picked = null; draw(); } }
  else if (d.was) { picked = null; draw(); }
};
board.addEventListener("pointerup", drop);
board.addEventListener("pointercancel", drop);
$("#promote").onclick = () => { $("#promote").hidden = true; picked = null; draw(); };

for (const b of document.querySelectorAll("[data-act]")) b.onclick = () => {
  if (b.id === "resign" && !sure) { sure = true; draw(); setTimeout(() => { sure = false; draw(); }, 4000); return; }
  send(b.dataset.act);
};
$("#flip").onclick = () => { turned = !turned; picked = null; draw(); };

$("#show").onchange = draw;
$("#save").href = AT + "game.pgn";

// The start screen. Every card shows the same corner of the board in its player's own look.
const ORDER = ["Tal", "Nezhmetdinov", "Fischer", "Kasparov", "Carlsen"], CORNER = ["", "bR", "bK", "", "", "bP", "", "bP", "", "", "wN", "", "", "wQ", "", ""];
const form = $("#start");
function cards() {
  const who = game.blind ? [] : ORDER.map((id) => game.players.find((p) => p.id === id)).filter(Boolean);
  form.querySelector("h1").textContent = game.blind ? "Play a hidden opponent" : "Choose your opponent";
  $(".cards").hidden = $("#times").hidden = $("#options").hidden = !!game.blind;
  $(".cards").replaceChildren(...who.map((p) => {
    const c = document.createElement("label"), mini = document.createElement("span"), text = document.createElement("span"), i = document.createElement("input");
    c.className = "card"; c.dataset.theme = p.id.toLowerCase();
    Object.assign(i, { type: "radio", name: "who", value: p.id, checked: p.id === (game.who === "Base" ? ORDER[0] : game.who), onchange: chosen });
    mini.className = "mini"; mini.setAttribute("aria-hidden", "true");
    CORNER.forEach((k, n) => {
      const d = document.createElement("span");
      d.className = (n + (n >> 2)) % 2 ? "dark" : "";
      if (k) { const m = new Image(); m.src = `/pieces/${k}.svg`; m.alt = ""; m.className = k[0]; d.append(m); }
      mini.append(d);
    });
    for (const [tag, t] of [["b", p.name], ["small", p.years], ["em", p.about]]) text.append(Object.assign(document.createElement(tag), { textContent: t }));
    c.append(i, mini, text);
    return c;
  }));
  $("#return").hidden = !game.begun;
  if (game.blind) Object.assign($("#quiz"), { textContent: "Back to Guess the Player" });
}
function chosen() {
  if (game.blind) { $("#begin").textContent = "Start game"; return; }
  const p = game.players.find((x) => x.id === form.who.value), e = Object.entries(p.eras), base = form.base.checked;
  $("#era").hidden = base || e.length < 2;
  const was = form.era.value;
  form.era.replaceChildren(...e.map(([v, t]) => new Option(t, v)));
  if (e.some(([v]) => v === was)) form.era.value = was;
  $("#begin").textContent = `Play ${base ? "the untuned model" : p.name.split(" ").pop()}`;
}
form.base.onchange = chosen;
const open = () => { starting = true; cards(); chosen(); draw(); scrollTo(0, 0); };
$("#again").onclick = open;
$("#return").onclick = () => { starting = false; draw(); };
form.onsubmit = async (e) => {
  e.preventDefault();
  if (busy) return;
  starting = false;
  await send("new", game.blind ? { color: form.color.value } : { color: form.color.value, clock: form.clock.value, who: form.base.checked ? "Base" : form.who.value,
    era: form.base.checked ? "Prime" : form.era.value || "Prime", thinking: form.thinking.value, variety: form.variety.value, book: form.book.checked, guard: form.guard.checked });
};
document.addEventListener("keydown", (e) => {
  if (!game || starting || e.target.matches("select, input")) return;
  if (e.key === "ArrowLeft") look(view - 1);
  else if (e.key === "ArrowRight") look(view + 1);
  else if (e.key === "Escape") { $("#promote").hidden = true; picked = null; draw(); }
});

(async () => {
  try {
    game = await (await fetch(AT + "state")).json();
    got = performance.now(); view = game.positions.length - 1; turned = game.you === "b";
    if (!game.begun) return open();
    draw();
    send(null);                       // he may owe a move after a reload
  } catch { document.body.textContent = "The engine window is closed. Start it again, then reload this page."; }
})();
