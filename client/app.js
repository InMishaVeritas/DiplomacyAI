/* DiplomacyAI web client: one seat, talking only to the public /v1 API with that seat's key (ADR-002, milestone 4).
   Game rules live in the engine: this page shows what the API says (legal orders, checks, verdicts) and never
   decides a rule itself. Text from other seats is always inserted as text, never as HTML. */
"use strict";

const S = { gid: null, key: null, game: null, view: null, legal: null, messages: [], commitments: [], cursor: null, terms: [],
            map: null, image: null, lastResult: null, selected: null };
const $ = (id) => document.getElementById(id);

// --- the API ------------------------------------------------------------------------------------------------
async function api(method, path, body) {
  const r = await fetch(`/v1${path}`, {
    method, headers: { "Authorization": `Bearer ${S.key}`, ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = r.status === 204 ? null : await r.json().catch(() => null);
  if (!r.ok) throw Object.assign(new Error((data && (data.detail || data.title)) || `${r.status}`), { status: r.status, data });
  return data;
}
const G = (path = "") => `/games/${S.gid}${path}`;

function say(text, error = false) {
  $("status").textContent = inWords(text);
  $("status").className = error ? "error" : "";
}

// --- small DOM helpers (text only) ---------------------------------------------------------------------------
function el(tag, props = {}, ...children) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") e.className = v; else if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else e[k] = v;
  }
  for (const c of children) if (c !== null && c !== undefined) e.append(c instanceof Node ? c : inWords(String(c)));
  return e;
}
const title = (s) => (s ? s.charAt(0) + s.slice(1).toLowerCase() : "");

// --- terms: shown in words, built from the form ----------------------------------------------------------------
function termText(t) {
  const who = t.by === S.view.seat ? "You" : title(t.by);
  switch (t.type) {
    case "non_aggression": return `${who} will not attack ${t.toward === S.view.seat ? "you" : title(t.toward)}`;
    case "keep_out": return `${who} will keep out of ${(t.provinces || []).join(", ")}`;
    case "hold": return `${who} will hold in ${t.unit}`;
    case "move": return `${who} will move ${t.unit ? t.unit + " " : ""}to ${t.target}`;
    case "support_hold": return `${who} will support ${t.target} in place${t.unit ? " from " + t.unit : ""}`;
    case "support_move": return `${who} will support ${t.supported ? t.supported + " " : "a move "}into ${t.target}${t.unit ? " from " + t.unit : ""}`;
    case "alliance": return `${who} allies with ${title(t.toward)}${t.against ? " against " + title(t.against) : ""}`;
    default: return `${who}: ${t.type.replace(/_/g, " ")}`;
  }
}

function contentBlock(m) {
  const c = m.content;
  if (!c) return null;
  const box = el("div", { class: "terms" });
  if (c.kind === "proposal") {
    box.append(el("div", {}, el("strong", {}, "Proposal"), c.phase ? ` for ${season(c.phase)}` : "", c.until ? ` until ${season(c.until)}` : ""));
    box.append(el("ul", {}, ...c.terms.map((t) => el("li", {}, termText(t)))));
    if (c.kind === "proposal" && m.sender !== S.view.seat && expired(m)) box.append(el("div", { class: "small" }, "Expired."));
    else if (canAnswer(m)) {
      box.append(el("div", { class: "row" },
        el("button", { type: "button", onclick: () => answer(m, "accept") }, "Accept"),
        el("button", { type: "button", onclick: () => answer(m, "refuse") }, "Refuse")));
    }
  } else if (c.kind === "answer") {
    box.append(el("span", { class: c.answer }, c.answer === "accept" ? "Accepted" : "Refused"), ` letter #${m.reply_to}`);
  } else if (c.kind === "intent") {
    box.append(el("strong", {}, "Declares: "), c.terms.map(termText).join("; "));
  } else if (c.kind === "threat") {
    box.append(el("strong", {}, "Threat: "), `if ${c.if.map(termText).join("; ")}, then ${c.then.map(termText).join("; ")}`);
  }
  return box;
}

/* Phase names order by year, then season (S, F, W), then step (M, R, A): enough to tell an expired proposal. */
const phaseKey = (p) => [Number(p.slice(1, 5)), "SFW".indexOf(p[0]), "MRA".indexOf(p[5])];
const phaseBefore = (a, b) => { const x = phaseKey(a), y = phaseKey(b); return x[0] - y[0] || x[1] - y[1] || x[2] - y[2]; };

function expired(m) {
  const c = m.content || {};
  return phaseBefore(c.until || c.phase || m.phase, S.view.phase) < 0;
}

/* S1906M → "Spring 1906", F1906R → "Autumn 1906 retreats", W1906A → "Winter 1906 builds". The code is the turn's
   id in the data; people only ever read the words, even inside a letter's own text or an API message. */
const TURN_CODE = /\b[SFW]\d{4}[MRA]\b/g;
const inWords = (text) => text.replace(TURN_CODE, (code) => season(code));
function season(phase) {
  if (!/^[SFW]\d{4}[MRA]$/.test(phase || "")) return phase || "";
  return `${{ S: "Spring", F: "Autumn", W: "Winter" }[phase[0]]} ${phase.slice(1, 5)}${{ M: "", R: " retreats", A: " builds" }[phase[5]]}`;
}

/* Seasons (negotiation_rounds 0): one stage per season, where letters and orders go together. */
function seasonal() {
  return S.game.rules.negotiation_rounds === 0;
}

function talking() {
  return S.view.stage === "negotiation" || (seasonal() && S.view.stage === "orders");
}

function canAnswer(m) {
  const me = S.view.seat;
  if (m.sender === me || !(m.to.includes(me) || m.to.includes("ALL")) || !talking() || expired(m)) return false;
  return !S.messages.some((x) => x.sender === me && String(x.reply_to) === String(m.id) && x.content && x.content.kind === "answer");
}

async function answer(m, verdict) {
  await act(() => api("POST", G("/messages"), { to: m.sender, reply_to: m.id, content: { kind: "answer", answer: verdict } }),
            verdict === "accept" ? "Accepted." : "Refused.");
}

// --- rendering ------------------------------------------------------------------------------------------------
function renderHeader() {
  const v = S.view, g = S.game;
  $("title").textContent = `${title(v.seat)}, ${title(v.me.power)}`;
  const round = v.stage === "negotiation" && v.round ? `, round ${v.round} of ${g.rules.negotiation_rounds}` : "";
  const deadline = v.deadline ? `, until ${new Date(v.deadline).toLocaleTimeString()}` : "";
  const stage = seasonal() ? "" : `: ${v.stage}${round}`;
  const others = g.seats.filter((s) => !s.eliminated && s.seat !== v.seat);
  const waiting = others.filter((s) => !(g.ready || []).includes(s.seat)).map((s) => title(s.seat));
  const who = v.me.ready && waiting.length ? ` · waiting for ${waiting.join(", ")}` : "";
  $("clock").textContent = g.status === "finished" ? "The game is over." : `${season(v.phase)}${stage}${deadline}${who}`;
  const ready = $("ready");
  ready.disabled = g.status !== "running" || !["negotiation", "orders"].includes(v.stage) || v.me.ready;
  ready.classList.toggle("is-ready", !!v.me.ready);
  ready.textContent = v.me.ready ? "Waiting for the others" : v.stage === "orders" ? `End turn (${season(v.phase)})` : "End round";
}

/* The briefing's Markdown subset (# headings, - lists, paragraphs, **bold**) as DOM nodes: never as HTML. */
function markdown(text) {
  const out = document.createDocumentFragment();
  let list = null, para = null;
  const inline = (s) => s.split(/\*\*(.+?)\*\*/).map((part, i) => (i % 2 ? el("strong", {}, part) : part));
  for (const raw of (text || "").split("\n")) {
    const line = raw.trim();
    if (!line) { list = para = null; continue; }
    const h = line.match(/^#{1,6}\s+(.*)$/), li = line.match(/^[-*]\s+(.*)$/);
    if (h) { out.append(el("h4", {}, ...inline(h[1]))); list = para = null; }
    else if (li) { if (!list) { list = el("ul"); out.append(list); para = null; } list.append(el("li", {}, ...inline(li[1]))); }
    else if (para) para.append(" ", ...inline(line));
    else { para = el("p", {}, ...inline(line)); out.append(para); list = null; }
  }
  return out;
}

function renderCourt(ambitions) {
  $("briefing").replaceChildren(markdown(S.view.me.briefing || ""));
  const a = ambitions[0];
  $("ambition").replaceChildren(...(a ? [el("h3", {}, `Secret ambition: ${a.kind}`), el("p", {}, a.text),
    el("p", { class: "small" }, (a.grades || []).map((g) => `${g.year}: ${g.grade}`).join(" · ") || "Not yet graded.")] : []));
  const seatOf = Object.fromEntries(S.game.seats.map((s) => [s.power, s.seat]));
  const rows = Object.entries(S.view.board).sort(([a], [b]) => a.localeCompare(b)).map(([power, b]) =>
    el("tr", { class: seatOf[power] === S.view.seat ? "me" : "" },
      el("td", {}, title(power)), el("td", {}, `${b.centres.length}: ${b.centres.join(" ")}`), el("td", {}, b.units.join(", "))));
  $("board").tBodies[0].replaceChildren(...rows);
  $("commitments").replaceChildren(...(S.commitments.length ? S.commitments.map((c) => el("li", {},
    termText(c.term), el("span", { class: "small" }, ` (${season(c.from_phase)}${c.until_phase !== c.from_phase ? " – " + season(c.until_phase) : ""}) `),
    ...c.verdicts.map((v) => el("span", { class: `verdict-${v.verdict}` }, ` ${season(v.phase)}: ${v.verdict}`)))) : [el("li", { class: "small" }, "None yet.")]));
}

function renderLetters() {
  const me = S.view.seat, others = S.game.seats.map((s) => s.seat).filter((s) => s !== me);
  const withSel = $("letters-with"), keep = withSel.value;
  withSel.replaceChildren(el("option", { value: "" }, "all correspondents"), ...others.map((s) => el("option", { value: s }, title(s))));
  withSel.value = keep;
  const shown = S.messages.filter((m) => !keep || m.sender === keep || m.to.includes(keep) || (m.to.includes("ALL") && m.sender === keep));
  $("letters").replaceChildren(...shown.slice().reverse().map((m) => el("li", { class: m.sender === me ? "mine" : "" },
    el("div", { class: "meta" }, `#${m.id} · ${season(m.phase)}${m.round ? " r" + m.round : ""} ·${title(m.sender)} → ${m.to.map(title).join(", ")}`),
    m.text ? el("div", { class: "text" }, m.text) : null, contentBlock(m))));
  const to = $("compose-to"), keepTo = to.value;
  to.replaceChildren(...others.map((s) => el("option", { value: s }, title(s))), el("option", { value: "ALL" }, "Everyone (public)"));
  if (keepTo) to.value = keepTo;
  renderTermForm();
}

function renderTermForm() {
  const me = S.view.seat, to = $("compose-to").value;
  const by = $("term-by"), keep = by.value;
  const parties = to === "ALL" ? S.game.seats.map((s) => s.seat) : [me, to];
  by.replaceChildren(...parties.map((s) => el("option", { value: s }, s === me ? "You" : title(s))));
  by.value = parties.includes(keep) ? keep : me;
  $("terms").replaceChildren(...S.terms.map((t, i) => el("li", {}, termText(t), " ",
    el("button", { type: "button", onclick: () => { S.terms.splice(i, 1); renderTermForm(); } }, "×"))));
  const phases = $("compose-phase");
  if (!phases.dataset.phase || phases.dataset.phase !== S.view.phase) {
    phases.dataset.phase = S.view.phase;
    phases.replaceChildren(el("option", { value: "" }, `this season (${season(S.view.phase)})`));
  }
}

function renderOrders(current) {
  const legal = S.legal, box = $("orders");
  S.selected = null;
  const builds = legal.builds_allowed || 0;
  $("builds").textContent = builds > 0 ? `You may build ${builds}.` : builds < 0 ? `You must disband ${-builds}.` : "";
  const chosen = Object.fromEntries((current || []).map((o) => [o.split(" ")[1].slice(0, 3), o]));
  box.replaceChildren(...Object.entries(legal.orders).map(([loc, opts]) => {
    const sel = el("select", { name: loc, onchange: drawMap }, el("option", { value: "" }, builds ? "(nothing)" : "(hold)"),
      ...opts.map((o) => el("option", { value: o }, o)));
    sel.value = chosen[loc] || "";
    return el("div", { class: "order" }, el("label", {}, loc), sel);
  }));
  if (!Object.keys(legal.orders).length) box.replaceChildren(el("p", { class: "small" }, "Nothing to order this season."));
}

// --- the map ------------------------------------------------------------------------------------------------
const powerOfSeat = (seat) => (S.game.seats.find((s) => s.seat === seat) || {}).power || seat;
const mapShows = () => document.querySelector('input[name="map-show"]:checked').value;
const orderSelect = (loc) => $("orders").querySelector(`select[name="${loc}"]`);

function targetsOf(loc) {
  return new Set((S.legal.orders[loc] || []).map(BoardMap.readOrder).filter((o) => o && o.kind === "move").map((o) => o.to));
}

function drawMap() {
  if (!S.map || !S.image || !S.view) return;
  const owner = {}, units = [];
  for (const [power, b] of Object.entries(S.view.board)) {
    b.centres.forEach((c) => { owner[c.slice(0, 3)] = power; });
    b.units.forEach((u) => units.push({ unit: u, power }));
  }
  let arrows = [];
  if (mapShows() === "draft") {
    arrows = chosenOrders().map((o) => ({ order: o, power: S.view.me.power }));
  } else if (S.lastResult) {
    arrows = Object.entries(S.lastResult.orders).flatMap(([seat, o]) => (o.orders || []).filter((x) => !x.implicit)
      .map((x) => ({ order: x.order, power: powerOfSeat(seat), failed: !["succeeded"].includes(x.outcome) })));
  }
  const names = Object.fromEntries(S.map.provinces.map((p) => [p.id, p.name]));
  BoardMap.draw($("map"), { image: S.image, owner, units, arrows, names, me: S.view.me.power, selected: S.selected,
    targets: S.selected ? targetsOf(S.selected) : new Set() }, { unit: clickUnit, province: clickProvince });
}

function clickUnit(loc) {
  if (S.selected && S.selected !== loc && targetsOf(S.selected).has(loc)) return clickProvince(loc);
  const options = S.legal.orders[loc];
  if (!options) { S.selected = null; return drawMap(); }
  const sel = orderSelect(loc);
  if (options.every((o) => o.endsWith(" D"))) { sel.value = sel.value ? "" : options[0]; return drawMap(); }  // disband or keep
  if (S.selected === loc) { sel.value = options.find((o) => o.endsWith(" H")) || ""; S.selected = null; }      // hold
  else S.selected = loc;
  setMapShows("draft");
  drawMap();
}

function clickProvince(prov) {
  if (S.selected && targetsOf(S.selected).has(prov)) {
    const options = S.legal.orders[S.selected].filter((o) => { const r = BoardMap.readOrder(o); return r && r.kind === "move" && r.to === prov; });
    orderSelect(S.selected).value = options.find((o) => !o.endsWith(" VIA")) || options[0];
    S.selected = null;
    return drawMap();
  }
  const builds = (S.legal.orders[prov] || []).filter((o) => o.endsWith(" B"));     // winter: click a home centre to cycle A, F, nothing
  if (builds.length) {
    const sel = orderSelect(prov), cycle = ["", ...builds];
    sel.value = cycle[(cycle.indexOf(sel.value) + 1) % cycle.length];
  }
  S.selected = null;
  drawMap();
}

function setMapShows(value) {
  document.querySelector(`input[name="map-show"][value="${value}"]`).checked = true;
}

/* Save the orders shown on the page. True if the engine took them; otherwise its reasons are shown. */
async function saveOrders() {
  if (!S.legal || (!Object.keys(S.legal.orders).length && !S.legal.builds_allowed)) return true;
  try {
    showCheck(await api("PUT", G("/orders"), { orders: chosenOrders() }), "Orders saved. You can change them until you are ready.");
    return true;
  } catch (e) {
    if (e.status === 422) { showCheck(e.data, "Refused: nothing was saved."); return false; }
    throw e;
  }
}

function chosenOrders() {
  return [...$("orders").querySelectorAll("select")].map((s) => s.value).filter(Boolean);
}

function showCheck(check, heading) {
  const bad = (check.verdicts || []).filter((v) => !v.ok);
  $("order-feedback").replaceChildren(el("p", {}, heading),
    ...bad.map((v) => el("div", { class: "issue" }, `${v.order}: ${v.reason || v.code}`,
      v.suggestions && v.suggestions.length ? ` (perhaps ${v.suggestions.slice(0, 3).join(" / ")})` : "")),
    ...(check.units_without_order && check.units_without_order.length ? [el("div", { class: "small" }, `Will hold: ${check.units_without_order.join(", ")}`)] : []));
}

function showResult(result, box, heading) {
  const lines = Object.entries(result.orders).flatMap(([seat, o]) => (o.orders || []).map((x) =>
    el("li", { class: x.outcome === "succeeded" ? "" : "small" }, `${title(seat)}: ${x.order} (${x.outcome})${x.implicit ? ", by default" : ""}`)));
  box.replaceChildren(el("p", {}, heading), el("ul", { class: "plain small" }, ...lines));
}

function renderEvent(e) {
  const words = {
    phase_started: `${season(e.phase)} begins`, stage_changed: `${season(e.phase)}: ${e.stage}`, round_started: `Round ${e.round}`,
    message_received: `A letter arrived (#${e.message_id})`, deadline_soon: "The deadline is near", phase_resolved: `${season(e.phase)} resolved`,
    game_finished: "The game is over", commitment_made: `A bargain was struck (#${e.commitment_id})`,
    commitment_judged: `Promise #${e.commitment_id}: ${e.verdict} (${season(e.phase)})`,
    seat_ready: `${title(e.seat || "")} is ready`,
  };
  $("events").prepend(el("li", {}, `${new Date(e.at).toLocaleTimeString()}  ${words[e.type] || e.type}`));
}

// --- loading --------------------------------------------------------------------------------------------------
async function refresh() {
  const [game, view] = await Promise.all([api("GET", G()), api("GET", G("/view"))]);
  const phaseChanged = !S.view || S.view.phase !== view.phase;
  S.game = game; S.view = view;
  const [messages, commitments, ambitions, legal, mine] = await Promise.all([
    api("GET", G("/messages")), api("GET", G("/commitments")), api("GET", G("/ambitions")),
    api("GET", G("/orders/legal")), api("GET", G("/orders"))]);
  S.messages = messages.messages; S.commitments = commitments.commitments;
  renderHeader();
  renderCourt(ambitions);
  renderLetters();
  if (phaseChanged || !S.legal || S.legal.phase !== legal.phase) {
    S.legal = legal;
    renderOrders(mine.orders);
    $("order-feedback").replaceChildren();
  }
  if (view.last_result && $("last-result").dataset.phase !== view.last_result) {
    $("last-result").dataset.phase = view.last_result;
    S.lastResult = await api("GET", G(`/phases/${view.last_result}/result`));
    showResult(S.lastResult, $("last-result"), season(view.last_result));
    if (phaseChanged && view.stage !== "orders") setMapShows("last");
  }
  drawMap();
}

async function act(work, done) {
  try { await work(); say(done); await refresh(); }
  catch (e) { say(e.message, true); }
}

async function listen() {
  for (;;) {
    try {
      const page = await api("GET", G(`/events?wait=25${S.cursor ? "&after=" + encodeURIComponent(S.cursor) : ""}`));
      S.cursor = page.cursor;
      page.events.forEach(renderEvent);
      if (page.events.length) await refresh();
      if (S.game && S.game.status === "finished") return;
    } catch (e) {
      say(`Connection lost (${e.message}); retrying…`, true);
      await new Promise((r) => setTimeout(r, 3000));
    }
  }
}

// --- actions --------------------------------------------------------------------------------------------------
function wire() {
  $("ready").onclick = () => act(async () => {
    if (S.view.stage === "orders" && !(await saveOrders())) throw new Error("Some orders were refused: fix them, then press End turn again.");
    await api("POST", G("/ready"), { stage: S.view.stage, ...(S.view.round ? { round: S.view.round } : {}) });
  }, "Turn ended.");
  $("check").onclick = () => act(async () => showCheck(await api("POST", G("/orders/check"), { orders: chosenOrders() }), "Checked."), "Checked.");
  $("submit").onclick = () => act(saveOrders, "Orders saved.");
  $("whatif").onclick = () => act(async () => {
    try { showResult(await api("POST", G("/orders/simulate"), { orders: { [S.view.seat]: chosenOrders() } }), $("order-feedback"), "What if (everyone else holds):"); }
    catch (e) { if (e.status === 422) showCheck(e.data[S.view.seat] || {}, "These orders are not legal:"); else throw e; }
  }, "Simulated: nothing was played.");
  $("letters-with").onchange = renderLetters;
  document.querySelectorAll('input[name="map-show"]').forEach((r) => { r.onchange = drawMap; });
  $("compose-to").onchange = () => { S.terms = []; renderTermForm(); };
  $("term-add").onclick = () => {
    const t = { by: $("term-by").value, type: $("term-type").value };
    const me = S.view.seat, to = $("compose-to").value;
    const other = t.by === me ? to : me;
    const val = (id) => $(id).value.trim().toUpperCase();
    if (["non_aggression", "alliance"].includes(t.type)) { if (other === "ALL") return say("Name a single recipient for this term.", true); t.toward = other; }
    if (val("term-unit")) t.unit = val("term-unit");
    if (val("term-target")) t.target = val("term-target");
    if (val("term-supported")) t.supported = val("term-supported");
    if (t.type === "keep_out") t.provinces = val("term-provinces").split(/[\s,]+/).filter(Boolean);
    S.terms.push(t);
    for (const id of ["term-unit", "term-target", "term-supported", "term-provinces"]) $(id).value = "";
    renderTermForm();
  };
  $("compose").onsubmit = (ev) => {
    ev.preventDefault();
    const body = { to: $("compose-to").value, text: $("compose-text").value.trim() };
    if (S.terms.length) body.content = { kind: "proposal", terms: S.terms, ...($("compose-phase").value ? { phase: $("compose-phase").value } : {}) };
    if (!body.text && !body.content) return say("Write something, or add terms.", true);
    act(async () => { await api("POST", G("/messages"), body); $("compose-text").value = ""; S.terms = []; }, "Sent.");
  };
  $("login").onsubmit = (ev) => {
    ev.preventDefault();
    location.hash = new URLSearchParams({ game: $("login-game").value.trim(), key: $("login-key").value.trim() }).toString();
    location.reload();
  };
}

async function start() {
  wire();
  const p = new URLSearchParams(location.hash.slice(1));
  S.gid = p.get("game"); S.key = p.get("key");
  if (!S.gid || !S.key) { $("login").hidden = false; return; }
  try {
    S.game = await api("GET", G());
    [S.map, S.image] = await Promise.all([api("GET", `/maps/${S.game.map}`), api("GET", `/maps/${S.game.map}/image`)]);
    BoardMap.legend($("map-legend"));
    await refresh();
  } catch (e) {
    $("login").hidden = false;
    return say(e.status === 401 ? "That key does not open this game." : e.message, true);
  }
  $("game").hidden = false;
  say("Connected.");
  listen();
}

start();
