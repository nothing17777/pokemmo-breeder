"use strict";
const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const SHORT = ["HP", "Atk", "Def", "SpA", "SpD", "Spe"];
const money = n => "$" + Math.round(n).toLocaleString("en-US");
const plural = (n, w, many) => `${n} ${n === 1 ? w : many || w + "s"}`;
let ref, state, species = {}, colours = {}, tab;
const saved = JSON.parse(localStorage.getItem("breeder") || "{}");
const remember = o => localStorage.setItem("breeder", JSON.stringify(Object.assign(saved, o)));
const goal = Object.assign({ species: "", ivs: {}, nature: "", ability: "", moves: [], gender: "", accounts: [], use_alpha: false, use_raid: false, alpha: false, shiny: false }, saved.goal);
const pair = { a: null, b: null, item_a: "", item_b: "", min: 31, want: [] };
let lastPlan = null, sweepMin = 31, sweepSort = saved.sort || "cost", sweepRole = { atk: "Jolly", spa: "Timid" }[saved.role] ?? (saved.role || "");
if (/^five-/.test(goal.nature)) goal.nature = goal.nature === "five-atk" ? "Jolly" : "Timid";

async function api(path, body) {
  const raw = body instanceof Blob;
  const send = () => fetch("/api/" + path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": raw ? "application/octet-stream" : "application/json" }, body: raw ? body : JSON.stringify(body)
  });
  // Looking things up is safe to repeat if the connection drops, e.g. when the Mac wakes up. Saving isn't.
  const again = body === undefined || ["sweep", "plan", "pair", "shiny"].includes(path);
  const r = await send().catch(e => { if (!again) throw e; return new Promise(ok => setTimeout(ok, 1500)).then(send); }).catch(() => { throw new Error("The app isn't running. Close this window and open it again."); });
  const d = await r.json();
  if (!r.ok) throw new Error(d.error || "Something went wrong.");
  return d;
}
function toast(t) { const el = $("#toast"); el.textContent = t; el.classList.add("on"); clearTimeout(toast.t); toast.t = setTimeout(() => el.classList.remove("on"), 2600); }

const account = id => state.accounts.find(a => a.id === id)?.name || "";
const MARK = `<svg class="alpha-mark" role="img" aria-label="Alpha"><use href="#alpha-mark"/></svg>`;
const GEM = `<svg class="gem-mark" role="img" aria-label="Hidden Ability"><title>Hidden Ability</title><use href="#gem-mark"/></svg>`;
const STAR = `<span class="star" role="img" aria-label="Shiny">★</span>`;
const sex = g => g === "M" ? `<span class="sex-M" aria-label="male">♂</span>` : g === "F" ? `<span class="sex-F" aria-label="female">♀</span>` : "";
const options = (list, value, blank) => (blank !== undefined ? `<option value="">${esc(blank)}</option>` : "") +
  list.map(o => { const [v, t] = Array.isArray(o) ? o : [o, o]; return `<option value="${esc(v)}" ${String(v) === String(value ?? "") ? "selected" : ""}>${esc(t)}</option>`; }).join("");
const natureLabel = n => { const [u, d] = ref.natures[n]; return u ? `${n} (+${SHORT[ref.stats.indexOf(u)]} −${SHORT[ref.stats.indexOf(d)]})` : n; };
const natureOptions = v => options([["raid-atk", "Physical raider: Adamant, Jolly, Lonely or Naughty"], ["raid-spa", "Special raider: Modest, Timid, Mild or Rash"], ...Object.keys(ref.natures).sort().map(n => [n, natureLabel(n)])], v, "Any");
function strip(ivs, hit, labels) {
  return `<span class="ivs">${ivs.map((v, i) => {
    const t = Array.isArray(v) ? (v[0] === v[1] ? v[0] : `${v[0]}–${v[1]}`) : v ?? "?";
    return `<span class="${hit(v, i) ? "hit" : ""}">${labels ? `<small>${SHORT[i]}</small>` : ""}${t}</span>`; }).join("")}</span>`;
}
const is31 = v => v === 31;
/* Pictures: made from the player's own game file by app/pictures.py. Without them the app still works, just plainer. */
const known = n => species[n] || species[String(n ?? "").replace(/^baby of /, "").split(" that knows")[0].split(" / ")[0]];
const tint = n => { const c = colours[known(n)?.id]; return c ? `--h:${c[0]};--s:${Math.max(12, Math.min(75, c[1]))}` : ""; };
const face = (n, size = "", shiny) => known(n) ? `<img class="face ${size}" src="pokemon/${known(n).id}${shiny ? "-shiny" : ""}.png" alt="" loading="lazy">` : `<img class="face none ${size}" src="icon.svg" alt="">`;
document.addEventListener("error", e => { if (e.target.matches?.("img.face")) e.target.style.visibility = "hidden"; }, true);
const raidReady = p => p.raid || p.raider === "support" && !p.stock;       // by the rule, or marked by the player
const guarded = p => p.keep || p.gift || p.shiny || p.alpha || raidReady(p) || (p.trained && !p.stock);
const material = p => !guarded(p) && (species[p.species]?.breeds || species[p.species]?.target);
const tags = p => [p.shiny && ["gold", STAR + " Shiny"], p.alpha && ["alpha", MARK + "Alpha"], p.raid && ["item", `Raid, ${p.raid}`], p.support && ["item", "Raid support"], p.trained && ["", "EV trained"], p.gift && ["", "Starter or gift"], p.keep && ["", "Keep"], p.stock && ["", "OK to breed away"]].filter(Boolean).map(([c, x]) => `<span class="chip ${c}">${x}</span>`).join("");
/* One picture picker for the whole app. items: { key, name, sub, find } */
function choose(title, items, done, note = "") {
  open_(`<div class="stack"><div class="row between"><h2>${esc(title)}</h2><button class="btn" data-close>Close</button></div><input id="find" type="search" placeholder="Type a name" aria-label="Search" style="width:100%" autocomplete="off">${note ? `<p class="small muted">${esc(note)}</p>` : ""}<div class="found"><div class="tiles" id="found"></div><p class="muted small" id="more" style="margin-top:10px"></p></div></div>`, true);
  const draw = () => { const q = $("#find").value.trim().toLowerCase(), hit = items.filter(i => (i.name + " " + (i.find || "")).toLowerCase().includes(q)).sort((a, b) => b.name.toLowerCase().startsWith(q) - a.name.toLowerCase().startsWith(q));
    $("#found").innerHTML = hit.slice(0, 120).map(i => `<button class="tile tint" style="${tint(i.name)}" data-k="${esc(i.key)}">${face(i.name)}<b>${esc(i.name)}</b><small>${i.sub || ""}</small></button>`).join("");
    $("#more").textContent = !hit.length ? "Nothing matches that." : hit.length > 120 ? `${hit.length - 120} more. Keep typing to narrow it down.` : "";
    $$("[data-k]", dlg).forEach(b => b.onclick = () => { dlg.close(); done(b.dataset.k); }); };
  $("#find").oninput = draw; $("#find").onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); $("[data-k]", dlg)?.click(); } }; draw(); $("#find").focus();
}

/* ------------------------------------------------------------------ plan */
function accountPicker(sel, id) {
  if (state.accounts.length < 2) return "";
  return `<fieldset><legend>Use Pokémon from</legend><div class="chips" id="${id}">${state.accounts.map(a =>
    `<button type="button" class="pick" data-id="${a.id}" aria-pressed="${!sel.length || sel.includes(a.id)}">${esc(a.name)}</button>`).join("")}</div></fieldset>`;
}
function bindPicker(id, get, set) {
  $$(`#${id} .pick`).forEach(b => b.onclick = () => {
    const all = state.accounts.map(a => a.id), cur = new Set(get().length ? get() : all), n = +b.dataset.id;
    cur.has(n) ? cur.delete(n) : cur.add(n);
    if (!cur.size) return toast("Keep at least one account selected.");
    set(cur.size === all.length ? [] : [...cur]);
    $$(`#${id} .pick`).forEach(x => x.setAttribute("aria-pressed", cur.has(+x.dataset.id)));
  });
}
const PRESETS = [["Physical raider", "30 or 31 in Atk and Speed<br>Adamant, Jolly, Lonely or Naughty", { atk: 30, spe: 30 }, "raid-atk"], ["Special raider", "30 or 31 in SpA and Speed<br>Modest, Timid, Mild or Rash", { spa: 30, spe: 30 }, "raid-spa"],
  ...[["Jolly", "atk"], ["Adamant", "atk"], ["Timid", "spa"], ["Modest", "spa"]].map(([n, hit]) => [`${n} 5×31`, `31 in all but ${hit === "atk" ? "SpA" : "Atk"}`, { hp: 31, def: 31, spd: 31, spe: 31, [hit]: 31 }, n])];
const isPreset = ([, , ivs, n]) => n === goal.nature && ref.stats.every(s => (goal.ivs[s] || 0) === (ivs[s] || 0));
const aimed = () => Object.keys(goal.ivs).length || goal.nature || goal.ability || goal.moves.length;
let moreOpen = false;
function pickTarget() {
  const own = {}; state.pokemon.forEach(p => { const l = species[p.species]?.line; own[l] = (own[l] || 0) + 1; });
  choose("Choose a Pokémon", ref.species.filter(s => s.target).map(s => ({ key: s.name, name: s.name, sub: own[s.line] ? `${own[s.line]} in family` : "none yet", n: own[s.line] || 0 })).sort((a, b) => b.n - a.n), setTarget, "The families you own most of come first.");
}
function setTarget(v) { if (v !== goal.species) Object.assign(goal, { species: v, ability: "", moves: [], gender: "" }); lastPlan = null; keep(); go("plan"); scrollTo(0, 0); }
function startView() {
  const lines = {}; state.pokemon.forEach(p => { const s = species[p.species]; if (s?.target) (lines[s.line] ||= []).push(p.species); });
  const top = Object.values(lines).sort((a, b) => b.length - a.length).slice(0, 18).map(l => { const c = {}; l.forEach(n => c[n] = (c[n] || 0) + 1); return [Object.keys(c).sort((a, b) => c[b] - c[a])[0], l.length]; });
  const team = state.pokemon.filter(p => p.raid).sort((a, b) => b.level - a.level).map(p => p.species).filter((n, i, a) => a.indexOf(n) === i).slice(0, 4);
  $("#main").innerHTML = `<section class="hero start"><div><h2>${state.pokemon.length ? "What do you want to breed?" : "Add your Pokémon first"}</h2><p>${state.pokemon.length ? `Pick a Pokémon and see every step, using the ${state.pokemon.length.toLocaleString("en-US")} you already own.` : state.imports ? "Import them from the game in a few clicks, and every plan uses what you really have." : "Add the ones you want to breed with, and every plan uses what you really have."}</p><button class="btn" id="start">${state.pokemon.length ? "Choose a Pokémon" : "Add Pokémon"}</button></div><div class="art team">${team.map(n => face(n)).join("")}</div></section>
   ${top.length ? `<h3>Families you own the most of</h3><div class="tiles">${top.map(([n, c]) => `<button class="tile tint" style="${tint(n)}" data-t="${esc(n)}">${face(n)}<b>${esc(n)}</b><small>${c} in family</small></button>`).join("")}</div>` : ""}`;
  $("#start").onclick = () => state.pokemon.length ? pickTarget() : go("box");
  $$("[data-t]").forEach(b => b.onclick = () => setTarget(b.dataset.t));
}
function planView() {
  const s = species[goal.species];
  goal.accounts = goal.accounts.filter(id => state.accounts.some(a => a.id === id));
  if (!s) return startView();
  const mine = state.pokemon.filter(p => species[p.species]?.line === s.line && (p.alpha || !goal.alpha) && (p.shiny || !goal.shiny)), free = mine.filter(p => goal.shiny ? !p.keep && !p.gift && (!p.alpha || goal.alpha || goal.use_alpha) && (goal.use_raid || !(raidReady(p) || p.trained && !p.stock)) : goal.alpha ? !p.keep && !p.gift && !p.shiny && !(raidReady(p) || p.trained && !p.stock) : material(p)).length;
  $("#main").innerHTML = `<section class="hero tint" style="${tint(s.name)}"><div><h2>${badge()}${esc(s.name)}</h2><p>${mine.length ? `You own ${mine.length}${goal.shiny ? " shiny" : ""}${goal.alpha ? plural(mine.length, " Alpha").replace(/^\d+ /, "") : ""} in this family. ${free ? `${free} can be used for breeding.` : "All of them are protected."}` : goal.shiny ? "You don't own a shiny of this family yet." : goal.alpha ? "You don't own an Alpha of this family yet." : "You don't own any of this family yet."}</p><button class="btn" id="change">Choose another Pokémon</button>
     <div class="presets">${PRESETS.map((p, i) => `<button class="preset" data-p="${i}" aria-pressed="${isPreset(p)}">${p[0]}<small>${p[1]}</small></button>`).join("")}<button class="preset" id="g-make" aria-pressed="${!!goal.alpha}">${MARK} Alpha<small>Uses only Alphas as parents</small></button><button class="preset" id="g-shiny" aria-pressed="${!!goal.shiny}">${STAR} Shiny<small>Uses only shinies as parents</small></button></div></div><div class="art">${face(s.name, "", goal.shiny)}</div></section>
  <div class="split"><form id="goal"><details class="tune" ${innerWidth > 860 ? "open" : ""}><summary>Fine-tune your goal</summary><div class="stack" style="margin-top:14px">
    <fieldset><legend>Lowest IVs you'd accept</legend><div class="six">${ref.stats.map((k, i) => `<label>${SHORT[i]}<input data-iv="${k}" inputmode="numeric" maxlength="2" placeholder="any" value="${goal.ivs[k] ?? ""}"></label>`).join("")}</div></fieldset>
    <label>Nature<select id="g-nature">${natureOptions(goal.nature)}</select></label>
    <fieldset><legend>Moves</legend>${goal.moves.length ? `<div class="chips" style="margin-bottom:7px">${goal.moves.map(m => `<button type="button" class="pick" aria-pressed="true" data-drop="${esc(m)}" aria-label="Remove ${esc(m)}">${esc(m)} ×</button>`).join("")}</div>` : ""}
      ${goal.moves.length < 4 ? `<select id="g-move" aria-label="Add a move" style="width:100%"><option value="">Add a move…</option><optgroup label="Egg moves (need breeding)">${options(s.egg.filter(m => !s.natural.includes(m) && !goal.moves.includes(m)))}</optgroup><optgroup label="Learned by level or TM">${options(s.natural.filter(m => !goal.moves.includes(m)))}</optgroup></select>` : ""}</fieldset>
    ${ref.raid[goal.nature] ? `<p class="small muted">Uses whichever of these is cheapest: ${ref.raid[goal.nature].join(", ")}.</p>` : ""}
    <label>Ability<select id="g-ability">${options([...s.abilities, ...(s.hidden ? [[s.hidden, s.hidden + " (hidden)"]] : [])], goal.ability, "Any")}</select></label>
    <details id="more-o" ${moreOpen ? "open" : ""}><summary>More options</summary><div class="stack" style="margin-top:12px">
    ${s.male !== null && s.male > 0 && s.male < 1 ? `<label>Gender<select id="g-gender">${options([["F", "Female"], ["M", "Male"]], goal.gender, "Any")}</select></label>` : ""}
    ${accountPicker(goal.accounts, "g-acc")}
    <div><label class="check"><input type="checkbox" id="g-raid" ${goal.use_raid ? "checked" : ""}>Allow using up my raid and EV-trained Pokémon</label>
    ${goal.alpha ? "" : `<label class="check"><input type="checkbox" id="g-alpha" ${goal.use_alpha ? "checked" : ""}>Allow using up my Alphas</label>`}</div>
    <fieldset><legend>What you pay for items</legend><div class="grid2"><label>Power item<input id="p-power" inputmode="numeric" value="${state.prices.power_item}"></label><label>Everstone<input id="p-ever" inputmode="numeric" value="${state.prices.everstone}"></label></div></fieldset></div></details>
    <button type="button" class="btn link" id="clear" style="padding-left:0">Clear goal</button></div></details>
  </form><section id="answer" aria-live="polite"></section></div>`;
  const f = $("#goal"), changed = () => { keep(); lastPlan = null; $$("[data-p]").forEach((b, i) => b.setAttribute("aria-pressed", isPreset(PRESETS[i]))); clearTimeout(changed.t); changed.t = setTimeout(runPlan, 450); };
  $("#change").onclick = pickTarget; f.onsubmit = e => { e.preventDefault(); runPlan(); };
  $("#more-o").ontoggle = e => { moreOpen = e.target.open; };
  $$("[data-p]").forEach(b => b.onclick = () => { const [, , ivs, nature] = PRESETS[+b.dataset.p]; goal.ivs = { ...ivs }; goal.nature = nature; keep(); lastPlan = null; planView(); });
  $("#g-make").onclick = () => { goal.alpha = !goal.alpha; keep(); lastPlan = null; planView(); };
  $("#g-shiny").onclick = () => { goal.shiny = !goal.shiny; keep(); lastPlan = null; planView(); };
  $("#clear").onclick = () => { Object.assign(goal, { ivs: {}, nature: "", ability: "", moves: [], gender: "" }); keep(); lastPlan = null; planView(); };
  $$("[data-iv]", f).forEach(i => i.oninput = () => { const v = parseInt(i.value); v >= 1 && v <= 31 ? goal.ivs[i.dataset.iv] = v : delete goal.ivs[i.dataset.iv]; changed(); });
  $("#g-nature").onchange = e => { goal.nature = e.target.value; changed(); };
  $("#g-ability").onchange = e => { goal.ability = e.target.value; changed(); };
  $$("[data-drop]").forEach(b => b.onclick = () => { goal.moves = goal.moves.filter(m => m !== b.dataset.drop); keep(); lastPlan = null; planView(); });
  if ($("#g-move")) $("#g-move").onchange = e => { if (e.target.value) { goal.moves.push(e.target.value); keep(); lastPlan = null; planView(); } };
  if ($("#g-gender")) $("#g-gender").onchange = e => { goal.gender = e.target.value; changed(); };
  bindPicker("g-acc", () => goal.accounts, v => { goal.accounts = v; changed(); });
  $("#g-raid").onchange = e => { goal.use_raid = e.target.checked; changed(); };
  if ($("#g-alpha")) $("#g-alpha").onchange = e => { goal.use_alpha = e.target.checked; changed(); };
  for (const [id, k] of [["#p-power", "power_item"], ["#p-ever", "everstone"]]) $(id).onchange = async e => { try { state = await api("settings", { [k]: parseInt(e.target.value.replace(/\D/g, "")) || 0 }); changed(); } catch (x) { toast(x.message); } };
  lastPlan ? showPlan(lastPlan) : runPlan();
}
const badge = () => (goal.shiny ? STAR + " Shiny " : "") + (goal.alpha ? MARK + " Alpha " : "");
const keep = () => remember({ goal });
function findName(v) { const k = v.trim().toLowerCase(); return Object.keys(species).find(n => n.toLowerCase() === k) || ""; }
let planTurn = 0;
async function runPlan() {
  const box = $("#answer"), turn = ++planTurn; if (!box) return;
  if (!aimed()) { box.innerHTML = `<h3>Pick a goal above</h3><p class="muted">Press one of the buttons for a ready-made goal, or set your own on the left. The plan appears here by itself.</p>`; return; }
  box.innerHTML = `<p class="muted">Working out the best plan…</p>`;
  const current = () => turn === planTurn && tab === "plan" && $("#answer");
  try { const p = await api("plan", goal); if (current()) { lastPlan = p; showPlan(p); } }
  catch (e) { if (current()) { lastPlan = null; $("#answer").innerHTML = `<p class="error">${esc(e.message)}</p>`; } }
}
function hitFor(node) { return (v, i) => { const lo = Array.isArray(v) ? v[0] : v, m = goal.ivs[ref.stats[i]]; return m && lo >= m; }; }
function monCard(n, item) {
  const where = n.how === "own" ? `Yours, on ${esc(account(n.account_id))}` : n.how === "buy" ? `<b style="color:var(--bad)">You need to get this</b>` : `Baby from step ${n.step}`;
  const traits = [n.nature && `<span class="chip">${esc(n.nature)}</span>`, n.hidden && `<span class="chip">${GEM} Hidden Ability</span>`, ...n.moves.map(m => `<span class="chip">${esc(m)}</span>`), item && `<span class="chip item">Holds ${esc(item)}</span>`].filter(Boolean).join("");
  return `<div class="mon ${n.how}"><div class="who">${face(n.species, "", goal.shiny)}<div><div class="title">${(n.how === "own" ? state.pokemon.find(p => p.id === n.id)?.alpha : goal.alpha) ? MARK + " " : ""}${goal.shiny ? STAR + " " : ""}${esc(n.species)} ${/[♂♀]$/.test(n.species) ? "" : sex(n.gender)}</div><div class="small muted">${where}</div></div></div>
    <div>${strip(n.range, hitFor(n), true)}</div>${traits ? `<div class="chips">${traits}</div>` : ""}
    ${n.evolve ? `<div class="small">Evolve it first, babies can't breed.${n.grow ? ` ${esc(n.grow)}.` : ""}</div>` : ""}${n.teach.length ? `<div class="small">Make sure it knows ${esc(n.teach.join(", "))} first.</div>` : ""}</div>`;
}
function stepsOf(tree) { const out = []; (function walk(n) { if (n.how !== "breed") return; walk(n.main); walk(n.partner); out.push(n); })(tree); return out.sort((a, b) => a.step - b.step); }
function planBody(p) {
  const steps = stepsOf(p.tree);
  if (!steps.length && p.tree.how === "own") return monCard(p.tree);
  return (p.trades.length ? `<div class="panel"><h3>First, bring these to ${esc(account(p.home))}</h3>${[[true, "Through the shared Account Box, no trade needed"], [false, "By trading"]].map(([box, t]) => { const l = p.trades.filter(x => !!x.box === box); return l.length ? `<p class="small" style="margin:8px 0 6px"><b>${t}</b></p><div class="chips">${l.map(x => `<span class="chip">${esc(x.species)} from ${esc(account(x.from))}</span>`).join("")}</div>` : ""; }).join("")}</div>` : "") +
    `<ol class="steps" style="margin-top:26px">${steps.map((n, i) => { const last = i === steps.length - 1, ready = n.main.how === "own" && n.partner.how === "own";
      return `<li class="step"><h3>${steps.length === 1 ? "Breed these two" : `Step ${n.step} of ${steps.length}`}</h3><div class="pairing">${monCard(n.main, n.items[0])}<i>+</i>${monCard(n.partner, n.items[1])}</div>
      <div class="result tint" style="${tint(n.species)}">${face(n.species, "s", goal.shiny)}<span>${last ? "Your new" : "Gives a"} <b>${esc(n.species)}</b> ${sex(n.gender)}</span>${strip(n.range, hitFor(n), true)}
      ${n.nature ? `<span class="chip">${esc(n.nature)}</span>` : ""}${n.moves.map(m => `<span class="chip">${esc(m)}</span>`).join("")}${n.hidden ? `<span class="chip item">${GEM} Hidden Ability, about 60%</span>` : ""}
      ${n.fee ? `<span class="small">Pay ${money(n.fee)} for ${n.gender === "F" ? "a female" : "a male"}</span>` : ""}
      ${ready ? `<button class="btn" data-bred="${n.step}">I bred this</button>` : ""}</div></li>`; }).join("")}</ol>`;
}
function showPlan(p) {
  const box = $("#answer"), own = p.tree.how === "own", need = p.buys.length;
  const price = k => k === "Everstone" ? state.prices.everstone : state.prices.power_item;
  const head = own ? "You already have one" : need ? `Not yet. You're missing ${need} Pokémon.` : "You can breed this now";
  const cost = own ? "This Pokémon already meets everything you asked for." : `${plural(p.breeds, "breed")}, about ${money(p.cost)} in items and gender fees${p.items.Everstone && !state.prices.everstone ? ", plus Everstones" : ""}.${p.uses.length ? ` Uses up ${p.uses.length} of your Pokémon.` : ""}`;
  const buy = {}; p.buys.forEach(b => { const t = `${b.species}${b.gender === "M" ? " ♂" : b.gender === "F" ? " ♀" : ""}${b.stats.length ? " with " + b.stats.map(s => `${goal.ivs[s] < 31 ? goal.ivs[s] + "+" : 31} ${ref.stat_names[s]}`).join(", ") : ""}${b.nature ? `, ${b.nature} nature` : ""}${b.moves.length && !/knows/.test(b.species) ? `, knowing ${b.moves.join(" and ")}` : ""}${b.hidden ? ", with its hidden ability" : ""}`; buy[t] = (buy[t] || 0) + 1; });
  const skipped = Object.entries(p.skipped).map(([k, n]) => `${n} ${k}`).join(", ");
  const mine = p.already && state.pokemon.find(x => x.id === p.already.id);
  const needs = [...Object.entries(buy).map(([x, n]) => `<li class="get"><span class="q">${n} ×</span>${face(p.buys.find(b => x.startsWith(b.species)).species, "s", goal.shiny)}<span><b>${badge()}${esc(x)}</b><br><span class="muted small">Buy, catch or trade for ${n === 1 ? "it" : "them"}</span></span></li>`),
    ...Object.entries(p.items).map(([k, n]) => `<li><span class="q">${n} ×</span><span>${esc(k)} ${price(k) ? `<span class="muted small">${money(n * price(k))}</span>` : ""}${k === "Everstone" ? ` <button class="btn link" data-price>Change price</button>` : ""}</span></li>`),
    ...(p.fees ? [`<li><span class="q">$</span><span>Gender fees <span class="muted small">${money(p.fees)}</span></span></li>`] : [])];
  box.innerHTML = `<div class="stack">${mine ? `<div class="banner have tint" style="${tint(mine.species)}">${face(mine.species, "l", mine.shiny)}<div><h2>You already have one</h2><div>${esc(mine.species)} ${sex(mine.gender)}, ${esc(mine.nature)}, on ${esc(account(mine.account_id))}. It's kept out of breeding (${esc(p.already.why)}).</div><div style="margin-top:8px">${strip(mine.ivs, is31, true)}</div></div></div>` : ""}<div class="banner ${need ? "need" : ""}"><h2>${mine ? "To breed another: " + head[0].toLowerCase() + head.slice(1) : head}</h2><div>${cost}</div>${p.gap === 0 ? `<div><b>No cheaper plan exists with what you own.</b></div>` : p.gap ? `<div>At most ${p.gap}% above the cheapest plan possible.</div>` : ""}${p.ha_odds ? `<div class="small" style="margin-top:4px">Chance the hidden ability survives every step: about ${Math.round(p.ha_odds * 100)}%</div>` : ""}</div>
    ${needs.length ? `<div class="panel"><h3>What you need</h3>${need ? "" : `<p class="small muted">You own every Pokémon for this. You only need:</p>`}<ul class="needs">${needs.join("")}</ul></div>` : ""}
    ${p.later.length ? `<div class="panel"><h3>Teach after hatching</h3><div class="chips">${p.later.map(l => `<span class="chip">${esc(l.move)} · ${esc(l.how)}</span>`).join("")}</div></div>` : ""}
    ${p.notes.map(n => `<p class="small">${esc(n)}</p>`).join("")}
    ${planBody(p)}
    ${p.partial ? `<details class="panel"><summary><b>Closest you can get with only what you own</b>: ${esc([p.partial.stats.map(s => SHORT[ref.stats.indexOf(s)]).join(", "), p.partial.nature, ...p.partial.moves, p.partial.hidden && "Hidden Ability"].filter(Boolean).join(" · "))} (${p.partial.breeds ? plural(p.partial.breeds, "breed") : "already yours"})</summary><div class="stack" style="margin-top:12px" id="partial">${planBody(p.partial)}</div></details>` : ""}
    <p class="small muted">Ranges show the lowest and highest IV the baby can have. Gold meets your goal every time.${skipped ? ` Left out: ${esc(skipped)}.` : ""}</p></div>`;
  $$("[data-price]", box).forEach(b => b.onclick = () => { open_(`<form class="stack"><h2>What do you pay for an Everstone?</h2><p>They're used up when you breed. $5,000 is a rough market price, so enter what you really pay.</p><label>Price of one<input id="ev" inputmode="numeric" value="${state.prices.everstone}"></label><div class="row"><button type="button" class="btn" data-close>Cancel</button><button class="btn go">Save and plan again</button></div></form>`);
    $("form", dlg).onsubmit = async e => { e.preventDefault(); try { state = await api("settings", { everstone: parseInt($("#ev").value.replace(/\D/g, "")) || 0 }); dlg.close(); lastPlan = null; planView(); } catch (x) { toast(x.message); } }; });
  $$("[data-bred]", box).forEach(b => b.onclick = () => bred(b.closest("#partial") ? p.partial : p, +b.dataset.bred));
}
function bred(p, step) {
  const n = stepsOf(p.tree).find(s => s.step === step);
  const base = n.species, s = species[base];
  form({ species: base, gender: n.gender === "A" ? null : n.gender, nature: n.nature, moves: n.moves.slice(0, 4), hidden: false, level: 1, alpha: goal.alpha, shiny: goal.shiny, stock: step < p.breeds,
    ivs: n.range.map(([a, b]) => a === b ? a : null), account_id: p.home, ability: s && s.abilities.length === 1 && !n.hidden ? s.abilities[0] : null }, {
    title: `Save your new ${base}`, intro: `Enter what actually hatched. ${n.main.species} and ${n.partner.species} will be removed from your list, because the daycare keeps them.`,
    consumes: [n.main.id, n.partner.id], done: () => { lastPlan = null; planView(); } });
}

/* ----------------------------------------------------------------- sweep */
let sweepTurn = 0;
const ROLES = [["", "Everything", "Any nature"], ["Jolly", "Physical, Jolly", "31 in all but SpA"], ["Adamant", "Physical, Adamant", "31 in all but SpA"],
  ["Timid", "Special, Timid", "31 in all but Atk"], ["Modest", "Special, Modest", "31 in all but Atk"],
  ["raid-atk", "Physical raiders", "30 or 31 in Atk and Speed<br>Adamant, Jolly, Lonely or Naughty"], ["raid-spa", "Special raiders", "30 or 31 in SpA and Speed<br>Modest, Timid, Mild or Rash"]];
async function sweepView() {
  const here = tab, alpha = here === "alpha", turn = ++sweepTurn, role = sweepRole, isRaid = role.startsWith("raid"), least = isRaid ? 30 : sweepMin;
  $("#main").innerHTML = `<div class="row between" style="margin-bottom:18px;align-items:end"><div><h2>${alpha ? MARK + " What Alphas can I breed?" : "What can I breed?"}</h2><p class="muted" style="margin:0">${alpha ? "Both parents have to be Alphas, so these use up only Alphas. " : ""}${isRaid ? `Raid Pokémon you can make from what you own. Each card is the cheapest way found.` : role ? "The best attackers you can make from what you own. Speed and the attack they use are always included. Each card is the cheapest way found." : "The most 31s each family can reach with Pokémon you own, the cheapest way found."} Press one to see how.</p></div>
    <div class="row">${isRaid ? "" : `<label>Lowest IV you'd accept<select id="s-min">${options([[31, "31 only"], [30, "30 or 31"], [28, "28 to 31"], [25, "25 to 31"]], sweepMin)}</select></label>`}<label>Show first<select id="s-sort">${options([["cost", "Cheapest"], ["power", "Strongest attackers"], ["steps", "Fewest breeds"]], sweepSort)}</select></label></div></div>
    <div class="stack"><div class="presets roles" role="group" aria-label="What to show">${ROLES.map(([v, name, what]) => `<button class="preset" data-role="${v}" aria-pressed="${v === role}">${name}<small>${sweepMin < 31 ? what.replace(/^31 in/, sweepMin + "+ in") : what}</small></button>`).join("")}</div>${accountPicker(goal.accounts, "s-acc")}<input id="s-q" type="search" placeholder="Find a Pokémon" aria-label="Find a Pokémon" style="width:min(320px,100%)"><div id="rows"><p class="muted">Comparing thousands of combinations. This takes about 10 seconds the first time.</p></div></div>`;
  $$("[data-role]").forEach(b => b.onclick = () => { sweepRole = b.dataset.role; remember({ role: sweepRole }); sweepView(); $(`[data-role="${sweepRole}"]`).focus(); });
  if (!isRaid) $("#s-min").onchange = e => { sweepMin = +e.target.value; sweepView(); };
  bindPicker("s-acc", () => goal.accounts, v => { goal.accounts = v; keep(); sweepView(); });
  try {
    const { rows, replaced } = await api("sweep", { alpha, role, minimum: sweepMin, accounts: goal.accounts, use_alpha: goal.use_alpha, use_raid: goal.use_raid });
    if (tab !== here || turn !== sweepTurn) return;
    // Another window asked for something else and took over: let that finish, then ask again.
    if (replaced) { setTimeout(() => { if (tab === here && turn === sweepTurn) sweepView(); }, 11000); return; }
    const list = rows.filter(r => r.count);
    const card = r => `<button class="card" data-i="${list.indexOf(r)}"><span class="top tint" style="${tint(r.final)}"><span><span class="title">${alpha ? MARK + " Alpha " : ""}${esc(r.final)}</span>${r.final !== r.line ? `<br><span class="small">from ${esc(r.line)}${r.also?.length ? `, also ${esc(r.also.join(", "))}` : ""}</span>` : ""}</span>${face(r.final)}</span>
      <span class="body"><span><b class="big">${isRaid ? "Raid ready" : `${r.count}×${least}${least < 31 ? "+" : ""}`}</b> for ${money(r.cost)}, ${plural(r.steps, "breed")}${r.nature ? ` <span class="chip">${esc(r.nature)}</span>` : ""}</span>${strip(ref.stats.map(s => r.stats.includes(s) ? (least < 31 ? least + "+" : least) : "any"), v => v !== "any", true)}<span class="small muted">${isRaid ? (r.ready ? `You already own ${r.ready}` : r.fast ? `You own ${r.fast} with a Speed nature` : "You don't own one yet") : `Best you own now: ${r.have} of ${role ? 5 : 6}`}</span></span></button>`;
    const orders = { cost: r => [-r.count, r.cost, r.steps, -r.power], power: r => [-r.power, r.cost], steps: r => [-r.count, r.steps, r.cost] };
    const sort = () => { const key = orders[sweepSort] || orders.cost; list.sort((a, b) => { const x = key(a), y = key(b); for (let i = 0; i < x.length; i++) if (x[i] !== y[i]) return x[i] - y[i]; return a.line.localeCompare(b.line); }); };
    const draw = () => { const q = $("#s-q").value.trim().toLowerCase(), fit = list.filter(r => [r.line, r.final, ...(r.also || [])].join(" ").toLowerCase().includes(q)), up = fit.filter(r => r.count > r.have), same = fit.filter(r => r.count <= r.have);
      $("#rows").innerHTML = !list.length ? `<h3>Nothing to breed yet</h3><p class="muted">Add more ${alpha ? "Alphas" : "Pokémon"}, or accept slightly lower IVs above.</p>` : !fit.length ? `<p class="muted">No family matches that.</p>` : `<div class="cards">${up.map(card).join("")}</div>${same.length ? `<details style="margin-top:20px" ${up.length ? "" : "open"}><summary>${plural(same.length, "family", "families")} ${isRaid ? "where you already own a raider" : "where you already own one as good"}</summary><div class="cards" style="margin-top:12px">${same.map(card).join("")}</div></details>` : ""}`;
      $$("[data-i]").forEach(b => b.onclick = () => { const r = list[+b.dataset.i]; Object.assign(goal, { alpha, shiny: false, species: role ? r.final : r.line, ivs: Object.fromEntries(r.stats.map(s => [s, least])), nature: role, ability: "", moves: [], gender: "" }); keep(); lastPlan = null; go("plan"); scrollTo(0, 0); }); };
    $("#s-q").oninput = draw; $("#s-sort").onchange = e => { sweepSort = e.target.value; remember({ sort: sweepSort }); sort(); draw(); }; sort(); draw();
  } catch (e) { if (tab === here && turn === sweepTurn) $("#rows").innerHTML = `<p class="error">${esc(e.message)}</p>`; }
}

/* ----------------------------------------------------------------- shiny */
const SHINY_WANT = [["All six IVs", ["hp", "atk", "def", "spa", "spd", "spe"]], ["Physical attacker", ["hp", "atk", "def", "spd", "spe"]], ["Special attacker", ["hp", "def", "spa", "spd", "spe"]], ["Physical raider", ["atk", "spe"]], ["Special raider", ["spa", "spe"]]];
const shinyGoal = { want: SHINY_WANT[0][1], nature: "", show: 40 }, hunt = Object.assign({ eggs: 1000, cost: 5000, donator: false, charm: false }, saved.hunt);
let shinyTurn = 0;
async function shinyView() {
  const turn = ++shinyTurn, own = state.pokemon.filter(p => p.shiny), same = l => l.join() === shinyGoal.want.join();
  $("#main").innerHTML = `<h2>${STAR} Which shinies can I breed?</h2><p class="muted">Shinies only breed with other shinies, and the baby is always shiny. Press a pair for its exact odds. Both parents are used up.</p>
   <div class="stack"><div class="presets roles" role="group" aria-label="What matters to you">${SHINY_WANT.map(([n, l], i) => `<button class="preset" data-w="${i}" aria-pressed="${same(l)}">${n}<small>${i ? l.map(s => SHORT[ref.stats.indexOf(s)]).join(", ") : "Best overall"}</small></button>`).join("")}</div>
   <div class="row" style="align-items:end"><label>Nature to pass on<select id="sh-nature">${options([["raid-atk", "Physical raider: Adamant, Jolly, Lonely or Naughty"], ["raid-spa", "Special raider: Modest, Timid, Mild or Rash"], ...Object.keys(ref.natures).sort().map(n => [n, natureLabel(n)])], shinyGoal.nature, "Any")}</select></label><button class="btn" id="sh-plan">Plan a shiny step by step</button></div>
   ${accountPicker(goal.accounts, "sh-acc")}<div id="rows"><p class="muted">Matching your shinies…</p></div>
   <details class="panel" id="hunt"><summary><b>Hatching a new shiny from normal parents</b></summary><div class="stack" style="margin-top:12px"><p>Two normal parents have a tiny chance of a shiny egg. Events that raise shiny odds in the wild don't count for eggs.</p>
    <div class="grid2"><label>Eggs you'd hatch<input id="h-eggs" inputmode="numeric" value="${hunt.eggs}"></label><label>Cost of one egg<input id="h-cost" inputmode="numeric" value="${hunt.cost}"></label></div>
    <div class="row" style="gap:10px 18px"><label class="check"><input type="checkbox" id="h-donator" ${hunt.donator ? "checked" : ""}>Donator</label><label class="check"><input type="checkbox" id="h-charm" ${hunt.charm ? "checked" : ""}>My own Shiny Charm is active</label></div><div id="h-out" role="status"></div></div></details></div>`;
  $$("[data-w]").forEach(b => b.onclick = () => { shinyGoal.want = SHINY_WANT[+b.dataset.w][1]; shinyView(); });
  $("#sh-nature").onchange = e => { shinyGoal.nature = e.target.value; shinyView(); };
  $("#sh-plan").onclick = () => { goal.shiny = true; goal.alpha = false; keep(); pickTarget(); };
  bindPicker("sh-acc", () => goal.accounts, v => { goal.accounts = v; keep(); shinyView(); });
  const odds = () => { const n = v => parseInt(String(v).replace(/\D/g, "")) || 0; Object.assign(hunt, { eggs: n($("#h-eggs").value), cost: n($("#h-cost").value), donator: $("#h-donator").checked, charm: $("#h-charm").checked }); remember({ hunt });
    const one = [30000, 27000, 24000][hunt.donator + hunt.charm], p = 1 - (1 - 1 / one) ** hunt.eggs, half = Math.ceil(Math.log(.5) / Math.log(1 - 1 / one));
    $("#h-out").innerHTML = `<p><b>${(p * 100).toFixed(p < .1 ? 1 : 0)}% chance</b> of at least one shiny in ${hunt.eggs.toLocaleString("en-US")} eggs, for about ${money(hunt.eggs * hunt.cost)}.</p><p class="small muted">Each egg is 1 in ${one.toLocaleString("en-US")}. An even chance takes ${half.toLocaleString("en-US")} eggs, about ${money(half * hunt.cost)}. These odds come from players, not from PokeMMO's developers.</p>`; };
  ["eggs", "cost"].forEach(k => $("#h-" + k).oninput = odds); ["donator", "charm"].forEach(k => $("#h-" + k).onchange = odds); odds();
  if (!own.length) { $("#rows").innerHTML = `<h3>No shinies in your list yet</h3><p class="muted">Import from the game, or tick Shiny when you add one by hand.</p>`; return; }
  try {
    const r = await api("shiny", { want: shinyGoal.want, nature: shinyGoal.nature, accounts: goal.accounts });
    if (tab !== "shiny" || turn !== shinyTurn) return;
    const by = Object.fromEntries(state.pokemon.map(p => [p.id, p])), left = Object.entries(r.left).map(([k, n]) => `${n} ${k}`).join(", "), hit = (v, i) => shinyGoal.want.includes(ref.stats[i]) && v === 31;
    const half = (p, item) => `<span>${face(p.species, "s", true)}<span><b>${p.alpha ? MARK + " " : ""}${esc(p.species)}</b> ${sex(p.gender)}<br>${item ? `Holds ${esc(item)}` : "Holds nothing"}</span></span>`;
    const card = (x, i) => { const a = by[x.a], b = by[x.b], name = x.baby.split(" or ")[0], apart = a.account_id !== b.account_id, risk = [a, b].filter(p => p.alpha && !x.alpha || raidReady(p) || p.trained);
      return `<button class="card" data-i="${i}"><span class="top tint" style="${tint(name)}"><span><span class="title">${STAR} ${esc(x.baby)}</span><br><span class="small">${x.cost ? `${money(x.cost)} in items` : "No items needed"}</span></span>${face(name, "", true)}</span><span class="duo">${half(a, x.items[0])}${half(b, x.items[1])}</span>
       <span class="body"><span class="small muted">The baby's IVs, on average</span>${strip(x.average, hit, true)}<span class="small">${x.score > x.before ? `<b>${Math.round(x.score - x.before)} better in total</b> than the better parent` : "No better than the better parent"}</span>
       <span class="chips">${x.nature ? `<span class="chip">${esc(x.nature)}</span>` : ""}${x.alpha ? `<span class="chip alpha">${MARK}Alpha</span>` : ""}${x.hidden ? `<span class="chip">${GEM} Hidden Ability possible</span>` : ""}${x.ot === "keeps" ? `<span class="chip good">Keeps your OT</span>` : x.ot === "loses" ? `<span class="chip item">Loses your OT</span>` : ""}${risk.length ? `<span class="chip item">Uses up ${risk.some(p => p.alpha && !x.alpha) ? "an Alpha" : "a trained Pokémon"}</span>` : ""}</span>
       <span class="small muted foot">${esc(apart ? `${account(a.account_id)} and ${account(b.account_id)}` : account(a.account_id))}</span></span></button>`; };
    const rule = p => { const s = species[p.species]; return s.name === "Ditto" ? "any shiny that can breed" : (s.male === null ? "a shiny of its own family" : `a shiny ${p.gender === "F" ? "male" : "female"} in the ${s.groups.join(" or ")} egg group`) + ", or a shiny Ditto"; };
    const alone = r.alone.map(id => by[id]);
    $("#rows").innerHTML = `${r.pairs.length ? `<h3>${plural(r.pairs.length, "pair")} you can breed now</h3><div class="cards">${r.pairs.slice(0, shinyGoal.show).map(card).join("")}</div>${r.pairs.length > shinyGoal.show ? `<div style="text-align:center;margin-top:20px"><button class="btn" id="sh-more">Show more</button></div>` : ""}` : `<h3>No pairs yet</h3><p class="muted">${shinyGoal.nature ? "None of your pairs can pass that nature on." : "None of your shinies fit together."}</p>`}
     ${alone.length ? `<h3 style="margin-top:26px">Still need a partner</h3><ul class="needs">${alone.map(p => `<li class="get">${face(p.species, "s", true)}<span><b>${esc(p.species)}</b> ${sex(p.gender)} <span class="small muted">${p.ivs.join("/")}, on ${esc(account(p.account_id))}</span><br><span class="small">Look for ${esc(rule(p))}</span></span></li>`).join("")}</ul>` : ""}
     <p class="small muted" style="margin-top:18px">${left ? `Left out: ${esc(left)}. ` : ""}Two IVs come from the better parent, two can be fixed with Power items and two are averaged. The averages assume the game picks those stats evenly. The rules are from player guides, and so is when a shiny keeps its OT.</p>`;
    if ($("#sh-more")) $("#sh-more").onclick = () => { shinyGoal.show += 80; shinyView(); };
    $$("[data-i]").forEach(b => b.onclick = () => { const x = r.pairs[+b.dataset.i]; Object.assign(pair, { a: x.a, b: x.b, item_a: x.items[0] || "", item_b: x.items[1] || "" }); go("pair"); scrollTo(0, 0); });
  } catch (e) { if (tab === "shiny" && turn === shinyTurn) $("#rows").innerHTML = `<p class="error">${esc(e.message)}</p>`; }
}

/* ------------------------------------------------------------------ pair */
const slot = (p, id, word, off) => p ? `<button type="button" class="slot full tint" style="${tint(p.species)}" id="${id}">${face(p.species, "l")}<span><span class="title">${p.shiny ? STAR + " " : ""}${p.alpha ? MARK + " " : ""}${esc(p.species)} ${sex(p.gender)}</span><br><span class="small">${esc(p.nature)}, on ${esc(account(p.account_id))}</span><br>${strip(p.ivs, is31)}</span></button>` : `<button type="button" class="slot" id="${id}" ${off ? "disabled" : ""}><span class="title">${word}</span></button>`;
const pickMon = (title, mons, done) => choose(title, mons.map(p => ({ key: p.id, name: p.species, find: [p.nature, account(p.account_id), p.raid ? "raid" : "", p.trained ? "trained" : ""].join(" "), sub: `${sex(p.gender)} ${p.ivs.map(v => v ?? "?").join("/")}<br>${esc(account(p.account_id))}${guarded(p) ? "<br><b>Protected</b>" : ""}` })), k => done(+k));
function pairView() {
  const mons = state.pokemon.filter(p => species[p.species]?.breeds).sort((a, b) => a.species.localeCompare(b.species));
  const a = mons.find(p => p.id === pair.a), fits = a ? mons.filter(b => couple(a, b)) : [];
  if (!fits.some(p => p.id === pair.b)) pair.b = null;
  const held = v => options(["Everstone", ...ref.stats.map(s => [ref.power[s], `${ref.power[s]} (${SHORT[ref.stats.indexOf(s)]})`])], v, "Nothing");
  const b = fits.find(p => p.id === pair.b);
  $("#main").innerHTML = `<h2>Check a pair</h2><p class="muted">See the exact odds for one breed before you give up both parents.</p>
   <div class="stack" style="margin-top:18px"><div class="grid2"><div class="stack">${slot(a, "a", "Choose the first parent")}<label>Holding<select id="ia">${held(pair.item_a)}</select></label></div>
   <div class="stack">${slot(b, "b", a ? (fits.length ? `Choose from ${fits.length} that fit` : "None of yours can breed with it") : "Then the second parent", !fits.length)}<label>Holding<select id="ib">${held(pair.item_b)}</select></label></div></div>
   <fieldset><legend>Stats you care about, at <select id="pm" style="width:auto;padding:2px 6px">${options([31, 30, 28, 25, 20], pair.min)}</select> or better</legend><div class="chips">${ref.stats.map((s, i) => `<button class="pick" data-s="${s}" aria-pressed="${pair.want.includes(s)}">${SHORT[i]}</button>`).join("")}</div></fieldset></div>
   <div id="odds" style="margin-top:18px"></div>`;
  $("#a").onclick = () => pickMon("First parent", mons, k => { pair.a = k; pairView(); });
  $("#b").onclick = () => pickMon("Second parent", fits, k => { pair.b = k; pairView(); });
  $("#ia").onchange = e => { pair.item_a = e.target.value; odds(); }; $("#ib").onchange = e => { pair.item_b = e.target.value; odds(); };
  $("#pm").onchange = e => { pair.min = +e.target.value; odds(); };
  $$("[data-s]").forEach(b => b.onclick = () => { const s = b.dataset.s; pair.want = pair.want.includes(s) ? pair.want.filter(x => x !== s) : [...pair.want, s]; b.setAttribute("aria-pressed", pair.want.includes(s)); odds(); });
  odds();
}
function couple(a, b) {
  if (a.id === b.id || a.shiny !== b.shiny) return false;
  const x = species[a.species], y = species[b.species], da = x.name === "Ditto", db = y.name === "Ditto";
  if (da || db) return !(da && db);
  if (x.male === null || y.male === null) return x.male === y.male && x.egg.join() === y.egg.join() && x.groups.join() === y.groups.join() && family(x.name, y.name);
  return a.gender !== b.gender && x.groups.some(g => y.groups.includes(g));
}
const family = (a, b) => species[a].line === species[b].line;
async function odds() {
  const el = $("#odds"); if (!pair.a || !pair.b) { el.innerHTML = ""; return; }
  try {
    const r = await api("pair", { a: pair.a, b: pair.b, item_a: pair.item_a, item_b: pair.item_b, ivs: Object.fromEntries(pair.want.map(s => [s, pair.min])) });
    if (r.problem) { el.innerHTML = `<div class="panel"><p class="error" style="margin:0">${esc(r.problem)}</p></div>`; return; }
    const pct = p => p > .995 && p < 1 ? ">99%" : p > 0 && p < .01 ? "<1%" : Math.round(p * 100) + "%";
    el.innerHTML = `<div class="stack">${r.success !== null ? `<div class="banner ${r.success < .5 ? "need" : ""}"><h2>${pct(r.success)} chance of ${pair.want.map(s => SHORT[ref.stats.indexOf(s)]).join(", ")} at ${pair.min}${pair.min < 31 ? " or better" : ""}</h2></div>` : ""}
    <div class="panel"><div class="row" style="margin-bottom:10px">${face(r.baby.split(" or ")[0])}<h3 style="margin:0">Baby: ${esc(r.baby)}</h3></div><div class="chips" style="margin-bottom:12px"><span class="chip">${r.nature ? esc(r.nature) + " nature, guaranteed" : "Random nature"}</span>${r.egg_moves.map(m => `<span class="chip good">${esc(m)}</span>`).join("")}${r.hidden ? `<span class="chip">${GEM} Hidden Ability possible</span>` : ""}${r.alpha ? `<span class="chip alpha">${MARK}Alpha</span>` : ""}${r.shiny ? `<span class="chip good">Shiny</span>` : ""}</div>
    <table><thead><tr><th>Stat</th><th>Possible IVs</th></tr></thead><tbody>${r.dist.map((d, i) => `<tr><td class="name">${SHORT[i]}</td><td><div class="row" style="gap:18px">${d.map(([v, p]) => `<span class="row num"><b>${v}</b><span class="bar"><i style="width:${p * 100}%"></i></span>${pct(p)}</span>`).join("")}</div></td></tr>`).join("")}</tbody></table></div></div>`;
  } catch (e) { el.innerHTML = `<p class="error">${esc(e.message)}</p>`; }
}

/* ------------------------------------------------------------------- box */
const TYPES = "Normal Fire Water Electric Grass Ice Fighting Poison Ground Flying Psychic Bug Rock Ghost Dragon Dark Steel".split(" ");
const NO_FILTER = () => ({ text: "", kinds: [], types: [], nature: "", gender: "", ivs: {}, perfect: "", zero: "", evs: "", ability: "", move: "", moveType: "", group: "", stage: "", from: "", to: "", show: 60 });
const filter = { account: "", sort: "iv", ...NO_FILTER() };
let filterOpen = false;
const iv = (p, stat) => p.ivs[ref.stats.indexOf(stat)] ?? -1;
const evolved = id => evolved.ids.has(id);       // is there a Pokemon that evolves from this one?
// [key, name, test, group]. Two of the same group widen the search, anything else narrows it.
const TIERS = [[3, 60], [4, 75], [5, 95], [6, 100]];       // the lowest level each raid lets in; higher ones are fine
const ownOT = p => !!p.ot && p.ot === state.accounts.find(a => a.id === p.account_id)?.ot;       // 6★ raids want four of these
const KINDS = [["", "Everything", () => true], ["material", "Can breed away", material], ["raid-p", "Physical raiders", p => p.raid === "physical", "raid"], ["raid-s", "Special raiders", p => p.raid === "special", "raid"],
  ["support", "Raid support", p => p.support, "raid"], ["near", "Raid IVs, wrong nature", p => !p.raid && !p.raider && p.species !== "Ditto" && iv(p, "spe") >= 30 && (iv(p, "atk") >= 30 || iv(p, "spa") >= 30)],
  ["trained", "EV trained", p => p.trained], ["alpha", "Alpha", p => p.alpha], ["shiny", "Shiny", p => p.shiny], ["hidden", "Hidden Ability", p => p.hidden], ["egg", "Has an egg move", p => { const s = species[p.species]; return s && p.moves.some(m => s.egg.includes(m) && !s.natural.includes(m)); }],
  ["ditto", "Ditto", p => p.species === "Ditto"], ["gift", "Starters and gifts", p => p.gift], ["keep", "Marked Keep", p => p.keep], ["own", "My own OT", ownOT], ...TIERS.map(([n, from]) => ["tier" + n, `${n}★ raids`, p => p.level >= from, "tier"]),
  ["check", "Missing details", p => !p.nature || !p.ability || !p.gender || !p.moves.length || p.ivs.includes(null)]];
/* Everything under More filters: [field, label for the summary line, test]. */
const MORE = {
  nature: [v => natureName(v), (p, v) => v.startsWith("up-") ? ref.natures[p.nature]?.[0] === v.slice(3) : ref.raid[v] ? ref.raid[v].includes(p.nature) : p.nature === v],
  gender: [v => ({ F: "Female", M: "Male", N: "No gender" })[v], (p, v) => p.gender === v],
  perfect: [v => `${v}+ stats at 31`, (p, v) => good(p) >= +v],
  zero: [v => `0 ${SHORT[ref.stats.indexOf(v)]} IV`, (p, v) => iv(p, v) === 0],
  evs: [v => `${SHORT[ref.stats.indexOf(v)]} EVs`, (p, v) => (p.evs?.[ref.stats.indexOf(v)] || 0) >= 200],
  ability: [v => v, (p, v) => (p.ability || "").toLowerCase().includes(v.toLowerCase())],
  move: [v => `Knows ${v}`, (p, v) => p.moves.some(m => m.toLowerCase().includes(v.toLowerCase()))],
  moveType: [v => `Knows a ${v} move`, (p, v) => p.moves.some(m => ref.move_types[m] === v)],
  group: [v => `${v} egg group`, (p, v) => !!species[p.species]?.groups.includes(v)],
  stage: [v => ({ last: "Fully evolved", more: "Can still evolve", baby: "Baby" })[v], (p, v) => { const s = species[p.species]; return !!s && (v === "baby" ? s.baby : evolved(s.id) === (v === "more")); }],
  from: [v => `Level ${v} or more`, (p, v) => (p.level || 0) >= +v],
  to: [v => `Level ${v} or less`, (p, v) => !!p.level && p.level <= +v],
};
const typed = (p, t) => !!species[p.species]?.types.includes(t) || !!p.hits[t];
/* With a type picked, say which strong move makes it count, or that a raider still needs one. */
const why = p => filter.types.filter(t => typed(p, t)).map(t => p.hits[t] ? `<span class="chip"><i class="dot t-${t}"></i>${t}: ${esc(p.hits[t])}</span>` : p.raid ? `<span class="chip"><i class="dot t-${t}"></i>No strong ${t} move yet</span>` : "").join("");
const natureName = v => v.startsWith("up-") ? `Raises ${ref.stat_names[v.slice(3)] || SHORT[ref.stats.indexOf(v.slice(3))]}` : v === "raid-atk" ? "Physical raider nature" : v === "raid-spa" ? "Special raider nature" : v;
const total = list => list.reduce((a, v) => a + (v || 0), 0);
const good = p => p.ivs.filter(v => v === 31).length;
const SORTS = { new: ["Newest", (a, b) => b.id - a.id], iv: ["Most 31s", (a, b) => good(b) - good(a) || total(b.ivs) - total(a.ivs)], total: ["Highest IVs in total", (a, b) => total(b.ivs) - total(a.ivs)], spe: ["Highest Speed IV", (a, b) => iv(b, "spe") - iv(a, "spe") || total(b.ivs) - total(a.ivs)], evs: ["Most EVs", (a, b) => total(b.evs || []) - total(a.evs || [])], name: ["Name", (a, b) => a.species.localeCompare(b.species)], level: ["Level", (a, b) => (b.level || 0) - (a.level || 0)] };
function boxView() {
  $("#main").innerHTML = `<div class="stack"><div class="row between"><h2>My Pokémon</h2><div class="row"><button class="btn" id="add">Add by hand</button>${state.imports ? `<button class="btn go" id="import">Import from game</button>` : ""}</div></div>
   <div class="chips" id="accs"><button class="pick" data-a="" aria-pressed="${!filter.account}">All accounts (${state.pokemon.length.toLocaleString("en-US")})</button>${state.accounts.map(a => `<button class="pick" data-a="${a.id}" aria-pressed="${filter.account == a.id}">${esc(a.name)} (${state.pokemon.filter(p => p.account_id === a.id).length})</button>`).join("")}<button class="btn link" id="new-acc">Add account</button>${filter.account ? `<button class="btn link" id="ren-acc">Edit account</button><button class="btn link danger" id="del-acc">Delete account</button>` : ""}</div>
   <div class="row"><input id="q" type="search" placeholder="Search name, nature, ability, move or OT" aria-label="Search" value="${esc(filter.text)}" style="flex:1 1 260px"><label class="row">Sort by<select id="sort" style="width:auto;margin:0">${options(Object.entries(SORTS).map(([k, v]) => [k, v[0]]), filter.sort)}</select></label></div>
   <div id="kinds"><div class="chips">${KINDS.filter(k => k[3] !== "tier" && (k[0] !== "own" || state.pokemon.some(p => p.ot))).map(([k, n]) => `<button class="pick" data-kind="${k}" aria-pressed="${k ? filter.kinds.includes(k) : !filter.kinds.length}">${{ alpha: MARK + " ", hidden: GEM + " ", shiny: STAR + " " }[k] || ""}${n}</button>`).join("")}</div>
    <div class="chips tiers"><b class="small">High enough level for</b>${TIERS.map(([n, from]) => `<button class="pick" data-kind="tier${n}" aria-pressed="${filter.kinds.includes("tier" + n)}">${n}★ raids <span class="lv">Lv ${from}${from < 100 ? "+" : ""}</span></button>`).join("")}</div></div>
   <div class="chips types" id="types" role="group" aria-label="Type"><b class="small">Is this type, or knows a strong move of it</b>${TYPES.map(t => `<button class="pick type" data-type="${t}" aria-pressed="${filter.types.includes(t)}"><i class="t-${t}"></i>${t}</button>`).join("")}</div>
   <details class="panel filters" id="more-f" ${filterOpen ? "open" : ""}><summary><b>More filters: IVs, nature, moves, ability, level and more</b></summary><div class="filter-grid">
    <fieldset><legend>IVs of at least</legend><div class="six">${ref.stats.map((k, i) => `<label>${SHORT[i]}<input data-fiv="${k}" inputmode="numeric" maxlength="2" placeholder="any" value="${filter.ivs[k] ?? ""}"></label>`).join("")}</div></fieldset>
    ${pickOne("nature", "Nature", [["raid-atk", "Physical raider: Adamant, Jolly, Lonely or Naughty"], ["raid-spa", "Special raider: Modest, Timid, Mild or Rash"], ...ref.stats.slice(1).map(s => ["up-" + s, natureName("up-" + s)]), ...Object.keys(ref.natures).sort().map(n => [n, natureLabel(n)])])}
    ${pickOne("gender", "Gender", [["F", "Female"], ["M", "Male"], ["N", "None"]])}
    ${pickOne("perfect", "How many 31s", [1, 2, 3, 4, 5, 6].map(n => [String(n), n === 6 ? "All 6" : `${n} or more`]))}
    ${pickOne("zero", "A 0 IV in", [["atk", "Attack"], ["spe", "Speed (Trick Room)"]])}
    ${pickOne("evs", "EVs trained in", ref.stats.map((s, i) => [s, SHORT[i]]))}
    <label>Knows this move<input data-more="move" list="f-moves" placeholder="any" autocomplete="off" value="${esc(filter.move)}"></label>
    ${pickOne("moveType", "Knows a move of type", TYPES.map(t => [t, t]))}
    <label>Ability<input data-more="ability" list="f-abs" placeholder="any" autocomplete="off" value="${esc(filter.ability)}"></label>
    ${pickOne("group", "Egg group", [...new Set(Object.values(species).flatMap(s => s.groups))].sort().map(g => [g, g]))}
    ${pickOne("stage", "Evolution", [["last", "Fully evolved"], ["more", "Can still evolve"], ["baby", "Baby"]])}
    <fieldset><legend>Level</legend><div class="grid2" style="gap:8px"><input data-more="from" inputmode="numeric" maxlength="3" placeholder="from" aria-label="Lowest level" value="${esc(filter.from)}"><input data-more="to" inputmode="numeric" maxlength="3" placeholder="to" aria-label="Highest level" value="${esc(filter.to)}"></div></fieldset></div>
    <datalist id="f-moves">${[...new Set(state.pokemon.flatMap(p => p.moves))].sort().map(m => `<option value="${esc(m)}">`).join("")}</datalist><datalist id="f-abs">${[...new Set(state.pokemon.map(p => p.ability).filter(Boolean))].sort().map(m => `<option value="${esc(m)}">`).join("")}</datalist></details>
   <div class="chips" id="active"></div><div id="list"></div></div>`;
  evolved.ids = new Set(Object.values(species).map(s => s.from).filter(Boolean));
  $("#add").onclick = () => needAccount(() => form({ account_id: +filter.account || state.accounts[0].id }));
  if ($("#import")) $("#import").onclick = () => needAccount(importer);
  $$("#accs .pick").forEach(b => b.onclick = () => { filter.account = b.dataset.a; filter.show = 60; boxView(); });
  $$("#kinds .pick").forEach(b => b.onclick = () => { const k = b.dataset.kind; filter.kinds = !k ? [] : filter.kinds.includes(k) ? filter.kinds.filter(x => x !== k) : [...filter.kinds, k]; filter.show = 60; $$("#kinds .pick").forEach(x => x.setAttribute("aria-pressed", x.dataset.kind ? filter.kinds.includes(x.dataset.kind) : !filter.kinds.length)); rows(); });
  $("#more-f").ontoggle = e => { filterOpen = e.target.open; };
  $$("[data-fiv]").forEach(i => i.oninput = () => { const v = parseInt(i.value); v >= 1 && v <= 31 ? filter.ivs[i.dataset.fiv] = v : delete filter.ivs[i.dataset.fiv]; filter.show = 60; rows(); });
  $$("[data-more]").forEach(i => i.oninput = () => { filter[i.dataset.more] = i.value.trim(); filter.show = 60; rows(); });
  $$("#types .pick").forEach(b => b.onclick = () => { const t = b.dataset.type, on = !filter.types.includes(t); filter.types = on ? [...filter.types, t] : filter.types.filter(x => x !== t); b.setAttribute("aria-pressed", on); filter.show = 60; rows(); });
  $("#sort").onchange = e => { filter.sort = e.target.value; rows(); };
  $("#new-acc").onclick = () => nameAccount(); if ($("#ren-acc")) $("#ren-acc").onclick = () => nameAccount(+filter.account);
  if ($("#del-acc")) $("#del-acc").onclick = () => { const id = +filter.account, n = state.pokemon.filter(p => p.account_id === id).length; ask(`Delete ${account(id)}?`, n ? `This also removes its ${n} Pokémon from this app. Nothing changes in the game.` : "It has no Pokémon in it.", "Delete account", async () => { state = await api("delete-account", { id }); filter.account = ""; lastPlan = null; boxView(); }); };
  $("#q").oninput = e => { filter.text = e.target.value; filter.show = 60; rows(); }; rows();
}
const pickOne = (key, label, list) => `<label>${label}<select data-more="${key}">${options(list, filter[key], "Any")}</select></label>`;
/* The filters in use, each with a way to take it off again. */
function active() {
  const on = [...filter.kinds.map(k => ["kind:" + k, KINDS.find(x => x[0] === k)[1]]), ...filter.types.map(t => ["type:" + t, t]), ...Object.entries(filter.ivs).map(([s, v]) => ["iv:" + s, `${SHORT[ref.stats.indexOf(s)]} ${v}+`]), ...Object.keys(MORE).filter(k => filter[k]).map(k => ["more:" + k, MORE[k][0](filter[k])])];
  $("#active").innerHTML = on.length ? on.map(([k, n]) => `<button class="chip off" data-off="${k}" aria-label="Remove ${esc(n)}">${esc(n)} ×</button>`).join("") + `<button class="btn link" id="f-clear">Clear all</button>` : "";
  $$("[data-off]").forEach(b => b.onclick = () => { const [what, k] = b.dataset.off.split(":"); what === "iv" ? delete filter.ivs[k] : what === "more" ? filter[k] = "" : filter[what + "s"] = filter[what + "s"].filter(x => x !== k); filter.show = 60; boxView(); });
  if ($("#f-clear")) $("#f-clear").onclick = () => { Object.assign(filter, NO_FILTER()); boxView(); };
}
function rows() {
  active();
  const q = filter.text.trim().toLowerCase(), chosen = KINDS.filter(k => filter.kinds.includes(k[0])), more = Object.entries(MORE).filter(([k]) => filter[k]), least = Object.entries(filter.ivs).map(([k, v]) => [ref.stats.indexOf(k), v]);
  const list = state.pokemon.filter(p => (!filter.account || p.account_id == filter.account) && chosen.every(k => k[2](p) || k[3] && chosen.some(o => o[3] === k[3] && o[2](p))) && (!filter.types.length || filter.types.some(t => typed(p, t))) && more.every(([k, [, test]]) => test(p, filter[k])) && least.every(([i, v]) => p.ivs[i] >= v) && (!q || [p.species, p.nature, p.ability, p.note, p.ot, ...p.moves].join(" ").toLowerCase().includes(q))).sort(SORTS[filter.sort][1]);
  $("#list").innerHTML = list.length ? `<p class="muted small">${list.length.toLocaleString("en-US")} Pokémon${filter.kinds.includes("material") ? ". Plans may use these up. Everything else is protected or can't breed" : ""}. Is something wrong? Press a Pokémon to edit it.</p><div class="cards">${list.slice(0, filter.show).map(p => `<button class="card" data-e="${p.id}"><span class="top tint" style="${tint(p.species)}"><span><span class="title">${p.shiny ? STAR + " " : ""}${p.alpha ? MARK + " " : ""}${esc(p.species)} ${sex(p.gender)}</span><br><span class="small">${p.level ? "Level " + p.level : ""}</span></span>${face(p.species, "", p.shiny)}</span>
      <span class="body">${strip(p.ivs, is31, true)}<span class="small"><b>${esc(p.nature)}</b>${p.ability ? `, ${esc(p.ability)}${p.hidden ? ` ${GEM}` : ""}` : p.hidden ? `, ${GEM}` : ""}</span><span class="small muted">${esc(p.moves.join(", "))}</span>${tags(p) || why(p) ? `<span class="chips">${why(p)}${tags(p)}</span>` : ""}<span class="small muted foot">${esc(account(p.account_id))}<span class="edit">Edit</span></span></span></button>`).join("")}</div>${list.length > filter.show ? `<div style="text-align:center;margin-top:20px"><button class="btn" id="load">Show more</button></div>` : ""}`
    : state.pokemon.length ? `<p class="muted">No Pokémon match.</p>` : `<h3>No Pokémon yet</h3><p class="muted">Press Import from game to add them all at once.</p>`;
  if ($("#load")) $("#load").onclick = () => { filter.show += 120; rows(); };
  $$("[data-e]").forEach(b => b.onclick = () => { const p = state.pokemon.find(x => x.id === +b.dataset.e); form(p, { id: p.id, title: `Edit ${p.species}` }); });
}

/* --------------------------------------------------------------- dialogs */
const dlg = $("#dialog");
function open_(html, wide) { dlg.className = wide ? "wide" : ""; dlg.innerHTML = html; if (!dlg.open) dlg.showModal(); $$("[data-close]", dlg).forEach(b => b.onclick = () => dlg.close()); }
function ask(title, text, yes, fn) { open_(`<h2>${esc(title)}</h2><p>${esc(text)}</p><div class="row"><button class="btn" data-close>Cancel</button><button class="btn danger" id="yes">${esc(yes)}</button></div>`); $("#yes").onclick = async () => { try { await fn(); dlg.close(); } catch (e) { toast(e.message); } }; }
function nameAccount(id, then) {
  open_(`<form class="stack"><h2>${id ? "Edit account" : "Add an account"}</h2><label>Account name<input id="nm" value="${id ? esc(account(id)) : ""}" maxlength="40" placeholder="Your character's name"></label>${state.accounts.some(a => a.id !== id) ? `<label>Shares an Account Box with<select id="nm-box">${options(state.accounts.filter(a => a.id !== id).map(a => [a.id, a.name]), state.accounts.find(a => a.id !== id && a.login === state.accounts.find(x => x.id === id)?.login)?.id, "Nobody")}</select></label><p class="small muted">Characters on the same game login share one Account Box, so they can pass Pokémon without trading.</p>` : ""}${id ? `<label>OT name<input id="nm-ot" value="${esc(state.accounts.find(a => a.id === id)?.ot)}" maxlength="40" placeholder="Filled in when you import the game's export"></label><p class="small muted">The name shown as OT on Pokémon this character caught or hatched. The My own OT filter uses it.</p>` : ""}<p class="error" id="err"></p><div class="row"><button type="button" class="btn" data-close>Cancel</button><button class="btn go">${id ? "Save" : "Add account"}</button></div></form>`);
  $("form", dlg).onsubmit = async e => { e.preventDefault(); try { state = await api("account", { id, name: $("#nm").value, shares: +$("#nm-box")?.value || null, ...(id ? { ot: $("#nm-ot").value } : {}) }); dlg.close(); if (!id) filter.account = String(state.accounts.at(-1).id); boxView(); then && then(); } catch (x) { $("#err").textContent = x.message; } };
}
const needAccount = fn => state.accounts.length ? fn() : nameAccount(null, fn);
function form(p = {}, o = {}) {
  const bad = new Set(o.unsure || []), u = k => bad.has(k) ? "unsure" : "";
  const moves = [0, 1, 2, 3].map(i => p.moves?.[i] || "");
  open_(`<form class="stack"><div class="row">${p.species ? face(p.species, "", p.shiny) : ""}<h2>${esc(o.title || "Add a Pokémon")}</h2></div>${o.intro ? `<p>${esc(o.intro)}</p>` : ""}
   <div class="grid2"><label>Pokémon<input id="f-species" class="${u("species")}" list="dl-species" value="${esc(p.species)}" autocomplete="off"></label><label>Account<select id="f-acc">${options(state.accounts.map(a => [a.id, a.name]), p.account_id)}</select></label></div>
   <fieldset><legend>IVs</legend><div class="six">${SHORT.map((s, i) => `<label>${s}<input class="f-iv ${u("ivs")}" inputmode="numeric" placeholder="–" value="${p.ivs?.[i] ?? ""}"></label>`).join("")}</div><div class="small muted" style="margin-top:4px">You can paste 31/20/14/5/31/9 into the first box.</div></fieldset>
   <details ${p.evs?.some(v => v) ? "open" : ""}><summary>EVs (only matter if it's trained)</summary><div class="six" style="margin-top:8px">${SHORT.map((s, i) => `<label>${s}<input class="f-ev" inputmode="numeric" placeholder="0" value="${p.evs?.[i] || ""}"></label>`).join("")}</div></details>
   <div class="grid3"><label>Gender<select id="f-gender" class="${u("gender")}"></select></label><label>Nature<select id="f-nature" class="${u("nature")}">${options(Object.keys(ref.natures).sort().map(n => [n, natureLabel(n)]), p.nature, "Unknown")}</select></label><label>Level<input id="f-level" inputmode="numeric" value="${p.level ?? ""}"></label></div>
   <label>Ability<select id="f-ability" class="${u("ability")}"></select></label>
   <fieldset><legend>Moves</legend><div class="grid2" style="gap:6px">${moves.map((m, i) => `<input class="f-move ${u("moves")}" list="dl-moves" value="${esc(m)}" aria-label="Move ${i + 1}" autocomplete="off">`).join("")}</div></fieldset>
   <label>Raids<select id="f-raider">${options([["physical", "Raid ready, physical"], ["special", "Raid ready, special"], ["support", "Raid ready, support"], ["no", "Not for raids"]], p.raider, "Automatic: goes by IVs, nature, ability and moves")}</select></label>
   <label>Original Trainer (OT)<input id="f-ot" maxlength="40" value="${esc(p.ot)}" autocomplete="off" placeholder="Not known. The game's export fills this in"></label>
   <div class="row" style="gap:10px 18px;flex-wrap:wrap">${[["hidden", "Hidden Ability unlocked"], ["shiny", "Shiny"], ["alpha", "Alpha"], ["keep", "Keep: never use for breeding"], ["stock", "OK to breed away, even if it's a raid or trained Pokémon"]].map(([k, t]) => `<label class="check"><input type="checkbox" id="f-${k}" ${p[k] ? "checked" : ""}>${t}</label>`).join("")}</div>
   <p class="error" id="err"></p><div class="row between"><div class="row"><button type="button" class="btn" data-close>Cancel</button><button class="btn go">Save</button></div>${o.id ? `<button type="button" class="btn link danger" id="del">Delete</button>` : ""}</div></form>`);
  const fill = () => { const s = species[findName($("#f-species").value)];
    $("#f-gender").innerHTML = !s || (s.male > 0 && s.male < 1) ? options([["F", "Female"], ["M", "Male"]], p.gender, "Choose…") : options([s.male === null ? ["N", "None"] : s.male ? ["M", "Male"] : ["F", "Female"]], "");
    const known = s ? [...s.abilities, ...(s.hidden ? [[s.hidden, s.hidden + " (hidden)"]] : [])] : [];
    if (p.ability && !known.some(k => (Array.isArray(k) ? k[0] : k) === p.ability)) known.push(p.ability);
    $("#f-ability").innerHTML = options(known, p.ability, "Unknown"); };
  fill(); $("#f-species").onchange = () => { p = { ...p, gender: $("#f-gender").value, ability: $("#f-ability").value }; fill(); };
  $("#f-ability").onchange = e => { if (e.target.value && e.target.value === species[findName($("#f-species").value)]?.hidden) $("#f-hidden").checked = true; };
  $("#f-raider").onchange = e => { if (e.target.value && e.target.value !== "no") $("#f-stock").checked = false; };        // raid ready and fine to breed away can't both be true
  $("#f-stock").onchange = e => { if (e.target.checked && $("#f-raider").value !== "no") $("#f-raider").value = ""; };
  const ivs = $$(".f-iv", dlg);
  ivs[0].onpaste = e => { const t = e.clipboardData.getData("text").match(/\d+/g); if (t?.length === 6) { e.preventDefault(); ivs.forEach((x, i) => x.value = t[i]); } };
  $("form", dlg).onsubmit = async e => { e.preventDefault();
    const num = v => v.trim() === "" ? null : Number(v), ab = $("#f-ability").value;
    const d = { ...p, species: findName($("#f-species").value), account_id: +$("#f-acc").value, ivs: ivs.map(x => num(x.value)), gender: $("#f-gender").value, nature: $("#f-nature").value, level: num($("#f-level").value), ability: ab, hidden: $("#f-hidden").checked, evs: $$(".f-ev", dlg).map(x => num(x.value) || 0), moves: $$(".f-move", dlg).map(m => m.value.trim()).filter(Boolean), shiny: $("#f-shiny").checked, alpha: $("#f-alpha").checked, keep: $("#f-keep").checked, stock: $("#f-stock").checked, raider: $("#f-raider").value, ot: $("#f-ot").value };
    try { if (o.save) { o.save(d); return; } state = await api("pokemon", { pokemon: d, id: o.id, consumes: o.consumes }); dlg.close(); toast("Saved"); lastPlan = null; o.done ? o.done() : boxView(); } catch (x) { $("#err").textContent = x.message; } };
  if ($("#del")) $("#del").onclick = () => ask(`Delete ${p.species}?`, "This removes it from this app. Nothing changes in the game.", "Delete", async () => { state = await api("delete-pokemon", { id: o.id }); lastPlan = null; boxView(); });
}

/* ---------------------------------------------------------------- import */
// The app runs on the player's own computer, so only that computer's steps are shown.
const OS = /Mac/.test(navigator.platform) ? { name: "Mac", opens: "Finder shows you the file.", paste: "press <b>Cmd + Shift + G</b>, paste this and press <b>Return</b>, then press <b>Open</b>", look: "In Finder, press <b>Cmd + Shift + G</b>, paste this and press <b>Return</b>: <code>~/Library/Application Support/com.pokeemu.macos/pokemmo-client-live/dump/resources</code>" }
  : /Win/.test(navigator.platform) ? { name: "Windows", opens: "File Explorer shows you the file.", paste: "paste this into <b>File name</b> and press <b>Enter</b>", look: "Right-click your PokeMMO shortcut and press <b>Open file location</b>. Then open the folder <b>dump</b>, then <b>resources</b>." }
  : { name: "Linux", opens: "Your file manager opens the folder.", paste: "press <b>Ctrl + L</b>, paste this and press <b>Enter</b>", look: "Open the folder PokeMMO is in, then <b>dump</b>, then <b>resources</b>." };
function byHand(file) {
  $("#byhand").innerHTML = `<h3 style="margin:0 0 6px">No window opened? On ${OS.name}:</h3>` + (file ? `<p>Press <b>Choose file</b>, ${OS.paste}:</p><p style="margin-top:6px"><code>${esc(file)}</code> <button class="btn link" id="copy">Copy</button></p>` : `<p>${OS.look}</p>`);
  if (file) $("#copy").onclick = () => navigator.clipboard.writeText(file).then(() => toast("Copied"), () => toast("Couldn't copy. Select the text instead."));
}
function importer() {
  open_(`<div class="stack"><h2>Import from game</h2>
   <label>Which account is this?<select id="i-acc">${options(state.accounts.map(a => [a.id, a.name]), filter.account || state.accounts[0].id)}</select></label>
   <div class="howto"><ol><li>To get all of your Pokémon, first <b>move the ones in your Account Box into your normal PC boxes</b>. The game leaves the Account Box out.</li><li>In PokeMMO open <b>Settings</b>, then <b>Utilities</b>.</li><li>Next to Dump Moddable Resources, press <b>Run Utility</b>.</li><li>Tick only <b>Possessed Pokémon</b> and press <b>Yes</b>.</li><li>Come back here. Your Pokémon show up by themselves.</li></ol><img src="export-howto.gif" alt="PokeMMO's settings: Utilities, Dump Moddable Resources, Possessed Pokémon ticked, Yes"></div>
   <div class="banner" id="ready" role="status"><p>Looking for PokeMMO…</p></div>
   <details id="where"><summary>Not working? Add the file yourself</summary><ol style="margin:10px 0 12px;padding-left:1.3em"><li><button class="btn" id="show">Open the folder</button> <span class="small" id="shown" role="status">${OS.opens}</span></li><li>Drag <b>dump.zip</b> from that window onto this box.</li></ol>
    <div class="drop" id="drop"><p style="margin:0 auto 10px">Drop dump.zip here</p><button class="btn go" id="choose">Choose file</button><input type="file" id="file" accept=".zip" hidden></div><div id="byhand" style="margin-top:14px"></div></details>
   <p class="small muted"><b>More than one character?</b> Import each one here before you run the utility on the next, because the game replaces the file every time. Your other accounts stay as they are in this app. Import again any time to bring your list up to date. Everything is read on this computer.</p><p class="error" id="err"></p><button class="btn" data-close>Cancel</button></div>`, true);
  $("#show").onclick = async () => { try { const { found } = await api("show-export", {}); $("#shown").textContent = found ? "Opened. dump.zip is picked out for you." : "Opened, but there's no dump.zip yet. Run the utility in the game first."; } catch (e) { $("#shown").textContent = e.message; } };
  const drop = $("#drop"); $("#choose").onclick = () => $("#file").click(); $("#file").onchange = e => take([...e.target.files]);
  drop.ondragover = e => { e.preventDefault(); drop.classList.add("over"); }; drop.ondragleave = () => drop.classList.remove("over"); drop.ondrop = e => { e.preventDefault(); take([...e.dataTransfer.files]); };
  // Watches for the file. One made while this is open is read right away; an older one waits for a press.
  const box = $("#ready"), use = () => takeExport(null, +$("#i-acc").value); let first, last, shown;
  const say = (k, h) => { if (k !== shown) { shown = k; box.innerHTML = h; } };
  let spot; byHand();
  const check = async () => { if (!box.isConnected || !dlg.open) return;
    const r = await api("export-ready").catch(() => null); if (!box.isConnected || !dlg.open) return;
    if (r) { const { at, game, file } = r; first ??= at || 0; if (file !== spot) byHand(spot = file);
      if (at && at !== first && at === last) return use();        // the same twice, so the game has finished writing it
      last = at;
      if (at && at === first) { const m = Math.max(0, Math.round((Date.now() / 1000 - at) / 60)), when = m < 1 ? "just now" : m < 60 ? plural(m, "minute") + " ago" : m < 1440 ? plural(Math.round(m / 60), "hour") + " ago" : plural(Math.round(m / 1440), "day") + " ago";
        say("old" + when, `<h3 style="margin:0 0 4px">Found your Pokémon</h3><p>The game saved them ${when}, from whichever character was playing then. Changed anything since? Run the utility again.</p><button class="btn" id="use">Use these</button>`); $("#use").onclick = use; }
      else if (at) say("new", "<p>Found your Pokémon. Reading them…</p>");
      else if (game) say("wait", `<h3 style="margin:0 0 4px">Found PokeMMO</h3><p>Now follow the steps above in the game. This moves on by itself.</p>`);
      else say("none", `<h3 style="margin:0 0 4px">Open PokeMMO so I can find it</h3><p>Leave the game running and come back here.</p>`); }
    setTimeout(check, 2000); };
  check();
}
const SCANNER = false;       // version 1.0 read screen recordings; the code still works, but the export is exact
async function take(files) {
  if (!files.length) return;
  const dump = files.find(f => /\.zip$/i.test(f.name)); if (dump) return takeExport(dump, +$("#i-acc").value);
  if (!SCANNER) { $("#err").textContent = "That isn't dump.zip. Follow the steps above to make it."; return; }
  const acc = +$("#i-acc").value, found = [], failed = [], missed = [];
  dlg.oncancel = e => e.preventDefault();
  open_(`<div class="stack"><div class="row between"><h2>Reading your Pokémon…</h2><b id="seen" role="status"></b></div><progress id="pg"></progress><p class="muted" id="pt">Opening files. The very first import takes a little longer.</p>
   <div class="live" id="live" hidden><figure id="film"><figcaption>Your recording</figcaption><video muted playsinline></video></figure><figure><figcaption>What it's reading</figcaption><div class="scan"><img alt=""><div></div></div></figure><div><p class="small muted" style="margin:0 0 6px">What it read</p><div id="read"></div></div></div><div class="caught" id="caught" aria-hidden="true"></div></div>`, true);
  for (const f of files) {
    try {
      if (f.type.startsWith("image/")) { const r = await api("read-screenshot", f); r.found ? found.push({ ...r, frames: 0, shot: URL.createObjectURL(f) }) : failed.push(`${f.name}: no Pokémon panel found`); continue; }
      let j = await api("read-recording", f); watch(f);
      while (!j.result && !j.error) { await new Promise(r => setTimeout(r, 200)); j = await api("job/" + j.id); watch(f, j); if (j.of) { $("#pg").max = j.of; $("#pg").value = j.at; $("#pt").textContent = `Read ${Math.round(j.at)} of ${Math.round(j.of)} seconds of ${f.name}`; } }
      if (j.error) throw new Error(j.error);
      if (!j.result.length) failed.push(`${f.name}: no Pokémon panels found`);
      j.result.forEach(r => found.push({ ...r, shot: `/api/job/${j.id}/${r.frame}` })); missed.push(...j.missed);
    } catch (e) { failed.push(`${f.name}: ${e.message}`); }
    if (watch.url) { URL.revokeObjectURL(watch.url); watch.url = null; }
  }
  dlg.oncancel = null;
  if (!found.length) { importer(); $("#err").textContent = failed.join(" "); return; }
  // Count copies, so a second identical twin isn't mistaken for one that's already saved.
  const id = d => [d.species, d.nature, d.ivs.join()].join(), have = {}; state.pokemon.filter(p => p.account_id === acc).forEach(p => have[id(p)] = (have[id(p)] || 0) + 1);
  // Characters on one game account share the Account Box, so its Pokémon may already be listed under another name.
  const elsewhere = {}; state.pokemon.filter(p => p.account_id !== acc).forEach(p => elsewhere[id(p)] = p.account_id);
  found.forEach(r => { r.dup = have[id(r.draft)]-- > 0; r.shared = !r.dup && /^Account Box/.test(r.box || "") ? elsewhere[id(r.draft)] : null; r.on = !r.dup && !r.shared; });
  review(found, acc, failed, missed);
}
/* The game's export: exact, so there's nothing to check. What's already in the list is brought up to date instead of added again. */
async function takeExport(f, acc) {
  open_(`<div class="stack"><h2>Reading the game's export…</h2><progress></progress></div>`);
  let r; try { r = f ? await api("read-export", f) : await api("use-export", {}); if (!r.found.length) throw new Error("There are no Pokémon in that file."); } catch (e) { importer(); $("#i-acc").value = acc; $("#err").textContent = e.message; return; }
  const id = d => [species[d.species]?.line, d.nature, d.ivs.join()].join();       // by family, so one that evolved is still recognised
  const uids = {}, looks = {}; state.pokemon.forEach(p => { if (p.uid) uids[p.uid] = p; else (looks[p.account_id + "|" + id(p)] ??= []).push(p); });
  const hits = a => r.found.filter(d => d.uid && uids[d.uid] ? uids[d.uid].account_id === a : looks[a + "|" + id(d)]).length;
  const best = state.accounts.map(a => a.id).sort((a, b) => hits(b) - hits(a))[0], moved = best !== acc && hits(best) > Math.max(hits(acc), r.found.length / 4);
  if (moved) acc = best;
  const LOOK = { species: "evolved", level: "level", moves: "moves", evs: "EVs", ability: "ability", hidden: "Hidden Ability", gender: "gender", shiny: "shiny", alpha: "Alpha", nature: "nature", ivs: "IVs" };
  const same = (k, a, b) => k === "evs" ? String(a || [0, 0, 0, 0, 0, 0]) === String(b) : k === "moves" ? [...a].sort().join() === [...b].sort().join() : String(a) === String(b);
  // Exact ones first, then one that evolved, so twins of a family don't swap places.
  const taken = new Set(), claim = (d, a, strict) => { const p = (looks[a + "|" + id(d)] || []).find(p => !taken.has(p.id) && (!strict || p.species === d.species && p.level === d.level)); if (p) taken.add(p.id); return p; };
  const list = r.found.map(d => { const p = uids[d.uid]; if (p) taken.add(p.id); return { d, p }; });
  for (const strict of [true, false]) list.forEach(x => { x.p ||= claim(x.d, acc, strict); });
  // Not in its own account's export any more, but in this one: it was moved here.
  const left = new Set(state.pokemon.filter(p => p.uid).map(p => p.account_id));
  list.forEach(x => { if (!x.p) { const p = state.accounts.filter(a => a.id !== acc && left.has(a.id)).flatMap(a => looks[a.id + "|" + id(x.d)] || []).find(p => !taken.has(p.id)); if (p) { taken.add(p.id); x.p = p; } } });
  list.forEach(x => { if (!x.p) x.other = state.accounts.find(a => a.id !== acc && looks[a.id + "|" + id(x.d)]?.some(p => !taken.has(p.id)))?.name;
    x.diff = x.p ? Object.keys(LOOK).filter(k => !same(k, x.p[k], x.d[k])).map(k => LOOK[k]) : []; if (x.p && x.p.account_id !== acc) x.diff.unshift(`moved here from ${account(x.p.account_id)}`); x.on = !x.other; });
  const gone = state.pokemon.filter(p => p.account_id === acc && !taken.has(p.id));
  const news = list.filter(x => !x.p), changed = list.filter(x => x.diff.length), rest = list.length - news.length - changed.length;
  // Players breed on one character for the others, so the commonest OT isn't always this one's name. Ask unless it's clear.
  const me = state.accounts.find(a => a.id === acc), plain = s => String(s || "").toLowerCase().replace(/[^a-z0-9]/g, ""), [top, many] = r.names[0] || [];
  const own = me.ot || r.names.find(([n]) => plain(n) === plain(me.name))?.[0] || (many >= r.found.length * .6 && !state.accounts.some(a => a.id !== acc && a.ot === top) ? top : "");
  const names = [...new Set([own, ...r.names.map(n => n[0])])].filter(Boolean);
  const table = (rows, tick) => `<div class="scroll" style="max-height:34vh"><table><tbody>${rows.map(x => `<tr><td>${tick ? `<input type="checkbox" data-new="${list.indexOf(x)}" ${x.on ? "checked" : ""} aria-label="Include ${esc(x.d.species)}">` : ""}</td><td>${face(x.d.species, "s", x.d.shiny)}</td><td><span class="name">${esc(x.d.species)}</span> ${sex(x.d.gender)} <span class="small muted">Lv ${x.d.level}${x.d.alpha ? " · Alpha" : ""}${x.d.shiny ? " · Shiny" : ""}</span></td><td>${strip(x.d.ivs, is31)}</td><td>${esc(x.d.nature)}</td><td class="small">${x.other ? `Already under ${esc(x.other)}` : esc(x.diff.join(", ") || x.d.moves.join(", "))}</td></tr>`).join("")}</tbody></table></div>`;
  open_(`<div class="stack"><h2>${plural(list.length, "Pokémon", "Pokémon")} in the game's export</h2>
   ${moved ? `<p><b>These are ${esc(account(acc))}'s Pokémon</b>, so that's where they'll go.</p>` : ""}${r.skipped.length ? `<p class="error">Couldn't read ${r.skipped.length}: ${esc(r.skipped.join(", "))}</p>` : ""}
   ${news.length ? `<h3>${news.length} new</h3>${table(news, true)}` : ""}${changed.length ? `<h3>${changed.length} changed since last time</h3>${table(changed)}` : ""}
   ${rest ? `<p>${rest} ${news.length || changed.length ? "more " : ""}already in your list, with the same details.</p>` : ""}
   ${gone.length ? `<details><summary>${gone.length} in your list ${gone.length === 1 ? "isn't" : "aren't"} in this file</summary><p class="small">They stay in your list. The export leaves out the Account Box, so they may be in there. If you traded, sold or bred one away, delete it under My Pokémon: ${esc(gone.map(p => `${p.species} (${p.nature || "nature unknown"}, Lv ${p.level ?? "?"})`).join(", "))}</p></details>` : ""}
   ${names.length ? `<label>What is this character called in the game?<select id="own">${options([["", "Not sure"], ...names.map(n => [n, n])], own)}</select></label><p class="small muted">These are the OT names on its Pokémon. Raids need Pokémon with this character's own OT.</p>` : ""}
   <p class="small muted">Your own marks, like Keep and Raids, stay as they are.</p>
   <p class="error" id="err"></p><div class="row"><button class="btn" data-close>Cancel</button><button class="btn go" id="save">Save to ${esc(account(acc))}</button></div></div>`, true);
  $$("[data-new]").forEach(b => b.onchange = () => { list[+b.dataset.new].on = b.checked; });
  $("#save").onclick = async () => { $("#save").disabled = true; try { state = await api("import-export", { account_id: acc, ot: $("#own")?.value, pokemon: list.filter(x => x.p || x.on).map(x => ({ ...x.d, id: x.p?.id })) }); dlg.close(); toast("Saved"); lastPlan = null; filter.account = String(acc); boxView(); } catch (e) { $("#err").textContent = e.message; $("#save").disabled = false; } };
}
/* Shows the reading as it happens: the recording, the panel with every line found in it, and what that says. */
function watch(f, j) {
  if (!j) { const v = $("#film video"); watch.url = URL.createObjectURL(f); watch.frame = null; watch.top = 0; $("#film").hidden = false; $("#caught").innerHTML = "";
    v.onerror = () => { $("#film").hidden = true; }; v.src = watch.url; return; }        // some recordings can be read but not played here
  const n = j.now, v = $("#film video"); if (!n) return;
  $("#live").hidden = false; $("#seen").textContent = `${j.seen} found so far`;
  if (v.readyState && !v.seeking) v.currentTime = n.at + 0.05;
  if (watch.frame === n.frame) return;
  watch.frame = n.frame; const p = n.draft, img = new Image(), src = `/api/job/${j.id}/${n.frame}`;
  img.onload = () => { if (watch.frame !== n.frame || !$("#live")) return; $(".scan img").src = src; $(".scan div").innerHTML = n.marks.map(([x, y, w, h]) => `<i style="left:${x * 100}%;top:${y * 100}%;width:${w * 100}%;height:${h * 100}%"></i>`).join(""); };
  img.src = src;
  $("#read").innerHTML = `<div class="who row">${face(p.species, "", p.shiny)}<div><span class="name">${esc(p.species)}</span> ${sex(p.gender)} ${p.alpha ? MARK : ""}${p.shiny ? STAR : ""}<div class="small muted">Level ${p.level ?? "?"}${n.box ? ` · ${esc(n.box)}` : ""}</div></div></div>${strip(p.ivs, is31, true)}
    <p class="small"><b>${esc(p.nature || "Nature?")}</b> · ${esc(p.ability || "Ability?")} ${p.hidden ? GEM : ""}</p><p class="small muted">${esc(p.moves.join(", "))}</p>${n.unsure.length ? `<span class="chip item">Check ${esc(n.unsure.join(", "))}</span>` : ""}`;
  $("#caught").insertAdjacentHTML("afterbegin", j.last.filter(m => m.id > watch.top).reverse().map(m => face(m.species, "s", m.shiny)).join("")); watch.top = j.seen;
  while ($("#caught").children.length > 40) $("#caught").lastChild.remove();
}
function review(found, acc, failed, missed) {
  const draw = () => {
    const n = found.filter(r => r.on).length, bad = found.filter(r => r.on && r.unsure.length).length;
    open_(`<div class="stack"><h2>Check these ${found.length} Pokémon</h2><p>Compare them with the game before saving. A wrong IV makes a plan that won't work.${bad ? ` <b>${bad} need${bad === 1 ? "s" : ""} something filled in.</b>` : ""}</p>${failed.length ? `<p class="error">${esc(failed.join(" "))}</p>` : ""}${missed.length ? `<p class="error">Skipped ${missed.length}, so record these again: ${esc(missed.map(m => `${m.box} ${m.slot}`).join("; "))}</p>` : ""}
     <div class="scroll" style="max-height:55vh"><table><tbody>${found.map((r, i) => `<tr class="${r.on ? "" : "off"}"><td><input type="checkbox" data-on="${i}" ${r.on ? "checked" : ""} aria-label="Include ${esc(r.draft.species)}"></td><td>${face(r.draft.species, "s", r.draft.shiny)}</td><td><span class="name">${esc(r.draft.species || "Unknown")}</span> ${sex(r.draft.gender)} <span class="small muted">Lv ${r.draft.level ?? "?"}${r.draft.alpha ? " · Alpha" : ""}${r.draft.shiny ? " · Shiny" : ""}${r.box ? ` · ${esc(r.box)}, ${esc(r.slot)}` : ""}</span></td><td>${strip(r.draft.ivs, is31)}</td><td>${esc(r.draft.nature)}</td><td>${esc(r.draft.ability)}</td><td class="small">${esc(r.draft.moves.join(", "))}</td>
     <td class="small">${r.dup ? "Already in your list" : r.shared ? `Shared Account Box, already under ${esc(account(r.shared))}` : r.unsure.length ? `<span class="chip item">Check ${esc(r.unsure.join(", "))}</span>` : r.frames === 1 ? "Seen briefly" : ""}</td><td><button class="btn link" data-fix="${i}">Edit</button> <button class="btn link" data-see="${i}">See image</button></td></tr>`).join("")}</tbody></table></div>
     <p class="small muted">Shiny and Alpha are read from the game. Use Edit to tick Keep on any you never want used for breeding.</p>
     <p class="error" id="err"></p><div class="row"><button class="btn" data-close>Discard</button><button class="btn go" id="save" ${n ? "" : "disabled"}>Save ${n} to ${esc(account(acc))}</button></div></div>`, true);
    $$("[data-on]").forEach(b => b.onchange = () => { found[+b.dataset.on].on = b.checked; draw(); });
    $$("[data-fix]").forEach(b => b.onclick = () => { const r = found[+b.dataset.fix]; form({ ...r.draft, account_id: acc }, { title: "Correct this Pokémon", unsure: r.unsure, save: d => { r.draft = d; r.unsure = []; r.on = true; draw(); } }); $("[data-close]", dlg).onclick = draw; });
    $$("[data-see]").forEach(b => b.onclick = () => { const r = found[+b.dataset.see]; open_(`<div class="stack"><h2>${esc(r.draft.species)}</h2><img src="${esc(r.shot)}" alt="The frame this was read from" style="max-width:100%;border-radius:8px"><div>${strip(r.draft.ivs, is31, true)}</div><button class="btn" id="back">Back to the list</button></div>`, true); $("#back").onclick = draw; });
    $("#save").onclick = async () => { try { state = await api("pokemon-batch", { account_id: acc, pokemon: found.filter(r => r.on).map(r => r.draft) }); dlg.close(); toast("Saved"); lastPlan = null; filter.account = String(acc); boxView(); } catch (e) { $("#err").textContent = e.message; } };
  };
  draw();
}

/* ----------------------------------------------------------------- start */
const systemDark = matchMedia("(prefers-color-scheme: dark)");
const isDark = () => (document.documentElement.dataset.theme || (systemDark.matches ? "dark" : "light")) === "dark";
const themeLabel = () => { $("#theme").textContent = isDark() ? "Light mode" : "Dark mode"; };
$("#theme").onclick = () => { const t = isDark() ? "light" : "dark"; document.documentElement.dataset.theme = t; localStorage.setItem("theme", t); themeLabel(); };
systemDark.onchange = themeLabel; themeLabel();
function go(t) { tab = t; remember({ tab }); $$("#tabs button").forEach(b => b.dataset.tab === t ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current")); ({ plan: planView, sweep: sweepView, alpha: sweepView, shiny: shinyView, pair: pairView, box: boxView })[t](); }
(async () => {
  try {
    [ref, state, colours] = await Promise.all([api("reference"), api("state"), fetch("pokemon/colours.json").then(r => r.ok ? r.json() : {}).catch(() => ({}))]);
    ref.species.forEach(s => species[s.name] = s);
    $("#dl-species").innerHTML = options(ref.species.map(s => s.name)); $("#dl-moves").innerHTML = options(ref.moves);
    $$("#tabs button").forEach(b => b.onclick = () => go(b.dataset.tab));
    go(["plan", "sweep", "alpha", "shiny", "pair", "box"].includes(saved.tab) ? saved.tab : "plan");
  } catch (e) { $("#main").innerHTML = `<p class="error">${esc(e.message)}</p>`; }
})();
