"use strict";
// Guess the Player. The page gets the games only; the answers stay with the server until every question is answered.
const $ = (q) => document.querySelector(q);
const NAMES = { K: "king", Q: "queen", R: "rook", B: "bishop", N: "knight", P: "pawn" };
let test = null, tab = 0, view = [0, 0], seen = new Set(), pick = null, timer = null, began = 0, busy = false, error = "", review = null, tip = null;

for (let i = 0; i < 64; i++) $("#squares").append(document.createElement("div"));

function read(fen) {
  const at = {};
  fen.split("/").forEach((row, i) => {
    let f = 0;
    for (const c of row) if (c >= "1" && c <= "8") f += +c; else at["abcdefgh"[f++] + (8 - i)] = (c < "a" ? "w" : "b") + c.toUpperCase();
  });
  return at;
}

let men = [];
function setMen(at, turned) {
  const put = (m) => { const f = m.sq.charCodeAt(0) - 97, r = +m.sq[1] - 1; m.img.style.transform = `translate(${(turned ? 7 - f : f) * 100}%, ${(turned ? r : 7 - r) * 100}%)`; };
  const stay = [], rest = [], free = [...men];
  const take = (k) => { const i = free.findIndex(k); return i < 0 ? null : free.splice(i, 1)[0]; };
  for (const [sq, k] of Object.entries(at)) { const m = take((o) => o.sq === sq && o.k === k); m ? stay.push(m) : rest.push([sq, k]); }
  for (const [sq, k] of rest) {
    let m = take((o) => o.k === k);                     // a man that moved slides from where he stood
    if (!m) { m = { k, img: new Image() }; m.img.className = k[0]; m.img.src = `/pieces/${k}.svg`; m.img.alt = ""; $("#pieces").append(m.img); }
    m.sq = sq; stay.push(m);
  }
  for (const o of free) o.img.remove();
  (men = stay).forEach(put);
}

const game = () => review ? test.results.games[review.q][review.g] : test.games[tab], stop = () => { clearInterval(timer); timer = null; };

function draw() {
  const done = test.done;
  $("#play").hidden = done && !review; $("#done").hidden = !done || !!review;
  if (done && !review) return results();
  for (const q of ["#tabs", "#cards", "#tip", "#choices", "#known", "#lock", "#leave"]) $(q).hidden = done;
  $("#review").hidden = !done;
  const g = game(), i = view[tab], turned = g.you === "b", one = test.round === 1, last = i ? g.moves[i - 1] : "", at = read(g.positions[i]);
  setMen(at, turned);
  [...$("#squares").children].forEach((d, n) => {
    const x = n % 8, y = n >> 3, sq = turned ? "hgfedcba"[x] + (y + 1) : "abcdefgh"[x] + (8 - y);
    d.className = (x + y) % 2 ? "dark" : "";
    d.classList.toggle("last", !!last && (last.startsWith(sq) || last.slice(2, 4) === sq));
    d.classList.toggle("check", g.checks[i] === sq);
    d.innerHTML = (x === 0 ? `<i class="rank">${sq[1]}</i>` : "") + (y === 7 ? `<i class="file">${sq[0]}</i>` : "");
  });
  $("#question").textContent = done ? review.title : one ? `Which game did ${test.who} really play?` : "Which champion is this?";
  const s = $("#status");
  s.classList.toggle("bad", !!error);
  s.textContent = error || (done ? review.sub : one ? `Round 1, question ${test.number + 1} of ${test.one}` : `Round 2, question ${test.number + 1 - test.one} of ${test.total - test.one}`);
  if (!done) $("#tabs").hidden = !one;
  for (const b of $("#tabs").children) b.setAttribute("aria-pressed", +b.dataset.game === tab);
  const how = { 1: "He won", 0.5: "It ended in a draw", 0: "He lost" }[g.score];
  $("#side").textContent = `${done ? review.who : one ? test.who : "The champion"} plays ${g.you === "w" ? "White" : "Black"}, at the bottom of the board. ${how} after ${Math.ceil(g.sans.length / 2)} moves.`;
  const ol = $("#moves");
  ol.replaceChildren();
  g.sans.forEach((san, n) => {
    if (n % 2 === 0) { const li = document.createElement("li"), c = document.createElement("span"); c.textContent = `${n / 2 + 1}.`; li.append(c); ol.append(li); }
    const b = document.createElement("button");
    b.textContent = san; b.onclick = () => look(n + 1);
    if (n + 1 === i) { b.className = "now"; b.setAttribute("aria-current", "true"); }
    ol.lastChild.append(b);
  });
  const now = ol.querySelector(".now");
  ol.scrollTop = now ? now.offsetTop - ol.offsetTop - ol.clientHeight / 2 : 0;
  $("#run").textContent = timer ? "Pause" : i === g.moves.length ? "Play again" : "Play the moves";
  $("#first").disabled = $("#back").disabled = !i;
  $("#last").disabled = $("#next").disabled = i === g.moves.length;
  if (done) { $("#review p").textContent = (review.moves.find((m) => m.ply + 1 === i) || { text: "" }).text; return; }
  $("#hint").hidden = !!tip; $("#tip p").hidden = !tip; $("#tip p").textContent = tip ? tip.hint : "";
  const names = one ? [[0, "Game A is real"], [1, "Game B is real"]] : Object.entries(test.names);
  $("#choices div").replaceChildren(...names.map(([v, t]) => {
    const b = document.createElement("button");
    b.textContent = t; b.disabled = !!tip && (tip.out || []).includes(v); b.setAttribute("aria-pressed", pick === v); b.onclick = () => { pick = v; draw(); };
    return b;
  }));
  const look2 = one && seen.size < 2;
  $("#known").lastChild.textContent = one ? " I already knew one of these games, so don't count it" : " I already knew this game, so don't count it";
  $("#lock").disabled = busy || pick === null || look2;
  $("#lock").textContent = look2 && pick !== null ? `Watch game ${seen.has(0) ? "B" : "A"} first` : "Lock in my answer";
}

function look(i, keep) {
  if (!keep) stop();
  view[tab] = Math.max(0, Math.min(i, game().moves.length));
  if (view[tab]) seen.add(tab);
  if (view[tab] === game().moves.length) stop();
  draw();
}

const make = (tag, text, cls) => Object.assign(document.createElement(tag), { textContent: text || "", className: cls || "" });

function styles() {
  return test.cards.map((c) => { const d = make("section"); d.append(make("h3", c.name), make("small", c.years), make("p", `${c.about} ${c.look}`)); return d; });
}

function results() {
  const r = test.results;
  $("#sums").replaceChildren(
    make("p", `Real or engine: ${r.one.right} of ${r.one.of} right. Guessing gets about ${Math.round(r.one.of / 2)}.`),
    make("p", `Who is it: ${r.two.right} of ${r.two.of} right. Guessing gets about ${Math.round(r.two.of / 5)}.`),
    ...(r.known ? [make("p", `${r.known} not counted, because you knew the game.`)] : []),
    ...(r.play.of ? [make("p", `Hidden opponents: ${r.play.right} of ${r.play.of} named.`)] : []));
  $("#note").textContent = error || (r.notes ? "Click a move to see it on the board. The moves are picked by measuring, and other champions make moves like these too, so no single game proves a style."
    : "The moves that show his style are not known for these games.");
  $("#list").replaceChildren(...r.rows.map((x, q) => {
    const li = make("li"), head = make("header"), one = x.round === 1;
    head.append(make("h3", one ? `Which did ${x.who} really play?` : "Who is it?"), make("span", x.known ? "Not counted" : x.right ? "Right" : "Wrong", x.right ? "yes" : ""));
    li.append(head, make("p", one ? `You said game ${x.said}. The real one was game ${x.truth}.` : `You said ${x.said}. It was ${x.truth}.`));
    r.games[q].forEach((g, n) => {
      const d = make("div"), note = r.notes && r.notes[q][n], what = (one ? `Game ${"AB"[n]}, ` : "") + (g.real ? "a real game" : "played by the engine");
      const open = (ply, moves) => { review = { q, g: n, who: x.who, moves, title: x.who, sub: what[0].toUpperCase() + what.slice(1) + (note && note.title ? `: ${note.title}` : "") }; tab = 0; view = [ply, 0]; draw(); scrollTo(0, 0); };
      d.append(make("h4", what[0].toUpperCase() + what.slice(1)), ...(note && note.title ? [make("small", note.title)] : []));
      if (note) {
        if (!note.typical) d.append(make("p", note.why));
        for (const m of note.moves) { const p = make("p", "", "move"), b = make("button", m.move); b.onclick = () => open(m.ply + 1, note.moves); p.append(b, make("span", m.text)); d.append(p); }
      }
      li.append(d);
    });
    return li;
  }));
  $("#all").replaceChildren(...styles());
}

function begin(d) {
  test = d; tab = 0; view = [0, 0]; seen = new Set(); pick = null; error = ""; tip = null; review = null; began = Date.now(); stop();
  $("#known input").checked = false; $("#cards").open = false; $("#cards div").replaceChildren(...styles());
  draw();
}

async function ask(act, body) {
  const r = await fetch("/" + act, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }), d = await r.json();
  if (!r.ok) throw new Error(d.error);
  return d;
}
async function act(work) {
  if (busy) return;
  busy = true; error = ""; stop(); draw();
  try { await work(); } catch (e) { error = e instanceof TypeError ? "The program is closed. Start it again, then reload this page." : `This did not work: ${e.message}.`; }
  busy = false; draw();
}
$("#lock").onclick = () => act(async () => begin(await ask("answer", { number: test.number, answer: pick, known: $("#known input").checked, seconds: Math.round((Date.now() - began) / 1000) })));
$("#hint").onclick = () => act(async () => { tip = await ask("hint", { number: test.number }); if ((tip.out || []).includes(pick)) pick = null; });
$("#more").onclick = () => act(async () => { begin(await ask("again", {})); scrollTo(0, 0); });
$("#review button").onclick = () => { const q = review.q; review = null; stop(); draw(); $("#list").children[q].scrollIntoView({ block: "center" }); };
for (const b of $("#tabs").children) b.onclick = () => { stop(); tab = +b.dataset.game; draw(); };
$("#first").onclick = () => look(0);
$("#back").onclick = () => look(view[tab] - 1);
$("#next").onclick = () => look(view[tab] + 1);
$("#last").onclick = () => look(game().moves.length);
$("#run").onclick = () => {
  if (timer) { stop(); return draw(); }
  if (view[tab] === game().moves.length) view[tab] = 0;
  timer = setInterval(() => look(view[tab] + 1, true), 1100);
  look(view[tab] + 1, true);
};
document.addEventListener("keydown", (e) => {
  if (!test || (test.done && !review) || $("#intro").open) return;
  if (e.key === "ArrowLeft") look(view[tab] - 1); else if (e.key === "ArrowRight") look(view[tab] + 1);
});

(async () => {
  try {
    begin(await (await fetch("/test")).json());
    if (!test.number && !test.done) $("#intro").showModal();
  } catch { document.body.textContent = "The test window is closed. Start it again, then reload this page."; }
})();
