"use strict";
const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const SHORT = [tr("HP"), tr("Atk"), tr("Def"), tr("SpA"), tr("SpD"), tr("Spe")];
const count = number, money = n => "$" + number(Math.round(n));
let ref, state, species = {}, colours = {}, tab;
const saved = JSON.parse(localStorage.getItem("breeder") || "{}");
const remember = o => localStorage.setItem("breeder", JSON.stringify(Object.assign(saved, o)));
const goal = Object.assign({ species: "", ivs: {}, nature: "", ability: "", moves: [], gender: "", accounts: [], use_alpha: false, use_raid: false, alpha: false, shiny: false, costume: false }, saved.goal);
const pair = { a: null, b: null, item_a: "", item_b: "", min: 31, want: [] };
let lastPlan = null, sweepMin = 31, sweepShiny = false, sweepSort = saved.sort || "cost", sweepRole = { atk: "Jolly", spa: "Timid" }[saved.role] ?? (saved.role || "");
if (/^five-/.test(goal.nature)) goal.nature = goal.nature === "five-atk" ? "Jolly" : "Timid";

async function api(path, body) {
  const raw = body instanceof Blob;
  const send = () => fetch("/api/" + path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": raw ? "application/octet-stream" : "application/json" }, body: raw ? body : JSON.stringify(body)
  });
  // Looking things up is safe to repeat if the connection drops, e.g. when the Mac wakes up. Saving isn't.
  const again = body === undefined || ["sweep", "plan", "pair", "shiny", "raids", "raid-cost"].includes(path);
  const r = await send().catch(e => { if (!again) throw e; return new Promise(ok => setTimeout(ok, 1500)).then(send); }).catch(() => { throw new Error(tr("The app isn't running. Close this window and open it again.")); });
  const d = await r.json();
  if (!r.ok) throw new Error(d.error ? msg(d.error) : tr("Something went wrong."));
  return d;
}
function toast(t) { const el = $("#toast"); el.textContent = t; el.classList.add("on"); clearTimeout(toast.t); toast.t = setTimeout(() => el.classList.remove("on"), 2600); }

const account = id => state.accounts.find(a => a.id === id)?.name || "";
const MARK = `<svg class="alpha-mark" role="img" aria-label="${tr("Alpha")}"><use href="#alpha-mark"/></svg>`;
const GEM = `<svg class="gem-mark" role="img" aria-label="${tr("Hidden Ability")}"><title>${tr("Hidden Ability")}</title><use href="#gem-mark"/></svg>`;
const STAR = `<span class="star" role="img" aria-label="${tr("Shiny")}">★</span>`;
/* Event costumes, in the words of the game. Every species that can wear one has just one. */
const COSTUMES = { Royal: tr("Royal"), Pharaoh: tr("Pharaoh"), Pirate: tr("Pirate"), Ninja: tr("Ninja"), Vampire: tr("Vampire"), Winter: tr("Winter"), Santa: tr("Santa"), Rudolph: tr("Rudolph"), "Xmas Tree": tr("Xmas Tree") };
const costume = n => { const c = species[n]?.costume; return c ? tr("{0} costume", COSTUMES[c] || c) : tr("Costume"); };
const SHIRT = n => `<svg class="costume-mark" role="img" aria-label="${esc(costume(n))}"><title>${esc(costume(n))}</title><use href="#costume-mark"/></svg>`;
const worn = p => p.costume ? SHIRT(p.species) + " " : "";
const sex = g => g === "M" ? `<span class="sex-M" aria-label="${tr("male")}">♂</span>` : g === "F" ? `<span class="sex-F" aria-label="${tr("female")}">♀</span>` : "";
const options = (list, value, blank) => (blank !== undefined ? `<option value="">${esc(blank)}</option>` : "") +
  list.map(o => { const [v, t] = Array.isArray(o) ? o : [o, o]; return `<option value="${esc(v)}" ${String(v) === String(value ?? "") ? "selected" : ""}>${esc(t)}</option>`; }).join("");
/* English names with what to show for them, in alphabetical order. */
const named = (kind, list) => list.map(n => [n, N[kind](n)]).sort((a, b) => a[1].localeCompare(b[1], LANG));
const natureLabel = n => { const [u, d] = ref.natures[n]; return u ? `${N.nt(n)} (+${SHORT[ref.stats.indexOf(u)]} −${SHORT[ref.stats.indexOf(d)]})` : N.nt(n); };
const natureList = () => Object.keys(ref.natures).map(n => [n, natureLabel(n)]).sort((a, b) => a[1].localeCompare(b[1], LANG));
const RAID_ATK = either(["Adamant", "Jolly", "Lonely", "Naughty"].map(N.nt)), RAID_SPA = either(["Modest", "Timid", "Mild", "Rash"].map(N.nt));
const natureOptions = v => options([["raid-atk", tr("Physical raider: {0}", RAID_ATK)], ["raid-spa", tr("Special raider: {0}", RAID_SPA)], ...natureList()], v, tr("Any"));
function strip(ivs, hit, labels) {
  return `<span class="ivs">${ivs.map((v, i) => {
    const t = Array.isArray(v) ? (v[0] === v[1] ? v[0] : `${v[0]}–${v[1]}`) : v ?? "?";
    return `<span class="${hit(v, i) ? "hit" : ""}">${labels ? `<small>${SHORT[i]}</small>` : ""}${t}</span>`; }).join("")}</span>`;
}
const is31 = v => v === 31;
/* Pictures: made from the player's own game file by app/pictures.py. Without them the app still works, just plainer. */
const known = n => species[n] || species[String(n ?? "").replace(/^baby of /, "").split(" that knows")[0].split(" / ")[0]];
const tint = n => { const c = colours[known(n)?.id]; return c ? `--h:${c[0]};--s:${Math.max(12, Math.min(75, c[1]))}` : ""; };
/* The picture with its costume on. Without one (the website has none) it stays the normal picture. */
const inCostume = html => html.replace(/src="(pokemon\/\d+)(-shiny)?\.png"/, (_, n, s = "") => `src="${n}-costume${s}.png" onerror="this.onerror=null;this.src='${n}${s}.png'"`);
const face = (n, size = "", shiny, dressed) => dressed && species[n]?.costume ? inCostume(face(n, size, shiny)) : known(n) ? `<img class="face ${size}" src="pokemon/${known(n).id}${shiny ? "-shiny" : ""}.png" alt="" loading="lazy">` : `<img class="face none ${size}" src="icon.svg" alt="">`;
document.addEventListener("error", e => { if (e.target.matches?.("img.face")) e.target.style.visibility = "hidden"; }, true);
const raidReady = p => p.raid || p.raider === "support" && !p.stock;       // by the rule, or marked by the player
const guarded = p => p.keep || p.gift || p.shiny || p.alpha || p.costume || raidReady(p) || (p.trained && !p.stock);
const material = p => !guarded(p) && (species[p.species]?.breeds || species[p.species]?.target);
const tags = p => [p.shiny && ["gold", STAR + " " + tr("Shiny")], p.alpha && ["alpha", MARK + tr("Alpha")], p.costume && ["", SHIRT(p.species) + " " + esc(costume(p.species))], p.raid && ["item", p.raid === "physical" ? tr("Raid, physical") : tr("Raid, special")], p.support && ["item", tr("Raid support")], p.trained && ["", tr("EV trained")], p.gift && ["", tr("Starter or gift")], p.keep && ["", tr("Keep")], p.stock && ["", tr("OK to breed away")]].filter(Boolean).map(([c, x]) => `<span class="chip ${c}">${x}</span>`).join("");
/* One picture picker for the whole app. items: { key, name, sub, find } */
function choose(title, items, done, note = "") {
  open_(`<div class="stack"><div class="row between"><h2>${esc(title)}</h2><button class="btn" data-close>${tr("Close")}</button></div><input id="find" type="search" placeholder="${tr("Type a name")}" aria-label="${tr("Search")}" style="width:100%" autocomplete="off">${note ? `<p class="small muted">${esc(note)}</p>` : ""}<div class="found"><div class="tiles" id="found"></div><p class="muted small" id="more" style="margin-top:10px"></p></div></div>`, true);
  items.forEach(i => { i.show = N.sp(i.name); });
  const draw = () => { const q = $("#find").value.trim().toLowerCase(), hit = items.filter(i => (i.show + " " + i.name + " " + (i.find || "")).toLowerCase().includes(q)).sort((a, b) => b.show.toLowerCase().startsWith(q) - a.show.toLowerCase().startsWith(q));
    $("#found").innerHTML = hit.slice(0, 120).map(i => `<button class="tile tint" style="${tint(i.name)}" data-k="${esc(i.key)}">${face(i.name, "", i.shiny)}<b>${esc(i.show)}</b><small>${i.sub || ""}</small></button>`).join("");
    $("#more").textContent = !hit.length ? tr("Nothing matches that.") : hit.length > 120 ? tr("{0} more. Keep typing to narrow it down.", count(hit.length - 120)) : "";
    $$("[data-k]", dlg).forEach(b => b.onclick = () => { dlg.close(); done(b.dataset.k); }); };
  $("#find").oninput = draw; $("#find").onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); $("[data-k]", dlg)?.click(); } }; draw(); $("#find").focus();
}

/* ------------------------------------------------------------------ plan */
function accountPicker(sel, id) {
  if (state.accounts.length < 2) return "";
  return `<fieldset><legend>${tr("Use Pokémon from")}</legend><div class="chips" id="${id}">${state.accounts.map(a =>
    `<button type="button" class="pick" data-id="${a.id}" aria-pressed="${!sel.length || sel.includes(a.id)}">${esc(a.name)}</button>`).join("")}</div></fieldset>`;
}
function bindPicker(id, get, set) {
  $$(`#${id} .pick`).forEach(b => b.onclick = () => {
    const all = state.accounts.map(a => a.id), cur = new Set(get().length ? get() : all), n = +b.dataset.id;
    cur.has(n) ? cur.delete(n) : cur.add(n);
    if (!cur.size) return toast(tr("Keep at least one account selected."));
    set(cur.size === all.length ? [] : [...cur]);
    $$(`#${id} .pick`).forEach(x => x.setAttribute("aria-pressed", cur.has(+x.dataset.id)));
  });
}
const PRESETS = [[tr("Physical raider"), tr("30 or 31 in Atk and Speed<br>{0}", RAID_ATK), { atk: 30, spe: 30 }, "raid-atk"], [tr("Special raider"), tr("30 or 31 in SpA and Speed<br>{0}", RAID_SPA), { spa: 30, spe: 30 }, "raid-spa"],
  ...[["Jolly", "atk"], ["Adamant", "atk"], ["Timid", "spa"], ["Modest", "spa"]].map(([n, hit]) => [`${N.nt(n)} 5×31`, hit === "atk" ? tr("31 in all but SpA") : tr("31 in all but Atk"), { hp: 31, def: 31, spd: 31, spe: 31, [hit]: 31 }, n])];
const isPreset = ([, , ivs, n]) => n === goal.nature && ref.stats.every(s => (goal.ivs[s] || 0) === (ivs[s] || 0));
const aimed = () => Object.keys(goal.ivs).length || goal.nature || goal.ability || goal.moves.length;
let moreOpen = false;
/* Eggs hatch as the lowest form, so that's what's shown. Typing an evolution's name finds it too. */
const hatches = n => species[n] ? ref.species.find(s => s.id === species[n].line).name : n;
function families() {
  const own = {}, forms = {}; state.pokemon.forEach(p => { const l = species[p.species]?.line; own[l] = (own[l] || 0) + 1; }); ref.species.forEach(s => (forms[s.line] ??= []).push(s.name));
  return ref.species.filter(s => s.target && s.id === s.line).map(s => ({ key: s.name, name: s.name, find: forms[s.line].flatMap(n => [n, N.sp(n)]).join(" "), sub: own[s.line] ? tr("You own {0}", own[s.line]) : tr("None yet"), n: own[s.line] || 0 })).sort((a, b) => b.n - a.n);
}
const pickFamily = (title, done, shiny) => choose(title, families().map(f => ({ ...f, shiny })), done, tr("Eggs hatch as the lowest form, so search {0} to find {1}. The families you own most of come first.", N.sp("Hydreigon"), N.sp("Deino")));
const topFamilies = shiny => { const top = families().filter(f => f.n).slice(0, 18); return top.length ? `<h3>${tr("Families you own the most of")}</h3><div class="tiles">${top.map(f => `<button class="tile tint" style="${tint(f.name)}" data-t="${esc(f.name)}">${face(f.name, "", shiny)}<b>${esc(N.sp(f.name))}</b><small>${f.sub}</small></button>`).join("")}</div>` : ""; };
function pickTarget() { pickFamily(tr("What do you want to breed?"), setTarget, goal.shiny); }
function setTarget(v) { if (v !== goal.species) Object.assign(goal, { species: v, ability: "", moves: [], gender: "", spare: [] }); lastPlan = null; keep(); go("plan"); scrollTo(0, 0); }
function startView() {
  const team = state.pokemon.filter(p => p.raid).sort((a, b) => b.level - a.level).map(p => p.species).filter((n, i, a) => a.indexOf(n) === i).slice(0, 4);
  $("#main").innerHTML = `<section class="hero start"><div><h2>${state.pokemon.length ? tr("What do you want to breed?") : tr("Add your Pokémon first")}</h2><p>${state.pokemon.length ? tr("Pick a Pokémon and see every step, using the {0} you already own.", count(state.pokemon.length)) : state.imports ? tr("Import them from the game in a few clicks, and every plan uses what you really have.") : tr("Add the ones you want to breed with, and every plan uses what you really have.")}</p><button class="btn" id="start">${state.pokemon.length ? tr("Choose a Pokémon") : tr("Add Pokémon")}</button></div><div class="art team">${team.map(n => face(n)).join("")}</div></section>
   ${topFamilies()}`;
  $("#start").onclick = () => state.pokemon.length ? pickTarget() : go("box");
  $$("[data-t]").forEach(b => b.onclick = () => setTarget(b.dataset.t));
}
function planView() {
  const s = species[hatches(goal.species)];
  if (s && s.name !== goal.species) Object.assign(goal, { species: s.name, moves: goal.moves.filter(m => s.natural.includes(m) || s.egg.includes(m)), ability: [...s.abilities, s.hidden].includes(goal.ability) ? goal.ability : "" });
  goal.accounts = goal.accounts.filter(id => state.accounts.some(a => a.id === id));
  if (!s) return startView();
  if (!s.costume) goal.costume = false;
  const mine = state.pokemon.filter(p => species[p.species]?.line === s.line && (p.alpha || !goal.alpha) && (p.shiny || !goal.shiny)), free = mine.map(p => goal.costume ? { ...p, costume: false } : p).filter(p => !p.costume && ( goal.shiny ? !p.keep && !p.gift && (!p.alpha || goal.alpha || goal.use_alpha) && (goal.use_raid || !(raidReady(p) || p.trained && !p.stock)) : goal.alpha ? !p.keep && !p.gift && !p.shiny && !(raidReady(p) || p.trained && !p.stock) : material(p))).length;
  $("#main").innerHTML = `<section class="hero tint" style="${tint(s.name)}"><div><h2>${badge()}${esc(N.sp(s.name))}</h2><p>${mine.length ? (goal.shiny ? goal.alpha ? tr("Shiny Alphas you own in this family: {0}.", mine.length) : tr("Shinies you own in this family: {0}.", mine.length) : goal.alpha ? tr("Alphas you own in this family: {0}.", mine.length) : tr("You own {0} in this family.", mine.length)) + " " + (free ? tr("{0} can be used for breeding.", free) : tr("All of them are protected.")) : goal.shiny ? tr("You don't own a shiny of this family yet.") : goal.alpha ? tr("You don't own an Alpha of this family yet.") : tr("You don't own any of this family yet.")}</p><button class="btn" id="change">${tr("Choose another Pokémon")}</button>
     <div class="presets">${PRESETS.map((p, i) => `<button class="preset" data-p="${i}" aria-pressed="${isPreset(p)}">${p[0]}<small>${p[1]}</small></button>`).join("")}<button class="preset" id="g-make" aria-pressed="${!!goal.alpha}">${MARK} ${tr("Alpha")}<small>${tr("Uses only Alphas as parents")}</small></button><button class="preset" id="g-shiny" aria-pressed="${!!goal.shiny}">${STAR} ${tr("Shiny")}<small>${tr("Uses only shinies as parents")}</small></button>${s.costume ? `<button class="preset" id="g-costume" aria-pressed="${!!goal.costume}">${SHIRT(s.name)} ${esc(costume(s.name))}<small>${tr("Keeps it on through every step")}</small></button>` : ""}</div></div><div class="art">${face(s.name, "", goal.shiny, goal.costume)}</div></section>
  <div class="split"><form id="goal"><details class="tune" ${innerWidth > 860 ? "open" : ""}><summary>${tr("Fine-tune your goal")}</summary><div class="stack" style="margin-top:14px">
    <fieldset><legend>${tr("Lowest IVs you'd accept")}</legend><div class="six">${ref.stats.map((k, i) => `<label>${SHORT[i]}<input data-iv="${k}" inputmode="numeric" maxlength="2" placeholder="${tr("any")}" value="${goal.ivs[k] ?? ""}"></label>`).join("")}</div></fieldset>
    <label>${tr("Nature")}<select id="g-nature">${natureOptions(goal.nature)}</select></label>
    <fieldset><legend>${tr("Moves")}</legend>${goal.moves.length ? `<div class="chips" style="margin-bottom:7px">${goal.moves.map(m => `<button type="button" class="pick" aria-pressed="true" data-drop="${esc(m)}" aria-label="${esc(tr("Remove {0}", N.mv(m)))}">${esc(N.mv(m))} ×</button>`).join("")}</div>` : ""}
      ${goal.moves.length < 4 ? `<select id="g-move" aria-label="${tr("Add a move")}" style="width:100%"><option value="">${tr("Add a move…")}</option><optgroup label="${tr("Egg moves (need breeding)")}">${options(named("mv", s.egg.filter(m => !s.natural.includes(m) && !goal.moves.includes(m))))}</optgroup><optgroup label="${tr("Learned by level or TM")}">${options(named("mv", s.natural.filter(m => !goal.moves.includes(m))))}</optgroup></select>` : ""}</fieldset>
    ${ref.raid[goal.nature] ? `<p class="small muted">${tr("Uses whichever of these is cheapest: {0}.", ref.raid[goal.nature].map(N.nt).join(", "))}</p>` : ""}
    <label>${tr("Ability")}<select id="g-ability">${options([...s.abilities.map(a => [a, N.ab(a)]), ...(s.hidden ? [[s.hidden, tr("{0} (hidden)", N.ab(s.hidden))]] : [])], goal.ability, tr("Any"))}</select></label>
    <details id="more-o" ${moreOpen ? "open" : ""}><summary>${tr("More options")}</summary><div class="stack" style="margin-top:12px">
    ${s.male !== null && s.male > 0 && s.male < 1 ? `<label>${tr("Gender")}<select id="g-gender">${options([["F", tr("Female")], ["M", tr("Male")]], goal.gender, tr("Any"))}</select></label>` : ""}
    ${accountPicker(goal.accounts, "g-acc")}
    <div><label class="check"><input type="checkbox" id="g-raid" ${goal.use_raid ? "checked" : ""}>${tr("Allow using up my raid and EV-trained Pokémon")}</label>
    ${goal.alpha ? "" : `<label class="check"><input type="checkbox" id="g-alpha" ${goal.use_alpha ? "checked" : ""}>${tr("Allow using up my Alphas")}</label>`}</div>
    <fieldset><legend>${tr("What you pay for items")}</legend><div class="grid2"><label>${tr("Power item")}<input id="p-power" inputmode="numeric" value="${state.prices.power_item}"></label><label>${tr("Everstone")}<input id="p-ever" inputmode="numeric" value="${state.prices.everstone}"></label></div></fieldset></div></details>
    <button type="button" class="btn link" id="clear" style="padding-left:0">${tr("Clear goal")}</button></div></details>
  </form><section id="answer" aria-live="polite"></section></div>`;
  const f = $("#goal"), changed = () => { keep(); lastPlan = null; $$("[data-p]").forEach((b, i) => b.setAttribute("aria-pressed", isPreset(PRESETS[i]))); clearTimeout(changed.t); changed.t = setTimeout(runPlan, 450); };
  $("#change").onclick = pickTarget; f.onsubmit = e => { e.preventDefault(); runPlan(); };
  $("#more-o").ontoggle = e => { moreOpen = e.target.open; };
  $$("[data-p]").forEach(b => b.onclick = () => { const [, , ivs, nature] = PRESETS[+b.dataset.p]; goal.ivs = { ...ivs }; goal.nature = nature; keep(); lastPlan = null; planView(); });
  $("#g-make").onclick = () => { goal.alpha = !goal.alpha; keep(); lastPlan = null; planView(); };
  $("#g-shiny").onclick = () => { goal.shiny = !goal.shiny; keep(); lastPlan = null; planView(); };
  if ($("#g-costume")) $("#g-costume").onclick = () => { goal.costume = !goal.costume; keep(); lastPlan = null; planView(); };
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
const badge = () => (goal.shiny ? STAR + ` ${tr("Shiny")} ` : "") + (goal.alpha ? MARK + ` ${tr("Alpha")} ` : "");
const keep = () => remember({ goal });
const findName = v => N.back("species", v, Object.keys(species)) || "";
let planTurn = 0;
async function runPlan() {
  const box = $("#answer"), turn = ++planTurn; if (!box) return;
  if (!aimed()) { box.innerHTML = `<h3>${tr("Pick a goal above")}</h3><p class="muted">${tr("Press one of the buttons for a ready-made goal, or set your own on the left. The plan appears here by itself.")}</p>`; return; }
  box.innerHTML = `<p class="muted">${tr("Working out the best plan…")}</p>`;
  const current = () => turn === planTurn && tab === "plan" && $("#answer");
  try { const p = await api("plan", goal); if (current()) { lastPlan = p; showPlan(p); } }
  catch (e) { if (current()) { lastPlan = null; $("#answer").innerHTML = `<p class="error">${esc(e.message)}</p>`; } }
}
function hitFor(node) { return (v, i) => { const lo = Array.isArray(v) ? v[0] : v, m = goal.ivs[ref.stats[i]]; return m && lo >= m; }; }
const base = n => known(n.species)?.name;
function monCard(n, item) {
  const where = n.how === "own" ? tr("Yours, on {0}", esc(account(n.account_id))) : n.how === "buy" ? `<b style="color:var(--bad)">${tr("You need to get this")}</b>` : tr("Baby from step {0}", n.step);
  const traits = [n.nature && `<span class="chip">${esc(N.nt(n.nature))}</span>`, n.hidden && `<span class="chip">${GEM} ${tr("Hidden Ability")}</span>`, n.costume && `<span class="chip">${SHIRT(base(n))} ${esc(costume(base(n)))}</span>`, ...n.moves.map(m => `<span class="chip">${esc(N.mv(m))}</span>`), item && `<span class="chip item">${tr("Holds {0}", esc(N.it(item)))}</span>`].filter(Boolean).join("");
  return `<div class="mon ${n.how}"><div class="who">${face(n.species, "", goal.shiny, n.costume)}<div><div class="title">${(n.how === "own" ? state.pokemon.find(p => p.id === n.id)?.alpha : goal.alpha) ? MARK + " " : ""}${goal.shiny ? STAR + " " : ""}${esc(N.sp(n.species))} ${/[♂♀]$/.test(n.species) ? "" : sex(n.gender)}</div><div class="small muted">${where}</div></div></div>
    <div>${strip(n.range, hitFor(n), true)}</div>${traits ? `<div class="chips">${traits}</div>` : ""}
    ${n.evolve ? `<div class="small">${tr("Evolve it first, babies can't breed.")}${n.grow ? ` ${esc(msg(n.grow))}.` : ""}</div>` : ""}${n.teach.length ? `<div class="small">${tr("Make sure it knows {0} first.", esc(n.teach.map(N.mv).join(", ")))}</div>` : ""}</div>`;
}
function stepsOf(tree) { const out = []; (function walk(n) { if (n.how !== "breed") return; walk(n.main); walk(n.partner); out.push(n); })(tree); return out.sort((a, b) => a.step - b.step); }
function planBody(p) {
  const steps = stepsOf(p.tree);
  if (!steps.length && p.tree.how === "own") return monCard(p.tree);
  return (p.trades.length ? `<div class="panel"><h3>${tr("First, bring these to {0}", esc(account(p.home)))}</h3>${[[true, tr("Through the shared Account Box, no trade needed")], [false, tr("By trading")]].map(([box, t]) => { const l = p.trades.filter(x => !!x.box === box); return l.length ? `<p class="small" style="margin:8px 0 6px"><b>${t}</b></p><div class="chips">${l.map(x => `<span class="chip">${tr("{0} from {1}", esc(N.sp(x.species)), esc(account(x.from)))}</span>`).join("")}</div>` : ""; }).join("")}</div>` : "") +
    `<ol class="steps" style="margin-top:26px">${steps.map((n, i) => { const last = i === steps.length - 1, ready = n.main.how === "own" && n.partner.how === "own";
      return `<li class="step"><h3>${steps.length === 1 ? tr("Breed these two") : tr("Step {0} of {1}", n.step, steps.length)}</h3><div class="pairing">${monCard(n.main, n.items[0])}<i>+</i>${monCard(n.partner, n.items[1])}</div>
      <div class="result tint" style="${tint(n.species)}">${face(n.species, "s", goal.shiny, n.costume)}<span>${(last ? tr("Your new") : tr("Gives a"))} <b>${esc(N.sp(n.species))}</b> ${sex(n.gender)}</span>${strip(n.range, hitFor(n), true)}
      ${n.nature ? `<span class="chip">${esc(N.nt(n.nature))}</span>` : ""}${n.moves.map(m => `<span class="chip">${esc(N.mv(m))}</span>`).join("")}${n.hidden ? `<span class="chip item">${GEM} ${tr("Hidden Ability")}</span>` : ""}${n.costume ? `<span class="chip">${SHIRT(base(n))} ${esc(costume(base(n)))}</span>` : ""}
      ${n.fee ? `<span class="small">${n.gender === "F" ? tr("Pay {0} for a female", money(n.fee)) : tr("Pay {0} for a male", money(n.fee))}</span>` : ""}
      ${ready ? `<button class="btn" data-bred="${n.step}">${tr("I bred this")}</button>` : ""}</div></li>`; }).join("")}</ol>`;
}
const breeds = n => trn(n, "{0} breed", "{0} breeds");
function showPlan(p) {
  const box = $("#answer"), own = p.tree.how === "own", need = p.buys.length;
  const price = k => k === "Everstone" ? state.prices.everstone : state.prices.power_item;
  const head = own ? tr("You already have one") : need ? trn(need, "Not yet. You're missing {0} Pokémon.", "Not yet. You're missing {0} Pokémon.") : tr("You can breed this now");
  const cost = own ? tr("This Pokémon already meets everything you asked for.") : (p.items.Everstone && !state.prices.everstone ? tr("{0}, about {1} in items and gender fees, plus Everstones.", breeds(p.breeds), money(p.cost)) : tr("{0}, about {1} in items and gender fees.", breeds(p.breeds), money(p.cost))) + (p.uses.length ? " " + tr("Uses up {0} of your Pokémon.", p.uses.length) : "");
  const buy = {}; p.buys.forEach(b => { const t = [`${N.sp(b.species)}${b.gender === "M" ? " ♂" : b.gender === "F" ? " ♀" : ""}`, ...b.stats.map(s => `${goal.ivs[s] < 31 ? goal.ivs[s] + "+" : 31} ${SHORT[ref.stats.indexOf(s)]}`), b.nature && tr("{0} nature", N.nt(b.nature)), b.moves.length && !/knows/.test(b.species) && tr("knowing {0}", both(b.moves.map(N.mv))), b.hidden && tr("with its hidden ability"), b.costume && tr("wearing its costume")].filter(Boolean).join(", "); (buy[t] ??= { n: 0, of: b.species, worn: b.costume }).n++; });
  const skipped = Object.entries(p.skipped).map(([k, n]) => `${n} ${msg(k)}`).join(", ");
  const mine = p.already && state.pokemon.find(x => x.id === p.already.id);
  const needs = [...Object.entries(buy).map(([x, { n, of, worn }]) => `<li class="get"><span class="q">${n} ×</span>${face(of, "s", goal.shiny, worn)}<span><b>${badge()}${esc(x)}</b><br><span class="muted small">${n === 1 ? tr("Buy, catch or trade for it") : tr("Buy, catch or trade for them")}</span></span></li>`),
    ...Object.entries(p.items).map(([k, n]) => `<li><span class="q">${n} ×</span><span>${esc(N.it(k))} ${price(k) ? `<span class="muted small">${money(n * price(k))}</span>` : ""}${k === "Everstone" ? ` <button class="btn link" data-price>${tr("Change price")}</button>` : ""}</span></li>`),
    ...(p.fees ? [`<li><span class="q">$</span><span>${tr("Gender fees")} <span class="muted small">${money(p.fees)}</span></span></li>`] : [])];
  box.innerHTML = `<div class="stack">${mine ? `<div class="banner have tint" style="${tint(mine.species)}">${face(mine.species, "l", mine.shiny, mine.costume)}<div><h2>${tr("You already have one")}</h2><div>${tr("{0}, on {1}. It's kept out of breeding ({2}).", `${esc(N.sp(mine.species))} ${sex(mine.gender)}, ${esc(N.nt(mine.nature))}`, esc(account(mine.account_id)), esc(msg(p.already.why)))}</div><div style="margin-top:8px">${strip(mine.ivs, is31, true)}</div></div></div>` : ""}<div class="banner ${need ? "need" : ""}"><h2>${mine ? (own ? tr("This one can be bred too") : tr("To breed another:") + " " + head) : head}</h2><div>${cost}</div>${p.gap === 0 ? `<div>${tr("<b>No cheaper plan exists with what you own.</b>")}</div>` : p.gap ? `<div>${tr("At most {0}% above the cheapest plan possible.", p.gap)}</div>` : ""}</div>
    ${needs.length ? `<div class="panel"><h3>${tr("What you need")}</h3>${need ? "" : `<p class="small muted">${tr("You own every Pokémon for this. You only need:")}</p>`}<ul class="needs">${needs.join("")}</ul></div>` : ""}
    ${p.later.length ? `<div class="panel"><h3>${tr("Teach after hatching")}</h3><div class="chips">${p.later.map(l => `<span class="chip">${esc(N.mv(l.move))} · ${esc(msg(l.how))}</span>`).join("")}</div></div>` : ""}
    ${p.notes.map(n => `<p class="small">${esc(msg(n))}</p>`).join("")}
    ${planBody(p)}
    ${p.partial ? `<details class="panel"><summary><b>${tr("Closest you can get with only what you own")}</b>: ${esc([p.partial.stats.map(s => SHORT[ref.stats.indexOf(s)]).join(", "), p.partial.nature && N.nt(p.partial.nature), ...p.partial.moves.map(N.mv), p.partial.hidden && tr("Hidden Ability"), p.partial.costume && costume(known(p.partial.tree.species)?.name)].filter(Boolean).join(" · "))} (${p.partial.breeds ? breeds(p.partial.breeds) : tr("already yours")})</summary><div class="stack" style="margin-top:12px" id="partial">${planBody(p.partial)}</div></details>` : ""}
    <p class="small muted">${tr("Ranges show the lowest and highest IV the baby can have. Gold meets your goal every time.")}${skipped ? ` ${tr("Left out: {0}.", esc(skipped))}` : ""}</p></div>`;
  $$("[data-price]", box).forEach(b => b.onclick = () => { open_(`<form class="stack"><h2>${tr("What do you pay for an Everstone?")}</h2><p>${tr("They're used up when you breed. $5,000 is a rough market price, so enter what you really pay.")}</p><label>${tr("Price of one")}<input id="ev" inputmode="numeric" value="${state.prices.everstone}"></label><div class="row"><button type="button" class="btn" data-close>${tr("Cancel")}</button><button class="btn go">${tr("Save and plan again")}</button></div></form>`);
    $("form", dlg).onsubmit = async e => { e.preventDefault(); try { state = await api("settings", { everstone: parseInt($("#ev").value.replace(/\D/g, "")) || 0 }); dlg.close(); lastPlan = null; planView(); } catch (x) { toast(x.message); } }; });
  $$("[data-bred]", box).forEach(b => b.onclick = () => bred(b.closest("#partial") ? p.partial : p, +b.dataset.bred));
}
function bred(p, step) {
  const n = stepsOf(p.tree).find(s => s.step === step);
  const base = n.species, s = species[base];
  form({ species: base, gender: n.gender === "A" ? null : n.gender, nature: n.nature, moves: n.moves.slice(0, 4), hidden: false, level: 1, alpha: goal.alpha, shiny: goal.shiny, costume: !!n.costume, stock: step < p.breeds,
    ivs: n.range.map(([a, b]) => a === b ? a : null), account_id: p.home, ability: s && s.abilities.length === 1 && !n.hidden ? s.abilities[0] : null }, {
    title: tr("Save your new {0}", N.sp(base)), intro: tr("Enter what actually hatched. {0} and {1} will be removed from your list, because the daycare keeps them.", N.sp(n.main.species), N.sp(n.partner.species)),
    consumes: [n.main.id, n.partner.id], done: () => { lastPlan = null; planView(); } });
}

/* ----------------------------------------------------------------- sweep */
let sweepTurn = 0;
const ROLES = [["", tr("Everything"), tr("Any nature")], ["Jolly", tr("Physical, {0}", N.nt("Jolly")), tr("31 in all but SpA")], ["Adamant", tr("Physical, {0}", N.nt("Adamant")), tr("31 in all but SpA")],
  ["Timid", tr("Special, {0}", N.nt("Timid")), tr("31 in all but Atk")], ["Modest", tr("Special, {0}", N.nt("Modest")), tr("31 in all but Atk")],
  ["raid-atk", tr("Physical raiders"), tr("30 or 31 in Atk and Speed<br>{0}", RAID_ATK)], ["raid-spa", tr("Special raiders"), tr("30 or 31 in SpA and Speed<br>{0}", RAID_SPA)]];
/* Every family with a costume, the ones you own first. */
function costumeFamilies() {
  const own = {}; state.pokemon.forEach(p => { const l = species[p.species]?.line; if (p.costume && (p.shiny || !sweepShiny)) own[l] = (own[l] || 0) + 1; });
  const list = ref.species.filter(s => s.costume && s.target && s.id === s.line).sort((a, b) => (own[b.line] || 0) - (own[a.line] || 0));
  return `<div><h3>${tr("Pokémon with a costume")}</h3><div class="tiles">${list.map(s => `<button class="tile tint" style="${tint(s.name)}" data-c="${esc(s.name)}">${face(s.name, "", sweepShiny, true)}<b>${esc(N.sp(s.name))}</b><small>${esc(costume(s.name))}<br>${own[s.line] ? tr("You own {0}", own[s.line]) : tr("None yet")}</small></button>`).join("")}</div><p class="muted small" style="margin:10px 0 8px">${tr("Is one of yours missing? Import your newest export, so the app knows which ones wear a costume.")}</p></div>`;
}
async function sweepView() {
  const here = tab, alpha = here === "alpha", dressed = here === "costume", gold = dressed && sweepShiny, turn = ++sweepTurn, role = sweepRole, isRaid = role.startsWith("raid"), least = isRaid ? 30 : sweepMin;
  $("#main").innerHTML = `<div class="row between" style="margin-bottom:18px;align-items:end"><div><h2>${alpha ? MARK + " " + tr("What Alphas can I breed?") : dressed ? `<svg class="costume-mark" aria-hidden="true"><use href="#costume-mark"/></svg> ` + tr("What can I breed with its costume on?") : tr("What can I breed?")}</h2><p class="muted" style="margin:0">${alpha ? tr("Both parents have to be Alphas, so these use up only Alphas.") + " " : dressed ? tr("One parent in every step wears the costume, so the baby keeps it.") + " " : ""}${isRaid ? tr("Raid Pokémon you can make from what you own. Each card is the cheapest way found.") : role ? tr("The best attackers you can make from what you own. Speed and the attack they use are always included. Each card is the cheapest way found.") : tr("The most 31s each family can reach with Pokémon you own, the cheapest way found.")} ${tr("Press one to see how.")}</p></div>
    <div class="row">${isRaid ? "" : `<label>${tr("Lowest IV you'd accept")}<select id="s-min">${options([[31, tr("31 only")], [30, tr("30 or 31")], [28, tr("28 to 31")], [25, tr("25 to 31")]], sweepMin)}</select></label>`}<label>${tr("Show first")}<select id="s-sort">${options([["cost", tr("Cheapest")], ["power", tr("Strongest attackers")], ["steps", tr("Fewest breeds")]], sweepSort)}</select></label></div></div>
    <div class="stack">${dressed ? `<div class="presets" style="margin-top:0"><button class="preset" id="s-shiny" aria-pressed="${gold}">${STAR} ${tr("Shiny")}<small>${tr("Uses only shinies as parents")}</small></button></div>${costumeFamilies()}` : ""}<div class="presets roles" role="group" aria-label="${tr("What to show")}">${ROLES.map(([v, name, what]) => `<button class="preset" data-role="${v}" aria-pressed="${v === role}">${name}<small>${sweepMin < 31 ? what.replace("31", sweepMin + "+") : what}</small></button>`).join("")}</div>${accountPicker(goal.accounts, "s-acc")}<input id="s-q" type="search" placeholder="${tr("Find a Pokémon")}" aria-label="${tr("Find a Pokémon")}" style="width:min(320px,100%)"><div id="rows"><p class="muted">${tr("Comparing thousands of combinations. This takes about 10 seconds the first time.")}</p></div></div>`;
  $$("[data-role]").forEach(b => b.onclick = () => { sweepRole = b.dataset.role; remember({ role: sweepRole }); sweepView(); $(`[data-role="${sweepRole}"]`).focus(); });
  if (!isRaid) $("#s-min").onchange = e => { sweepMin = +e.target.value; sweepView(); };
  if (dressed) $("#s-shiny").onclick = () => { sweepShiny = !sweepShiny; sweepView(); $("#s-shiny").focus(); };
  bindPicker("s-acc", () => goal.accounts, v => { goal.accounts = v; keep(); sweepView(); });
  $$("[data-c]").forEach(b => b.onclick = () => { Object.assign(goal, { costume: true, alpha: false, shiny: gold }); setTarget(b.dataset.c); });
  if (dressed && !state.pokemon.some(p => p.costume && (p.shiny || !gold))) { $("#rows").innerHTML = `<h3>${tr("Nothing to breed yet")}</h3><p class="muted">${gold ? tr("You need one shiny with a costume first. Press one above to see what it would take.") : tr("You need one Pokémon with a costume first. Press one above to see what it would take.")}</p>`; return; }
  try {
    const { rows, replaced } = await api("sweep", { alpha, costume: dressed, shiny: gold, role, minimum: sweepMin, accounts: goal.accounts, use_alpha: goal.use_alpha, use_raid: goal.use_raid });
    if (tab !== here || turn !== sweepTurn) return;
    // Another window asked for something else and took over: let that finish, then ask again.
    if (replaced) { setTimeout(() => { if (tab === here && turn === sweepTurn) sweepView(); }, 11000); return; }
    const list = rows.filter(r => r.count);
    const card = r => `<button class="card" data-i="${list.indexOf(r)}"><span class="top tint" style="${tint(r.line)}"><span><span class="title">${alpha ? `${MARK} ${tr("Alpha")} ` : dressed ? (gold ? STAR + " " : "") + SHIRT(r.line) + " " : ""}${esc(N.sp(r.line))}</span>${r.final !== r.line ? `<br><span class="small">${tr("evolves into {0}", esc(either([r.final, ...(r.also || [])].map(N.sp))))}</span>` : ""}</span>${face(r.line, "", gold, dressed)}</span>
      <span class="body"><span><b class="big">${isRaid ? tr("Raid ready") : `${r.count}×${least}${least < 31 ? "+" : ""}`}</b> · ${money(r.cost)} · ${breeds(r.steps)}${r.nature ? ` <span class="chip">${esc(N.nt(r.nature))}</span>` : ""}</span>${strip(ref.stats.map(s => r.stats.includes(s) ? (least < 31 ? least + "+" : least) : tr("any")), (v, i) => r.stats.includes(ref.stats[i]), true)}<span class="small muted">${isRaid ? (r.ready ? tr("You already own {0}", r.ready) : r.fast ? tr("You own {0} with a Speed nature", r.fast) : tr("You don't own one yet")) : tr("Best you own now: {0} of {1}", r.have, role ? 5 : 6)}</span></span></button>`;
    const orders = { cost: r => [-r.count, r.cost, r.steps, -r.power], power: r => [-r.power, r.cost], steps: r => [-r.count, r.steps, r.cost] };
    const sort = () => { const key = orders[sweepSort] || orders.cost; list.sort((a, b) => { const x = key(a), y = key(b); for (let i = 0; i < x.length; i++) if (x[i] !== y[i]) return x[i] - y[i]; return N.sp(a.line).localeCompare(N.sp(b.line), LANG); }); };
    const draw = () => { const q = $("#s-q").value.trim().toLowerCase(), fit = list.filter(r => [r.line, r.final, ...(r.also || [])].flatMap(n => [n, N.sp(n)]).join(" ").toLowerCase().includes(q)), up = fit.filter(r => r.count > r.have), same = fit.filter(r => r.count <= r.have);
      $("#rows").innerHTML = !list.length ? `<h3>${tr("Nothing to breed yet")}</h3><p class="muted">${alpha ? tr("Add more Alphas, or accept slightly lower IVs above.") : tr("Add more Pokémon, or accept slightly lower IVs above.")}</p>` : !fit.length ? `<p class="muted">${tr("No family matches that.")}</p>` : `<div class="cards">${up.map(card).join("")}</div>${same.length ? `<details style="margin-top:20px" ${up.length ? "" : "open"}><summary>${isRaid ? trn(same.length, "{0} family where you already own a raider", "{0} families where you already own a raider") : trn(same.length, "{0} family where you already own one as good", "{0} families where you already own one as good")}</summary><div class="cards" style="margin-top:12px">${same.map(card).join("")}</div></details>` : ""}`;
      $$("[data-i]").forEach(b => b.onclick = () => { const r = list[+b.dataset.i]; Object.assign(goal, { alpha, costume: dressed, shiny: gold, species: r.line, ivs: Object.fromEntries(r.stats.map(s => [s, least])), nature: role, ability: "", moves: [], gender: "" }); keep(); lastPlan = null; go("plan"); scrollTo(0, 0); }); };
    $("#s-q").oninput = draw; $("#s-sort").onchange = e => { sweepSort = e.target.value; remember({ sort: sweepSort }); sort(); draw(); }; sort(); draw();
  } catch (e) { if (tab === here && turn === sweepTurn) $("#rows").innerHTML = `<p class="error">${esc(e.message)}</p>`; }
}

/* ----------------------------------------------------------------- shiny */
const SHINY_WANT = [[tr("All six IVs"), ["hp", "atk", "def", "spa", "spd", "spe"]], [tr("Physical attacker"), ["hp", "atk", "def", "spd", "spe"]], [tr("Special attacker"), ["hp", "def", "spa", "spd", "spe"]], [tr("Physical raider"), ["atk", "spe"]], [tr("Special raider"), ["spa", "spe"]]];
const BALL = 200;        // every egg is given to you in a Poké Ball
const shinyGoal = { want: SHINY_WANT[0][1], nature: "", costume: false, show: 40 }, hunt = Object.assign({ mode: "hunt", species: "", goal: 1000, partner: 5000, incubators: 5, donator: false, charm: 0, done: {} }, saved.hunt);
if (![0, 5, 10, 15, 20].includes(hunt.charm)) hunt.charm = hunt.charm === true ? 10 : 0;
let shinyTurn = 0;
const shinyTop = on => `<div class="switch" role="group" aria-label="${tr("What do you want to do?")}"><button data-mode="hunt" aria-pressed="${on === "hunt"}">${tr("Hunt a new shiny")}<small>${tr("From normal parents and Dittos")}</small></button><button data-mode="pairs" aria-pressed="${on === "pairs"}">${tr("Breed my shinies")}<small>${tr("Shiny with shiny, always shiny")}</small></button></div>`;
const bindTop = () => $$("[data-mode]").forEach(b => b.onclick = () => { hunt.mode = b.dataset.mode; remember({ hunt }); shinyView(); });
const whole = v => Math.min(9999999, parseInt(String(v).replace(/\D/g, "")) || 0);
/* Breeding normal Pokemon over and over until one egg is shiny. */
async function huntView() {
  const turn = ++shinyTurn, name = hunt.species;
  $("#main").innerHTML = `${shinyTop("hunt")}<div id="rows"></div>`; bindTop();
  if (!name) {
    $("#rows").innerHTML = `<section class="hero start"><div><h2>${tr("Which shiny do you want?")}</h2><p>${tr("Pick one and see how many eggs your boxes can make, which pairs to breed and what to stock up on.")}</p><button class="btn go" id="h-pick">${tr("Choose a Pokémon")}</button></div></section>
     ${topFamilies(true)}`;
    $("#h-pick").onclick = pickHunt; $$("[data-t]").forEach(b => b.onclick = () => setHunt(b.dataset.t)); return;
  }
  $("#rows").innerHTML = `<p class="muted">${tr("Matching your Pokémon…")}</p>`;
  let r; try { r = await api("hunt", { species: name, accounts: goal.accounts }); } catch (e) { if (tab === "shiny" && turn === shinyTurn) { $("#rows").innerHTML = `<p class="error">${esc(e.message)}</p><button class="btn" id="h-pick">${tr("Choose another")}</button>`; $("#h-pick").onclick = pickHunt; } return; }
  if (tab !== "shiny" || turn !== shinyTurn) return;
  const by = Object.fromEntries(state.pokemon.map(p => [p.id, p]));
  const girls = r.male === null ? 0 : 1 - r.male;
  const groups = {}; r.first.forEach(([a, b]) => { const k = [by[a].species, by[a].gender, by[b].species, by[b].gender].join("|"); (groups[k] ??= []).push([a, b]); });
  const left = Object.entries(r.left).map(([k, n]) => `${n} ${msg(k)}`).join(", "), mates = r.groups.length && r.male !== null ? either(r.groups.map(N.eg)) : "", baby = esc(N.sp(r.baby));
  $("#rows").innerHTML = `<section class="hero tint" style="${tint(r.baby)}"><div><h2>${STAR} ${tr("Shiny {0}", baby)}</h2><p>${r.eggs ? trn(r.eggs, "Your boxes can make about <b>{0} egg</b>.", "Your boxes can make about <b>{0} eggs</b>.") : r.family ? tr("You need partners for your {0} family.", baby) : tr("You need a {0} to start.", baby)}</p><button class="btn" id="h-pick">${tr("Choose another")}</button></div><div class="art">${face(r.baby, "", true)}</div></section>
   <div class="stack" style="margin-top:22px">${accountPicker(goal.accounts, "sh-acc")}
   <div class="stats"><div class="stat"><b>${count(r.family)}</b><span>${tr("{0} family", baby)}${r.family && r.male > 0 && r.male < 1 ? `<br><small>${tr("{0} female, {1} male", r.females, r.family - r.females)}</small>` : ""}</span></div><div class="stat"><b>${count(r.ditto)}</b><span>${esc(N.sp("Ditto"))}</span></div>${mates ? `<div class="stat"><b>${count(r.males)}</b><span>${tr("Other males that fit")}<br><small>${tr("{0} egg group", esc(mates))}</small></span></div>` : ""}<div class="stat"><b>${count(r.first.length)}</b><span>${tr("Pairs you can breed at once")}</span></div></div>
   <section class="panel"><h3>${tr("Eggs so far")}</h3><div class="row counter"><button class="btn" data-add="-1" aria-label="${tr("Take one off")}">−1</button><input id="h-done" inputmode="numeric" aria-label="${tr("Eggs so far")}" value="${hunt.done[r.baby] || 0}"><button class="btn go" data-add="1">+1</button><button class="btn" data-add="10">+10</button><button class="btn" data-add="${Math.max(1, r.first.length)}" ${r.first.length > 10 ? "" : "hidden"}>${tr("+{0} (one round)", r.first.length)}</button></div><div id="h-so" role="status"></div></section>
   <section class="panel"><h3>${tr("Plan your hunt")}</h3><div class="grid3"><label>${tr("Eggs you want to make")}<input id="h-goal" inputmode="numeric" value="${hunt.goal}"></label><label>${tr("Price of one Ditto")}<input id="h-partner" inputmode="numeric" value="${hunt.partner}"></label><label>${tr("Incubators you have")}<select id="h-incubators">${options([...Array(15).keys()].map(n => n + 1), hunt.incubators)}</select></label></div>
    <div class="row" style="gap:10px 18px;margin-top:14px"><label class="check"><input type="checkbox" id="h-donator" ${hunt.donator ? "checked" : ""}>${tr("Donator")}</label><label class="row">${tr("Shiny Charm")}<select id="h-charm" style="width:auto;margin:0">${options([[0, tr("None")], [5, tr("A friend's, by link (+5%)")], [10, tr("Mine, +10%")], [15, tr("Mine, +15%")], [20, tr("Mine, +20%")]], +hunt.charm)}</select></label></div><div id="h-out" role="status"></div></section>
   <section><h3>${r.first.length ? trn(r.first.length, "Start with this pair", "Start with these {0} pairs") : tr("What to get")}</h3>
    ${Object.entries(groups).sort((a, b) => b[1].length - a[1].length).map(([k, l]) => { const [a, g, b, h] = k.split("|"); return `<details class="batch"><summary>${face(a, "s")}<b>${esc(N.sp(a))}</b> ${sex(g)} <span class="muted">+</span> ${face(b, "s")}<b>${esc(N.sp(b))}</b> ${sex(h)} <span class="q">× ${l.length}</span></summary><ul>${l.slice(0, 60).map(x => `<li>${x.map(id => `${esc(N.sp(by[id].species))} ${by[id].ivs.map(v => v ?? "?").join("/")}, ${tr("Lv {0}", by[id].level ?? "?")} <span class="muted">(${esc(account(by[id].account_id))})</span>`).join(" + ")}</li>`).join("")}${l.length > 60 ? `<li class="muted">${tr("and {0} more", l.length - 60)}</li>` : ""}</ul></details>`; }).join("")}
    <ul class="tips">${r.why_not === "evolve" ? `<li>${tr("The egg is a {0}, a baby that can't breed until it evolves. So each egg needs a new parent.", baby)}</li>` : `<li>${tr("<b>Breed the baby again.</b> Each one takes its parent's place, so you only run out of partners. One {0} and 100 Dittos make 100 eggs.", baby)}</li>`}
     ${mates && r.male > 0 ? `<li>${tr("<b>Save your Dittos.</b> When a female hatches, use one of your males in the {0} egg group. Use a Ditto when a male hatches.", esc(mates))}</li>` : ""}
     ${r.twin ? `<li>${tr("<b>{0} or {1}?</b> The gender decides. Left to chance, about half the eggs are {1}. Choosing costs about {2} an egg.", baby, esc(N.sp(r.twin)), money(5000))}</li>` : ""}
     ${r.gender_fee && !r.twin ? `<li>${tr("<b>Don't pay to pick a gender.</b> It costs up to {0} an egg and doesn't help you get a shiny.", money(r.gender_fee))}</li>` : ""}
     <li>${tr("<b>Shiny Charm?</b> Players say it has to be on when you collect the egg from the daycare, not when it hatches.")}</li>
     <li>${tr("For your own OT on the shiny, use a {0} family parent with your OT, as the mother or with a Ditto. Those come first in the pairs above.", baby)}</li>
     <li>${tr("Both parents are used up. After that, the pairs start with your lowest IVs.")}${left ? ` ${tr("Left out to keep them safe: {0}.", esc(left))}` : ""}</li><li>${tr("After a round, use Import from game and tick Remove to clear the used-up ones.")}</li></ul></section></div>`;
  $("#h-pick").onclick = pickHunt; bindPicker("sh-acc", () => goal.accounts, v => { goal.accounts = v; keep(); shinyView(); });
  const pct = p => `${(p * 100).toFixed(p < .01 ? 2 : p < .1 ? 1 : 0)}%`;
  const draw = () => {
    Object.assign(hunt, { goal: whole($("#h-goal").value), incubators: +$("#h-incubators").value, partner: whole($("#h-partner").value), donator: $("#h-donator").checked, charm: +$("#h-charm").value }); hunt.done[r.baby] = whole($("#h-done").value); remember({ hunt });
    const one = Math.round(30000 * (hunt.donator ? .9 : 1) * (1 - hunt.charm / 100)), chance = n => 1 - (1 - 1 / one) ** n, even = Math.ceil(Math.log(.5) / Math.log(1 - 1 / one)), done = hunt.done[r.baby], lack = r.why_not || !r.family,
      more = r.eggs >= hunt.goal ? 0 : Math.max(0, hunt.goal - r.ditto - Math.min(r.males, r.females + Math.round(girls * hunt.goal))), hours = hunt.goal * 5 / 60 / hunt.incubators;
    $("#h-so").innerHTML = done ? `<p>${tr("By now, <b>{0}</b> of hunters would have one. The next egg is still 1 in {1}, like every egg.", pct(chance(done)), count(one))}</p>` : `<p class="muted">${tr("Press +1 for each egg. It's remembered for each Pokémon.")}</p>`;
    $("#h-out").innerHTML = `<div class="stats" style="margin-top:16px"><div class="stat"><b>${pct(chance(hunt.goal))}</b><span>${tr("Chance of a shiny in {0} eggs", count(hunt.goal))}</span></div><div class="stat"><b>${count(more)}</b><span>${more && girls === 1 ? tr("More Dittos or males to get") : more ? tr("More Dittos to get") : tr("More Dittos needed")}</span></div><div class="stat"><b>${money(hunt.goal * BALL + more * hunt.partner)}</b><span>${tr("Still to spend, with a {0} Poké Ball for each egg", money(BALL))}</span></div><div class="stat"><b>${hours < 1 ? tr("Under 1 hour") : trn(Math.round(hours), "{0} hour", "{0} hours")}</b><span>${tr("Of hatching, about 5 minutes an egg")}</span></div></div>
     ${more && lack ? `<p>${r.why_not ? tr("Also get {0} more from the {1} family, one for each egg.", count(Math.max(0, hunt.goal - r.family)), baby) : tr("Also get one {0} to start with.", baby)}</p>` : ""}<p class="small muted">${tr("An even chance takes {0} eggs. Each egg is 1 in {1}, which comes from players, not from PokeMMO's developers. Events that raise shiny odds in the wild don't count for eggs.", count(even), count(one))}</p>`; };
  ["goal", "partner", "done"].forEach(k => $("#h-" + k).oninput = draw); ["donator", "charm", "incubators"].forEach(k => $("#h-" + k).onchange = draw);
  $$("[data-add]").forEach(b => b.onclick = () => { $("#h-done").value = Math.max(0, whole($("#h-done").value) + +b.dataset.add); draw(); }); draw();
}
function pickHunt() { pickFamily(tr("Which shiny do you want?"), setHunt, true); }
function setHunt(v) { hunt.species = v; remember({ hunt }); shinyView(); scrollTo(0, 0); }
async function shinyView() {
  if (hunt.mode === "hunt") return huntView();
  const turn = ++shinyTurn, own = state.pokemon.filter(p => p.shiny), same = l => l.join() === shinyGoal.want.join();
  $("#main").innerHTML = `${shinyTop("pairs")}<h2>${STAR} ${tr("Which shinies can I breed?")}</h2><p class="muted">${tr("Shinies only breed with other shinies, and the baby is always shiny. Press a pair for its exact odds. Both parents are used up.")}</p>
   <div class="stack"><div class="presets roles" role="group" aria-label="${tr("What matters to you")}">${SHINY_WANT.map(([n, l], i) => `<button class="preset" data-w="${i}" aria-pressed="${same(l)}">${n}<small>${i ? l.map(s => SHORT[ref.stats.indexOf(s)]).join(", ") : tr("Best overall")}</small></button>`).join("")}</div>
   <div class="presets" style="margin-top:0"><button class="preset" id="sh-costume" aria-pressed="${shinyGoal.costume}"><svg class="costume-mark" aria-hidden="true"><use href="#costume-mark"/></svg> ${tr("Costume")}<small>${tr("Only babies that keep a costume")}</small></button></div>
   <div class="row" style="align-items:end"><label>${tr("Nature to pass on")}<select id="sh-nature">${options([["raid-atk", tr("Physical raider: {0}", RAID_ATK)], ["raid-spa", tr("Special raider: {0}", RAID_SPA)], ...natureList()], shinyGoal.nature, tr("Any"))}</select></label><button class="btn" id="sh-plan">${tr("Plan a shiny step by step")}</button></div>
   ${accountPicker(goal.accounts, "sh-acc")}<div id="rows"><p class="muted">${tr("Matching your shinies…")}</p></div></div>`; bindTop();
  $$("[data-w]").forEach(b => b.onclick = () => { shinyGoal.want = SHINY_WANT[+b.dataset.w][1]; shinyView(); });
  $("#sh-nature").onchange = e => { shinyGoal.nature = e.target.value; shinyView(); };
  $("#sh-costume").onclick = () => { shinyGoal.costume = !shinyGoal.costume; shinyView(); $("#sh-costume").focus(); };
  $("#sh-plan").onclick = () => { if (shinyGoal.costume) { sweepShiny = true; return go("costume"); } goal.shiny = true; goal.alpha = false; keep(); pickTarget(); };
  bindPicker("sh-acc", () => goal.accounts, v => { goal.accounts = v; keep(); shinyView(); });
  if (!own.length) { $("#rows").innerHTML = `<h3>${tr("No shinies in your list yet")}</h3><p class="muted">${tr("Import from the game, or tick Shiny when you add one by hand.")}</p>`; return; }
  try {
    const r = await api("shiny", { want: shinyGoal.want, nature: shinyGoal.nature, accounts: goal.accounts });
    if (tab !== "shiny" || turn !== shinyTurn) return;
    const dressed = shinyGoal.costume; if (dressed) r.pairs = r.pairs.filter(x => x.costume);
    const by = Object.fromEntries(state.pokemon.map(p => [p.id, p])), left = Object.entries(r.left).map(([k, n]) => `${n} ${msg(k)}`).join(", "), hit = (v, i) => shinyGoal.want.includes(ref.stats[i]) && v === 31;
    const half = (p, item) => `<span>${face(p.species, "s", true, p.costume)}<span><b>${p.alpha ? MARK + " " : ""}${worn(p)}${esc(N.sp(p.species))}</b> ${sex(p.gender)}<br>${item ? tr("Holds {0}", esc(N.it(item))) : tr("Holds nothing")}</span></span>`;
    const card = (x, i) => { const a = by[x.a], b = by[x.b], name = x.baby.split(" or ")[0], apart = a.account_id !== b.account_id, risk = [a, b].filter(p => p.alpha && !x.alpha || raidReady(p) || p.trained);
      return `<button class="card" data-i="${i}"><span class="top tint" style="${tint(name)}"><span><span class="title">${STAR} ${esc(N.sp(x.baby))}</span><br><span class="small">${x.cost ? tr("{0} in items", money(x.cost)) : tr("No items needed")}</span></span>${face(name, "", true, x.costume)}</span><span class="duo">${half(a, x.items[0])}${half(b, x.items[1])}</span>
       <span class="body"><span class="small muted">${tr("The baby's IVs, on average")}</span>${strip(x.average, hit, true)}<span class="small">${x.score > x.before ? tr("<b>{0} better in total</b> than the better parent", Math.round(x.score - x.before)) : tr("No better than the better parent")}</span>
       <span class="chips">${x.nature ? `<span class="chip">${esc(N.nt(x.nature))}</span>` : ""}${x.alpha ? `<span class="chip alpha">${MARK}${tr("Alpha")}</span>` : ""}${x.hidden ? `<span class="chip">${GEM} ${tr("Hidden Ability possible")}</span>` : ""}${x.costume ? `<span class="chip">${SHIRT(name)} ${esc(costume(name))}</span>` : ""}${x.ot === "keeps" ? `<span class="chip good">${tr("Keeps your OT")}</span>` : x.ot === "loses" ? `<span class="chip item">${tr("Loses your OT")}</span>` : ""}${risk.length ? `<span class="chip item">${risk.some(p => p.alpha && !x.alpha) ? tr("Uses up an Alpha") : tr("Uses up a trained Pokémon")}</span>` : ""}</span>
       <span class="small muted foot">${esc(apart ? both([account(a.account_id), account(b.account_id)]) : account(a.account_id))}</span></span></button>`; };
    const rule = p => { const s = species[p.species]; return s.name === "Ditto" ? tr("Look for any shiny that can breed") : s.male === null || p.costume && p.gender === "M" ? tr("Look for a shiny of its own family, or a shiny Ditto") : p.gender === "F" ? tr("Look for a shiny male in the {0} egg group, or a shiny Ditto", either(s.groups.map(N.eg))) : tr("Look for a shiny female in the {0} egg group, or a shiny Ditto", either(s.groups.map(N.eg))); };
    const alone = r.alone.map(id => by[id]).filter(p => p.costume || !dressed);
    $("#rows").innerHTML = `${r.pairs.length ? `<h3>${trn(r.pairs.length, "{0} pair you can breed now", "{0} pairs you can breed now")}</h3><div class="cards">${r.pairs.slice(0, shinyGoal.show).map(card).join("")}</div>${r.pairs.length > shinyGoal.show ? `<div style="text-align:center;margin-top:20px"><button class="btn" id="sh-more">${tr("Show more")}</button></div>` : ""}` : `<h3>${tr("No pairs yet")}</h3><p class="muted">${dressed ? tr("You need a shiny with a costume, and another shiny that fits it.") : shinyGoal.nature ? tr("None of your pairs can pass that nature on.") : tr("None of your shinies fit together.")}</p>`}
     ${alone.length ? `<h3 style="margin-top:26px">${tr("Still need a partner")}</h3><ul class="needs">${alone.map(p => `<li class="get">${face(p.species, "s", true, p.costume)}<span><b>${esc(N.sp(p.species))}</b> ${sex(p.gender)} <span class="small muted">${p.ivs.join("/")} · ${esc(account(p.account_id))}</span><br><span class="small">${esc(rule(p))}</span></span></li>`).join("")}</ul>` : ""}
     <p class="small muted" style="margin-top:18px">${left ? tr("Left out: {0}.", esc(left)) + " " : ""}${tr("Two IVs come from the better parent, two can be fixed with Power items and two are averaged. The averages assume the game picks those stats evenly.")}</p>`;
    if ($("#sh-more")) $("#sh-more").onclick = () => { shinyGoal.show += 80; shinyView(); };
    $$("[data-i]").forEach(b => b.onclick = () => { const x = r.pairs[+b.dataset.i]; Object.assign(pair, { a: x.a, b: x.b, item_a: x.items[0] || "", item_b: x.items[1] || "" }); go("pair"); scrollTo(0, 0); });
  } catch (e) { if (tab === "shiny" && turn === shinyTurn) $("#rows").innerHTML = `<p class="error">${esc(e.message)}</p>`; }
}

/* ------------------------------------------------------------------ pair */
const slot = (p, id, word, off) => p ? `<button type="button" class="slot full tint" style="${tint(p.species)}" id="${id}">${face(p.species, "l", p.shiny, p.costume)}<span><span class="title">${p.shiny ? STAR + " " : ""}${p.alpha ? MARK + " " : ""}${worn(p)}${esc(N.sp(p.species))} ${sex(p.gender)}</span><br><span class="small">${esc(N.nt(p.nature))} · ${esc(account(p.account_id))}</span><br>${strip(p.ivs, is31)}</span></button>` : `<button type="button" class="slot" id="${id}" ${off ? "disabled" : ""}><span class="title">${word}</span></button>`;
const pickMon = (title, mons, done) => choose(title, mons.map(p => ({ key: p.id, name: p.species, find: [p.nature, N.nt(p.nature), account(p.account_id), p.raid ? "raid" : "", p.trained ? "trained" : ""].join(" "), sub: `${sex(p.gender)} ${p.ivs.map(v => v ?? "?").join("/")}<br>${esc(account(p.account_id))}${guarded(p) ? `<br><b>${tr("Protected")}</b>` : ""}` })), k => done(+k));
function pairView() {
  const mons = state.pokemon.filter(p => species[p.species]?.breeds).sort((a, b) => N.sp(a.species).localeCompare(N.sp(b.species), LANG));
  const a = mons.find(p => p.id === pair.a), fits = a ? mons.filter(b => couple(a, b)) : [];
  if (!fits.some(p => p.id === pair.b)) pair.b = null;
  const held = v => options([["Everstone", N.it("Everstone")], ...ref.stats.map(s => [ref.power[s], `${N.it(ref.power[s])} (${SHORT[ref.stats.indexOf(s)]})`])], v, tr("Nothing"));
  const b = fits.find(p => p.id === pair.b);
  $("#main").innerHTML = `<h2>${tr("Check a pair")}</h2><p class="muted">${tr("See the exact odds for one breed before you give up both parents.")}</p>
   <div class="stack" style="margin-top:18px"><div class="grid2"><div class="stack">${slot(a, "a", tr("Choose the first parent"))}<label ${b ? "" : "hidden"}>${tr("Holding")}<select id="ia">${held(pair.item_a)}</select></label></div>
   <div class="stack">${slot(b, "b", a ? (fits.length ? tr("Choose from {0} that fit", fits.length) : tr("None of yours can breed with it")) : tr("Then the second parent"), !fits.length)}<label ${b ? "" : "hidden"}>${tr("Holding")}<select id="ib">${held(pair.item_b)}</select></label></div></div>
   <fieldset ${b ? "" : "hidden"}><legend>${tr("Stats you care about, at this IV or better:")} <select id="pm" style="width:auto;padding:2px 6px">${options([31, 30, 28, 25, 20], pair.min)}</select></legend><div class="chips">${ref.stats.map((s, i) => `<button class="pick" data-s="${s}" aria-pressed="${pair.want.includes(s)}">${SHORT[i]}</button>`).join("")}</div></fieldset></div>
   <div id="odds" style="margin-top:18px"></div>`;
  $("#a").onclick = () => pickMon(tr("First parent"), mons, k => { pair.a = k; pairView(); });
  $("#b").onclick = () => pickMon(tr("Second parent"), fits, k => { pair.b = k; pairView(); });
  $("#ia").onchange = e => { pair.item_a = e.target.value; odds(); }; $("#ib").onchange = e => { pair.item_b = e.target.value; odds(); };
  $("#pm").onchange = e => { pair.min = +e.target.value; odds(); };
  $$("[data-s]").forEach(b => b.onclick = () => { const s = b.dataset.s; pair.want = pair.want.includes(s) ? pair.want.filter(x => x !== s) : [...pair.want, s]; b.setAttribute("aria-pressed", pair.want.includes(s)); odds(); });
  odds();
}
function couple(a, b) {
  if (a.id === b.id || a.shiny !== b.shiny || a.costume && b.costume) return false;
  const x = species[a.species], y = species[b.species], da = x.name === "Ditto", db = y.name === "Ditto";
  if (da || db) return !(da && db);
  if (x.male === null || y.male === null) return x.male === y.male && x.egg.join() === y.egg.join() && x.groups.join() === y.groups.join() && family(x.name, y.name);
  if ((a.costume && a.gender === "M" || b.costume && b.gender === "M") && !family(x.name, y.name)) return false;       // the baby is the mother's kind, and has to fit the costume
  return a.gender !== b.gender && x.groups.some(g => y.groups.includes(g));
}
const family = (a, b) => species[a].line === species[b].line;
async function odds() {
  const el = $("#odds"); if (!pair.a || !pair.b) { el.innerHTML = ""; return; }
  try {
    const r = await api("pair", { a: pair.a, b: pair.b, item_a: pair.item_a, item_b: pair.item_b, ivs: Object.fromEntries(pair.want.map(s => [s, pair.min])) });
    if (r.problem) { el.innerHTML = `<div class="panel"><p class="error" style="margin:0">${esc(msg(r.problem))}</p></div>`; return; }
    const pct = p => p > .995 && p < 1 ? ">99%" : p > 0 && p < .01 ? "<1%" : Math.round(p * 100) + "%";
    el.innerHTML = `<div class="stack">${r.success !== null ? `<div class="banner ${r.success < .5 ? "need" : ""}"><h2>${tr("{0} chance of {1}", pct(r.success), pair.want.map(s => `${SHORT[ref.stats.indexOf(s)]} ${pair.min}${pair.min < 31 ? "+" : ""}`).join(", "))}</h2></div>` : ""}
    <div class="panel"><div class="row" style="margin-bottom:10px">${face(r.baby.split(" or ")[0], "", r.shiny, r.costume)}<h3 style="margin:0">${tr("Baby: {0}", esc(N.sp(r.baby)))}</h3></div><div class="chips" style="margin-bottom:12px"><span class="chip">${r.nature ? tr("{0} nature, guaranteed", esc(N.nt(r.nature))) : tr("Random nature")}</span>${r.egg_moves.map(m => `<span class="chip good">${esc(N.mv(m))}</span>`).join("")}${r.hidden ? `<span class="chip">${GEM} ${tr("Hidden Ability possible")}</span>` : ""}${r.alpha ? `<span class="chip alpha">${MARK}${tr("Alpha")}</span>` : ""}${r.shiny ? `<span class="chip good">${tr("Shiny")}</span>` : ""}${r.costume ? `<span class="chip">${SHIRT(r.baby)} ${esc(costume(r.baby))}</span>` : ""}</div>
    <table><thead><tr><th>${tr("Stat")}</th><th>${tr("Possible IVs")}</th></tr></thead><tbody>${r.dist.map((d, i) => `<tr><td class="name">${SHORT[i]}</td><td><div class="row" style="gap:18px">${d.map(([v, p]) => `<span class="row num"><b>${v}</b><span class="bar"><i style="width:${p * 100}%"></i></span>${pct(p)}</span>`).join("")}</div></td></tr>`).join("")}</tbody></table></div></div>`;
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
/* What a raid Pokémon still needs: "exp", "evs", "both" or "done". One that isn't for raids has no stage. */
const TOP = 100;
const training = p => !(p.raid || p.support) || p.stock ? "" : p.level >= TOP ? p.trained ? "done" : "evs" : p.trained ? "exp" : "both";
/* A raid attacker with its IVs and nature ready that can still get EVs in this stat. One that has spent all 510 another way is finished. */
const needsEV = (p, stat) => !!p.raid && !p.stock && (stat === "spe" || stat === (p.raid === "physical" ? "atk" : "spa")) && (p.evs?.[ref.stats.indexOf(stat)] || 0) < 248 && total(p.evs || []) < 500;
const KINDS = [["", tr("Everything"), () => true], ["material", tr("Can breed away"), material], ["raid-p", tr("Physical raiders"), p => p.raid === "physical", "raid"], ["raid-s", tr("Special raiders"), p => p.raid === "special", "raid"],
  ["support", tr("Raid support"), p => p.support, "raid"], ["near", tr("Raid IVs, wrong nature"), p => !p.raid && !p.raider && p.species !== "Ditto" && iv(p, "spe") >= 30 && (iv(p, "atk") >= 30 || iv(p, "spa") >= 30)],
  ["trained", tr("EV trained"), p => p.trained], ["alpha", tr("Alpha"), p => p.alpha], ["shiny", tr("Shiny"), p => p.shiny], ["hidden", tr("Hidden Ability"), p => p.hidden], ["costume", tr("Has a costume"), p => p.costume], ["egg", tr("Has an egg move"), p => { const s = species[p.species]; return s && p.moves.some(m => s.egg.includes(m) && !s.natural.includes(m)); }],
  ["ditto", "Ditto", p => p.species === "Ditto"], ["gift", tr("Starters and gifts"), p => p.gift], ["keep", tr("Marked Keep"), p => p.keep], ["own", tr("My own OT"), ownOT], ...TIERS.map(([n, from]) => ["tier" + n, tr("{0}★ raids", n), p => p.level >= from, "tier"]),
  ...[["exp", tr("Only needs EXP")], ["both", tr("Needs EVs and EXP")], ["evs", tr("Only needs EVs")], ["done", tr("Fully trained")]].map(([k, n]) => ["train-" + k, n, p => training(p) === k, "train"]),
  ...[["spe", tr("Needs Speed EVs")], ["atk", tr("Needs Attack EVs")], ["spa", tr("Needs Sp. Atk EVs")]].map(([k, n]) => ["need-" + k, n, p => needsEV(p, k), "need"]),
  ["check", tr("Missing details"), p => !p.nature || !p.ability || !p.gender || !p.moves.length || p.ivs.includes(null)]];
/* Everything under More filters: [field, label for the summary line, test]. */
const MORE = {
  nature: [v => natureName(v), (p, v) => v.startsWith("up-") ? ref.natures[p.nature]?.[0] === v.slice(3) : ref.raid[v] ? ref.raid[v].includes(p.nature) : p.nature === v],
  ot: [v => v === "other" ? tr("Someone else's OT") : v === "none" ? tr("OT not known") : tr("OT {0}", v), (p, v) => v === "none" ? !p.ot : v === "other" ? !!p.ot && !state.accounts.some(a => a.ot === p.ot) : p.ot === v],
  gender: [v => ({ F: tr("Female"), M: tr("Male"), N: tr("No gender") })[v], (p, v) => p.gender === v],
  perfect: [v => tr("{0}+ stats at 31", v), (p, v) => good(p) >= +v],
  zero: [v => `${SHORT[ref.stats.indexOf(v)]} 0`, (p, v) => iv(p, v) === 0],
  evs: [v => tr("{0} EVs", SHORT[ref.stats.indexOf(v)]), (p, v) => (p.evs?.[ref.stats.indexOf(v)] || 0) >= 200],
  ability: [v => v, (p, v) => `${p.ability || ""}|${N.ab(p.ability) || ""}`.toLowerCase().includes(v.toLowerCase())],
  move: [v => tr("Knows {0}", v), (p, v) => p.moves.some(m => `${m}|${N.mv(m)}`.toLowerCase().includes(v.toLowerCase()))],
  moveType: [v => tr("Knows a {0} move", N.ty(v)), (p, v) => p.moves.some(m => ref.move_types[m] === v)],
  group: [v => tr("{0} egg group", N.eg(v)), (p, v) => !!species[p.species]?.groups.includes(v)],
  stage: [v => ({ last: tr("Fully evolved"), more: tr("Can still evolve"), baby: tr("Baby") })[v], (p, v) => { const s = species[p.species]; return !!s && (v === "baby" ? s.baby : evolved(s.id) === (v === "more")); }],
  from: [v => tr("Level {0} or more", v), (p, v) => (p.level || 0) >= +v],
  to: [v => tr("Level {0} or less", v), (p, v) => !!p.level && p.level <= +v],
};
const typed = (p, t) => !!species[p.species]?.types.includes(t) || !!p.hits[t];
/* With a type picked, say which strong move makes it count, or that a raider still needs one. */
const why = p => filter.types.filter(t => typed(p, t)).map(t => p.hits[t] ? `<span class="chip"><i class="dot t-${t}"></i>${N.ty(t)}: ${esc(N.mv(p.hits[t]))}</span>` : p.raid ? `<span class="chip"><i class="dot t-${t}"></i>${tr("No strong {0} move yet", N.ty(t))}</span>` : "").join("");
const natureName = v => v.startsWith("up-") ? tr("Raises {0}", SHORT[ref.stats.indexOf(v.slice(3))]) : v === "raid-atk" ? tr("Physical raider nature") : v === "raid-spa" ? tr("Special raider nature") : N.nt(v);
const total = list => list.reduce((a, v) => a + (v || 0), 0);
const good = p => p.ivs.filter(v => v === 31).length;
const SORTS = { new: [tr("Newest"), (a, b) => b.id - a.id], iv: [tr("Most 31s"), (a, b) => good(b) - good(a) || total(b.ivs) - total(a.ivs)], total: [tr("Highest IVs in total"), (a, b) => total(b.ivs) - total(a.ivs)], spe: [tr("Highest Speed IV"), (a, b) => iv(b, "spe") - iv(a, "spe") || total(b.ivs) - total(a.ivs)], evs: [tr("Most EVs"), (a, b) => total(b.evs || []) - total(a.evs || [])], name: [tr("Name"), (a, b) => N.sp(a.species).localeCompare(N.sp(b.species), LANG)], level: [tr("Level"), (a, b) => (b.level || 0) - (a.level || 0)] };
const plainName = s => String(s || "").toLowerCase().replace(/[^a-z0-9]/g, "");
const COMMON = ["", "own", "material", "raid-p", "raid-s", "support", "trained", "alpha", "shiny", "ditto"];       // the rest are under All filters
const kindButtons = test => KINDS.filter(test).map(([k, n]) => `<button class="pick" data-kind="${k}" aria-pressed="${k ? filter.kinds.includes(k) : !filter.kinds.length}">${{ alpha: MARK + " ", hidden: GEM + " ", shiny: STAR + " " }[k] || ""}${n}</button>`).join("");
function boxView() {
  if (PANEL) return panelBox();
  $("#main").innerHTML = `<div class="stack"><div class="row between"><h2>${tr("My Pokémon")}</h2><div class="row"><button class="btn" id="add">${tr("Add by hand")}</button>${state.imports ? `<button class="btn go" id="import">${tr("Import from game")}</button>` : ""}</div></div>
   <div id="sync"></div><div class="chips" id="accs"><button class="pick" data-a="" aria-pressed="${!filter.account}">${tr("All accounts")} (${count(state.pokemon.length)})</button>${state.accounts.map(a => `<button class="pick" data-a="${a.id}" aria-pressed="${filter.account == a.id}">${esc(a.name)} (${state.pokemon.filter(p => p.account_id === a.id).length})</button>`).join("")}<button class="btn link" id="new-acc">${tr("Add account")}</button>${filter.account ? `<button class="btn link" id="ren-acc">${tr("Edit account")}</button><button class="btn link danger" id="del-acc">${tr("Delete account")}</button>` : ""}</div>
   <div class="row"><input id="q" type="search" placeholder="${tr("Search name, nature, ability, move or OT")}" aria-label="${tr("Search")}" value="${esc(filter.text)}" style="flex:1 1 260px">${state.pokemon.some(p => p.ot) ? `<label class="row">${tr("OT")}<select id="ot" data-more="ot" style="width:auto;max-width:230px;margin:0">${options([...state.accounts.filter(a => a.ot).map(a => [a.ot, plainName(a.ot) === plainName(a.name) ? a.name : `${a.name} (${a.ot})`]), ["other", tr("Someone else's")], ["none", tr("Not known")]], filter.ot, tr("Anyone's"))}</select></label>` : ""}<label class="row">${tr("Sort by")}<select id="sort" style="width:auto;margin:0">${options(Object.entries(SORTS).map(([k, v]) => [k, v[0]]), filter.sort)}</select></label></div>
   <div class="chips" id="kinds">${kindButtons(k => COMMON.includes(k[0]) && (k[0] !== "own" || state.pokemon.some(p => p.ot)))}</div>
   <fieldset id="training"><legend>${tr("Raid Pokémon by training left")}</legend><div class="chips">${kindButtons(k => k[3] === "train")}</div><div class="chips" style="margin-top:8px">${kindButtons(k => k[3] === "need")}</div><p class="muted small">${tr("Good IVs and nature, or raid support. EXP is done at level {0}, EVs at 400 or more in total.", TOP)} ${tr("The EV buttons show raid attackers with their IVs ready that haven't maxed that stat yet and still have EVs left to give.")}</p></fieldset>
   <details class="panel filters" id="more-f" ${filterOpen ? "open" : ""}><summary>${tr("<b>All filters</b>")} <span class="muted">${tr("type, raid level, IVs, nature, moves and more")}</span></summary><div class="stack" style="margin-top:14px">
    <fieldset><legend>${tr("Is this type, or knows a strong move of it")}</legend><div class="chips types" id="types">${TYPES.map(t => `<button class="pick type" data-type="${t}" aria-pressed="${filter.types.includes(t)}"><i class="t-${t}"></i>${N.ty(t)}</button>`).join("")}</div></fieldset>
    <fieldset><legend>${tr("High enough level for")}</legend><div class="chips">${TIERS.map(([n, from]) => `<button class="pick" data-kind="tier${n}" aria-pressed="${filter.kinds.includes("tier" + n)}">${tr("{0}★ raids", n)} <span class="lv">${tr("Lv {0}", from + (from < 100 ? "+" : ""))}</span></button>`).join("")}</div></fieldset>
    <fieldset><legend>${tr("Also")}</legend><div class="chips">${kindButtons(k => !["tier", "train", "need"].includes(k[3]) && !COMMON.includes(k[0]))}</div></fieldset></div>${filterFields()}</details>
   <div class="chips" id="active"></div><div id="list"></div></div>`;
  syncBox();
  evolved.ids = new Set(Object.values(species).map(s => s.from).filter(Boolean));
  $("#add").onclick = () => needAccount(() => form({ account_id: +filter.account || state.accounts[0].id }));
  if ($("#import")) $("#import").onclick = () => needAccount(importer);
  $$("#accs .pick").forEach(b => b.onclick = () => { filter.account = b.dataset.a; filter.show = 60; boxView(); });
  $$("[data-kind]").forEach(b => b.onclick = () => { const k = b.dataset.kind; filter.kinds = !k ? [] : filter.kinds.includes(k) ? filter.kinds.filter(x => x !== k) : [...filter.kinds, k]; filter.show = 60; $$("[data-kind]").forEach(x => x.setAttribute("aria-pressed", x.dataset.kind ? filter.kinds.includes(x.dataset.kind) : !filter.kinds.length)); rows(); });
  $("#more-f").ontoggle = e => { filterOpen = e.target.open; };
  $$("[data-fiv]").forEach(i => i.oninput = () => { const v = parseInt(i.value); v >= 1 && v <= 31 ? filter.ivs[i.dataset.fiv] = v : delete filter.ivs[i.dataset.fiv]; filter.show = 60; rows(); });
  $$("[data-more]").forEach(i => i.oninput = () => { filter[i.dataset.more] = i.value.trim(); filter.show = 60; rows(); });
  $$("#types .pick").forEach(b => b.onclick = () => { const t = b.dataset.type, on = !filter.types.includes(t); filter.types = on ? [...filter.types, t] : filter.types.filter(x => x !== t); b.setAttribute("aria-pressed", on); filter.show = 60; rows(); });
  $("#sort").onchange = e => { filter.sort = e.target.value; rows(); };
  $("#new-acc").onclick = () => nameAccount(); if ($("#ren-acc")) $("#ren-acc").onclick = () => nameAccount(+filter.account);
  if ($("#del-acc")) $("#del-acc").onclick = () => { const id = +filter.account, n = state.pokemon.filter(p => p.account_id === id).length; ask(tr("Delete {0}?", account(id)), n ? tr("This also removes its {0} Pokémon from this app. Nothing changes in the game.", count(n)) : tr("It has no Pokémon in it."), tr("Delete account"), async () => { state = await api("delete-account", { id }); filter.account = ""; lastPlan = null; boxView(); }); };
  $("#q").oninput = e => { filter.text = e.target.value; filter.show = 60; rows(); }; rows();
}
/* Every detailed filter, on the full page and in the panel over the game. */
const filterFields = () => `<div class="filter-grid">
    <fieldset><legend>${tr("IVs of at least")}</legend><div class="six">${ref.stats.map((k, i) => `<label>${SHORT[i]}<input data-fiv="${k}" inputmode="numeric" maxlength="2" placeholder="${tr("any")}" value="${filter.ivs[k] ?? ""}"></label>`).join("")}</div></fieldset>
    ${pickOne("nature", tr("Nature"), [["raid-atk", tr("Physical raider: {0}", RAID_ATK)], ["raid-spa", tr("Special raider: {0}", RAID_SPA)], ...ref.stats.slice(1).map(s => ["up-" + s, natureName("up-" + s)]), ...natureList()])}
    ${pickOne("gender", tr("Gender"), [["F", tr("Female")], ["M", tr("Male")], ["N", tr("No gender")]])}
    ${pickOne("perfect", tr("How many 31s"), [1, 2, 3, 4, 5, 6].map(n => [String(n), n === 6 ? tr("All 6") : tr("{0} or more", n)]))}
    ${pickOne("zero", tr("A 0 IV in"), [["atk", tr("Attack")], ["spe", tr("Speed (Trick Room)")]])}
    ${pickOne("evs", tr("EVs trained in"), ref.stats.map((s, i) => [s, SHORT[i]]))}
    <label>${tr("Knows this move")}<input data-more="move" list="f-moves" placeholder="${tr("any")}" autocomplete="off" value="${esc(filter.move)}"></label>
    ${pickOne("moveType", tr("Knows a move of type"), named("ty", TYPES))}
    <label>${tr("Ability")}<input data-more="ability" list="f-abs" placeholder="${tr("any")}" autocomplete="off" value="${esc(filter.ability)}"></label>
    ${pickOne("group", tr("Egg group"), named("eg", [...new Set(Object.values(species).flatMap(s => s.groups))]))}
    ${pickOne("stage", tr("Evolution"), [["last", tr("Fully evolved")], ["more", tr("Can still evolve")], ["baby", tr("Baby")]])}
    <fieldset><legend>${tr("Level")}</legend><div class="grid2" style="gap:8px"><input data-more="from" inputmode="numeric" maxlength="3" placeholder="${tr("from")}" aria-label="${tr("Lowest level")}" value="${esc(filter.from)}"><input data-more="to" inputmode="numeric" maxlength="3" placeholder="${tr("to")}" aria-label="${tr("Highest level")}" value="${esc(filter.to)}"></div></fieldset></div>
    <datalist id="f-moves">${[...new Set(state.pokemon.flatMap(p => p.moves))].map(N.mv).sort().map(m => `<option value="${esc(m)}">`).join("")}</datalist><datalist id="f-abs">${[...new Set(state.pokemon.map(p => p.ability).filter(Boolean))].map(N.ab).sort().map(m => `<option value="${esc(m)}">`).join("")}</datalist>`;
const pickOne = (key, label, list) => `<label>${label}<select data-more="${key}">${options(list, filter[key], tr("Any"))}</select></label>`;
/* The filters in use, each with a way to take it off again. */
function active() {
  const on = [...filter.kinds.map(k => ["kind:" + k, KINDS.find(x => x[0] === k)[1]]), ...filter.types.map(t => ["type:" + t, N.ty(t)]), ...Object.entries(filter.ivs).map(([s, v]) => ["iv:" + s, `${SHORT[ref.stats.indexOf(s)]} ${v}+`]), ...Object.keys(MORE).filter(k => filter[k]).map(k => ["more:" + k, MORE[k][0](filter[k])])];
  $("#active").innerHTML = on.length ? on.map(([k, n]) => `<button class="chip off" data-off="${k}" aria-label="${esc(tr("Remove {0}", n))}">${esc(n)} ×</button>`).join("") + `<button class="btn link" id="f-clear">${tr("Clear all")}</button>` : "";
  $$("[data-off]").forEach(b => b.onclick = () => { const [what, k] = b.dataset.off.split(":"); what === "iv" ? delete filter.ivs[k] : what === "more" ? filter[k] = "" : filter[what + "s"] = filter[what + "s"].filter(x => x !== k); filter.show = 60; boxView(); });
  if ($("#f-clear")) $("#f-clear").onclick = () => { Object.assign(filter, NO_FILTER()); boxView(); };
}
/* The Pokémon the filters leave, in order. */
function matches() {
  const q = filter.text.trim().toLowerCase(), chosen = KINDS.filter(k => filter.kinds.includes(k[0])), more = Object.entries(MORE).filter(([k]) => filter[k]), least = Object.entries(filter.ivs).map(([k, v]) => [ref.stats.indexOf(k), v]);
  return state.pokemon.filter(p => (!filter.account || p.account_id == filter.account) && chosen.every(k => k[2](p) || k[3] && chosen.some(o => o[3] === k[3] && o[2](p))) && (!filter.types.length || filter.types.some(t => typed(p, t))) && more.every(([k, [, test]]) => test(p, filter[k])) && least.every(([i, v]) => p.ivs[i] >= v) && (!q || (LANG === "en" ? [p.species, p.nature, p.ability, p.note, p.ot, ...p.moves] : [p.species, N.sp(p.species), p.nature, N.nt(p.nature), p.ability, N.ab(p.ability), p.note, p.ot, ...p.moves, ...p.moves.map(N.mv)]).join(" ").toLowerCase().includes(q))).sort(SORTS[filter.sort][1]);
}
function rows() {
  active();
  const list = matches();
  $("#list").innerHTML = list.length ? `<p class="muted small">${count(list.length)} Pokémon. ${filter.kinds.includes("material") ? tr("Plans may use these up. Everything else is protected or can't breed.") + " " : ""}${tr("Is something wrong? Press a Pokémon to edit it.")}</p><div class="cards">${list.slice(0, filter.show).map(p => `<button class="card" data-e="${p.id}"><span class="top tint" style="${tint(p.species)}"><span><span class="title">${p.shiny ? STAR + " " : ""}${p.alpha ? MARK + " " : ""}${worn(p)}${esc(N.sp(p.species))} ${sex(p.gender)}</span><br><span class="small">${p.level ? tr("Level {0}", p.level) : ""}</span></span>${face(p.species, "", p.shiny, p.costume)}</span>
      <span class="body">${strip(p.ivs, is31, true)}<span class="small"><b>${esc(N.nt(p.nature))}</b>${p.ability ? `, ${esc(N.ab(p.ability))}${p.hidden ? ` ${GEM}` : ""}` : p.hidden ? `, ${GEM}` : ""}</span><span class="small muted">${esc(p.moves.map(N.mv).join(", "))}</span>${tags(p) || why(p) ? `<span class="chips">${why(p)}${tags(p)}</span>` : ""}<span class="small muted foot"><span>${esc(account(p.account_id))}${p.ot ? `<br>${ownOT(p) ? `<b class="own">${tr("Own OT")}</b>` : tr("OT {0}", esc(p.ot))}` : ""}</span><span class="edit">${tr("Edit")}</span></span></span></button>`).join("")}</div>${list.length > filter.show ? `<div style="text-align:center;margin-top:20px"><button class="btn" id="load">${tr("Show more")}</button></div>` : ""}`
    : state.pokemon.length ? `<p class="muted">${tr("No Pokémon match.")}</p>` : `<h3>${tr("No Pokémon yet")}</h3><p class="muted">${tr("Press Import from game to add them all at once.")}</p>`;
  if ($("#load")) $("#load").onclick = () => { filter.show += 120; rows(); };
  $$("[data-e]").forEach(b => b.onclick = () => { const p = state.pokemon.find(x => x.id === +b.dataset.e); form(p, { id: p.id, title: tr("Edit {0}", N.sp(p.species)) }); });
}

/* --------------------------------------------------------------- dialogs */
const dlg = $("#dialog");
function open_(html, wide) { dlg.className = wide ? "wide" : ""; dlg.innerHTML = html; if (!dlg.open) dlg.showModal(); $$("[data-close]", dlg).forEach(b => b.onclick = () => dlg.close()); }
function ask(title, text, yes, fn) { open_(`<h2>${esc(title)}</h2><p>${esc(text)}</p><div class="row"><button class="btn" data-close>${tr("Cancel")}</button><button class="btn danger" id="yes">${esc(yes)}</button></div>`); $("#yes").onclick = async () => { try { await fn(); dlg.close(); } catch (e) { toast(e.message); } }; }
function nameAccount(id, then) {
  open_(`<form class="stack"><h2>${id ? tr("Edit account") : tr("Add an account")}</h2><label>${tr("Account name")}<input id="nm" value="${id ? esc(account(id)) : ""}" maxlength="40" placeholder="${tr("Your character's name")}"></label>${state.accounts.some(a => a.id !== id) ? `<label>${tr("Shares an Account Box with")}<select id="nm-box">${options(state.accounts.filter(a => a.id !== id).map(a => [a.id, a.name]), state.accounts.find(a => a.id !== id && a.login === state.accounts.find(x => x.id === id)?.login)?.id, tr("Nobody"))}</select></label><p class="small muted">${tr("Characters on the same game login share one Account Box, so they can pass Pokémon without trading.")}</p>` : ""}${id ? `<label>${tr("OT name")}<input id="nm-ot" value="${esc(state.accounts.find(a => a.id === id)?.ot)}" maxlength="40" placeholder="${tr("Filled in when you import the game's export")}"></label><p class="small muted">${tr("The name shown as OT on Pokémon this character caught or hatched. The My own OT filter uses it.")}</p>` : ""}<p class="error" id="err"></p><div class="row"><button type="button" class="btn" data-close>${tr("Cancel")}</button><button class="btn go">${id ? tr("Save") : tr("Add account")}</button></div></form>`);
  $("form", dlg).onsubmit = async e => { e.preventDefault(); try { state = await api("account", { id, name: $("#nm").value, shares: +$("#nm-box")?.value || null, ...(id ? { ot: $("#nm-ot").value } : {}) }); dlg.close(); if (!id) filter.account = String(state.accounts.at(-1).id); boxView(); then && then(); } catch (x) { $("#err").textContent = x.message; } };
}
const needAccount = fn => state.accounts.length ? fn() : nameAccount(null, fn);
/* One Pokemon in the text format Pokemon Showdown and PokePaste use. */
function showdown(p) {
  const S = ["HP", "Atk", "Def", "SpA", "SpD", "Spe"], line = (l, skip) => (l || []).map((v, i) => v === null || v === skip ? "" : `${v} ${S[i]}`).filter(Boolean).join(" / ");
  return [p.species + ({ F: " (F)", M: " (M)" }[p.gender] || ""), p.ability && `Ability: ${p.ability}`, p.level && p.level !== 100 && `Level: ${p.level}`, p.shiny && "Shiny: Yes", line(p.evs, 0) && `EVs: ${line(p.evs, 0)}`, p.nature && `${p.nature} Nature`, line(p.ivs, 31) && `IVs: ${line(p.ivs, 31)}`, ...p.moves.map(m => `- ${m}`)].filter(Boolean).join("\n") + "\n";
}
function form(p = {}, o = {}) {
  const bad = new Set(o.unsure || []), u = k => bad.has(k) ? "unsure" : "";
  const moves = [0, 1, 2, 3].map(i => p.moves?.[i] || "");
  open_(`<form class="stack"><div class="row">${p.species ? face(p.species, "", p.shiny, p.costume) : ""}<h2>${esc(o.title || tr("Add a Pokémon"))}</h2></div>${o.intro ? `<p>${esc(o.intro)}</p>` : ""}
   <div class="grid2"><label>${tr("Pokémon")}<input id="f-species" class="${u("species")}" list="dl-species" value="${esc(N.sp(p.species))}" autocomplete="off"></label><label>${tr("Account")}<select id="f-acc">${options(state.accounts.map(a => [a.id, a.name]), p.account_id)}</select></label></div>
   <fieldset><legend>${tr("IVs")}</legend><div class="six">${SHORT.map((s, i) => `<label>${s}<input class="f-iv ${u("ivs")}" inputmode="numeric" placeholder="–" value="${p.ivs?.[i] ?? ""}"></label>`).join("")}</div><div class="small muted" style="margin-top:4px">${tr("You can paste 31/20/14/5/31/9 into the first box.")}</div></fieldset>
   <details ${p.evs?.some(v => v) ? "open" : ""}><summary>${tr("EVs (only matter if it's trained)")}</summary><div class="six" style="margin-top:8px">${SHORT.map((s, i) => `<label>${s}<input class="f-ev" inputmode="numeric" placeholder="0" value="${p.evs?.[i] || ""}"></label>`).join("")}</div></details>
   <div class="grid3"><label>${tr("Gender")}<select id="f-gender" class="${u("gender")}"></select></label><label>${tr("Nature")}<select id="f-nature" class="${u("nature")}">${options(natureList(), p.nature, tr("Unknown"))}</select></label><label>${tr("Level")}<input id="f-level" inputmode="numeric" value="${p.level ?? ""}"></label></div>
   <label>${tr("Ability")}<select id="f-ability" class="${u("ability")}"></select></label>
   <fieldset><legend>${tr("Moves")}</legend><div class="grid2" style="gap:6px">${moves.map((m, i) => `<input class="f-move ${u("moves")}" list="dl-moves" value="${esc(N.mv(m))}" aria-label="${tr("Move {0}", i + 1)}" autocomplete="off">`).join("")}</div></fieldset>
   <label>${tr("Raids")}<select id="f-raider">${options([["physical", tr("Raid ready, physical")], ["special", tr("Raid ready, special")], ["support", tr("Raid ready, support")], ["no", tr("Not for raids")]], p.raider, tr("Automatic: goes by IVs, nature, ability and moves"))}</select></label>
   <label>${tr("Original Trainer (OT)")}<input id="f-ot" maxlength="40" value="${esc(p.ot)}" autocomplete="off" placeholder="${tr("Not known. The game's export fills this in")}"></label>
   <div class="row" style="gap:10px 18px;flex-wrap:wrap">${[["hidden", tr("Hidden Ability unlocked")], ["shiny", tr("Shiny")], ["alpha", tr("Alpha")], ["costume", tr("Wearing a costume")], ["keep", tr("Keep: never use for breeding")], ["stock", tr("OK to breed away, even if it's a raid or trained Pokémon")]].map(([k, t]) => `<label class="check"><input type="checkbox" id="f-${k}" ${p[k] ? "checked" : ""}>${t}</label>`).join("")}</div>
   <p class="error" id="err"></p><div class="row between"><div class="row"><button type="button" class="btn" data-close>${tr("Cancel")}</button><button class="btn go">${tr("Save")}</button></div>${o.id ? `<div class="row"><button type="button" class="btn link" id="showdown">${tr("Copy for Showdown")}</button><button type="button" class="btn link danger" id="del">${tr("Delete")}</button></div>` : ""}</div></form>`);
  const fill = () => { const s = species[findName($("#f-species").value)]; $("#f-costume").parentElement.hidden = !s?.costume;
    $("#f-gender").innerHTML = !s || (s.male > 0 && s.male < 1) ? options([["F", tr("Female")], ["M", tr("Male")]], p.gender, tr("Choose…")) : options([s.male === null ? ["N", tr("No gender")] : s.male ? ["M", tr("Male")] : ["F", tr("Female")]], "");
    const known = s ? [...s.abilities.map(a => [a, N.ab(a)]), ...(s.hidden ? [[s.hidden, tr("{0} (hidden)", N.ab(s.hidden))]] : [])] : [];
    if (p.ability && !known.some(k => k[0] === p.ability)) known.push([p.ability, N.ab(p.ability)]);
    $("#f-ability").innerHTML = options(known, p.ability, tr("Unknown")); };
  fill(); $("#f-species").onchange = () => { p = { ...p, gender: $("#f-gender").value, ability: $("#f-ability").value }; fill(); };
  $("#f-ability").onchange = e => { if (e.target.value && e.target.value === species[findName($("#f-species").value)]?.hidden) $("#f-hidden").checked = true; };
  $("#f-raider").onchange = e => { if (e.target.value && e.target.value !== "no") $("#f-stock").checked = false; };        // raid ready and fine to breed away can't both be true
  $("#f-stock").onchange = e => { if (e.target.checked && $("#f-raider").value !== "no") $("#f-raider").value = ""; };
  const ivs = $$(".f-iv", dlg);
  ivs[0].onpaste = e => { const t = e.clipboardData.getData("text").match(/\d+/g); if (t?.length === 6) { e.preventDefault(); ivs.forEach((x, i) => x.value = t[i]); } };
  $("form", dlg).onsubmit = async e => { e.preventDefault();
    const num = v => v.trim() === "" ? null : Number(v), ab = $("#f-ability").value;
    const d = { ...p, species: findName($("#f-species").value), account_id: +$("#f-acc").value, ivs: ivs.map(x => num(x.value)), gender: $("#f-gender").value, nature: $("#f-nature").value, level: num($("#f-level").value), ability: ab, hidden: $("#f-hidden").checked, evs: $$(".f-ev", dlg).map(x => num(x.value) || 0), moves: $$(".f-move", dlg).map(m => N.back("moves", m.value, ref.moves) || m.value.trim()).filter(Boolean), shiny: $("#f-shiny").checked, alpha: $("#f-alpha").checked, costume: $("#f-costume").checked, keep: $("#f-keep").checked, stock: $("#f-stock").checked, raider: $("#f-raider").value, ot: $("#f-ot").value };
    try { if (o.save) { o.save(d); return; } state = await api("pokemon", { pokemon: d, id: o.id, consumes: o.consumes }); dlg.close(); toast(tr("Saved")); lastPlan = null; o.done ? o.done() : boxView(); } catch (x) { $("#err").textContent = x.message; } };
  if ($("#showdown")) $("#showdown").onclick = () => navigator.clipboard.writeText(showdown(state.pokemon.find(x => x.id === o.id))).then(() => toast(tr("Copied. Paste it into Showdown or PokePaste")), () => toast(tr("Couldn't copy")));
  if ($("#del")) $("#del").onclick = () => ask(tr("Delete {0}?", N.sp(p.species)), tr("This removes it from this app. Nothing changes in the game."), tr("Delete"), async () => { state = await api("delete-pokemon", { id: o.id }); lastPlan = null; boxView(); });
}

/* ---------------------------------------------------------------- import */
// The app runs on the player's own computer, so only that computer's steps are shown.
const OS = /Mac/.test(navigator.platform) ? { name: "Mac", file: "~/Library/Application Support/com.pokeemu.macos/pokemmo-client-live/dump/resources/dump.zip", opens: tr("Finder shows you the file."), paste: tr("Press <b>Choose file</b>, press <b>Cmd + Shift + G</b>, paste this and press <b>Return</b>, then press <b>Open</b>:"), look: tr("In Finder, press <b>Cmd + Shift + G</b>, paste this and press <b>Return</b>:") + " <code>~/Library/Application Support/com.pokeemu.macos/pokemmo-client-live/dump/resources</code>" }
  : /Win/.test(navigator.platform) ? { name: "Windows", opens: tr("File Explorer shows you the file."), paste: tr("Press <b>Choose file</b>, paste this into <b>File name</b> and press <b>Enter</b>:"), look: tr("Right-click your PokeMMO shortcut and press <b>Open file location</b>. Then open the folder <b>dump</b>, then <b>resources</b>.") }
  : { name: "Linux", opens: tr("Your file manager opens the folder."), paste: tr("Press <b>Choose file</b>, press <b>Ctrl + L</b>, paste this and press <b>Enter</b>:"), look: tr("Open the folder PokeMMO is in, then <b>dump</b>, then <b>resources</b>.") };
function byHand(file) {
  $("#byhand").innerHTML = `<h3 style="margin:0 0 6px">${state.imports === "file" ? tr("Where to find it on {0}:", OS.name) : tr("No window opened? On {0}:", OS.name)}</h3>` + (file ? `<p>${OS.paste}</p><p style="margin-top:6px"><code>${esc(file)}</code> <button class="btn link" id="copy">${tr("Copy")}</button></p>` : `<p>${OS.look}</p>`);
  if (file) $("#copy").onclick = () => navigator.clipboard.writeText(file).then(() => toast(tr("Copied")), () => toast(tr("Couldn't copy. Select the text instead.")));
}
function importer() {
  const web = state.imports === "file";       // on the website: it can't look for the file itself, so the player picks it
  open_(`<div class="stack"><h2>${tr("Import from game")}</h2>
   <label>${tr("Which account is this?")}<select id="i-acc">${options(state.accounts.map(a => [a.id, a.name]), filter.account || state.accounts[0].id)}</select></label>
   <div class="howto"><ol><li>${tr("To get all of your Pokémon, first <b>move the ones in your Account Box into your normal PC boxes</b>. The game leaves the Account Box out.")}</li><li>${tr("In PokeMMO open <b>Settings</b>, then <b>Utilities</b>.")}</li><li>${tr("Next to Dump Moddable Resources, press <b>Run Utility</b>.")}</li><li>${tr("Tick only <b>Possessed Pokémon</b> and press <b>Yes</b>.")}</li><li>${web ? tr("Come back here and add the file it made, <b>dump.zip</b>.") : tr("Come back here. Your Pokémon show up by themselves.")}</li></ol><img src="export-howto.gif" alt="${tr("PokeMMO's settings: Utilities, Dump Moddable Resources, Possessed Pokémon ticked, Yes")}"></div>
   ${web ? "<div>" : `<div class="banner" id="ready" role="status"><p>${tr("Looking for PokeMMO…")}</p></div>
   <details id="where"><summary>${tr("Not working? Add the file yourself")}</summary><ol style="margin:10px 0 12px;padding-left:1.3em"><li><button class="btn" id="show">${tr("Open the folder")}</button> <span class="small" id="shown" role="status">${OS.opens}</span></li><li>${tr("Drag <b>dump.zip</b> from that window onto this box.")}</li></ol>`}
    <div class="drop" id="drop"><p style="margin:0 auto 10px">${tr("Drop dump.zip here")}</p><button class="btn go" id="choose">${tr("Choose file")}</button><input type="file" id="file" accept=".zip" hidden></div><div id="byhand" style="margin-top:14px"></div>${web ? "</div>" : "</details>"}
   <p class="small muted">${tr("<b>More than one character?</b> Import each one here before you run the utility on the next, because the game replaces the file every time. Your other accounts stay as they are in this app. Import again any time to bring your list up to date. Everything is read on this computer.")}</p><p class="error" id="err"></p><button class="btn" data-close>${tr("Cancel")}</button></div>`, true);
  if (!web) $("#show").onclick = async () => { try { const { found } = await api("show-export", {}); $("#shown").textContent = found ? tr("Opened. dump.zip is picked out for you.") : tr("Opened, but there's no dump.zip yet. Run the utility in the game first."); } catch (e) { $("#shown").textContent = e.message; } };
  const drop = $("#drop"); $("#choose").onclick = () => $("#file").click(); $("#file").onchange = e => take([...e.target.files]);
  drop.ondragover = e => { e.preventDefault(); drop.classList.add("over"); }; drop.ondragleave = () => drop.classList.remove("over"); drop.ondrop = e => { e.preventDefault(); take([...e.dataTransfer.files]); };
  if (web) return byHand(OS.file);
  // Watches for the file. One made while this is open is read right away; an older one waits for a press.
  const box = $("#ready"), use = () => takeExport(null, +$("#i-acc").value); let first, last, shown;
  const say = (k, h) => { if (k !== shown) { shown = k; box.innerHTML = h; } };
  let spot; byHand();
  const check = async () => { if (!box.isConnected || !dlg.open) return;
    const r = await api("export-ready").catch(() => null); if (!box.isConnected || !dlg.open) return;
    if (r) { const { at, game, file } = r; first ??= at || 0; if (file !== spot) byHand(spot = file);
      if (at && at !== first && at === last) return use();        // the same twice, so the game has finished writing it
      last = at;
      if (at && at === first) { const m = Math.max(0, Math.round((Date.now() / 1000 - at) / 60)), when = m < 1 ? tr("just now") : m < 60 ? trn(m, "{0} minute ago", "{0} minutes ago") : m < 1440 ? trn(Math.round(m / 60), "{0} hour ago", "{0} hours ago") : trn(Math.round(m / 1440), "{0} day ago", "{0} days ago");
        say("old" + when, `<h3 style="margin:0 0 4px">${tr("Found your Pokémon")}</h3><p>${tr("The game saved them {0}, from whichever character was playing then. Changed anything since? Run the utility again.", when)}</p><button class="btn" id="use">${tr("Use these")}</button>`); $("#use").onclick = use; }
      else if (at) say("new", `<p>${tr("Found your Pokémon. Reading them…")}</p>`);
      else if (game) say("wait", `<h3 style="margin:0 0 4px">${tr("Found PokeMMO")}</h3><p>${tr("Now follow the steps above in the game. This moves on by itself.")}</p>`);
      else say("none", `<h3 style="margin:0 0 4px">${tr("Open PokeMMO so I can find it")}</h3><p>${tr("Leave the game running and come back here.")}</p>`); }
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
  open_(`<div class="stack"><h2>${tr("Reading the game's export…")}</h2><progress></progress></div>`);
  let r; try { r = f ? await api("read-export", f) : await api("use-export", {}); if (!r.found.length) throw new Error(r.skipped.length ? tr("That file has {0} Pokémon in it, but this app couldn't read any of them. Please report it and send the file along.", number(r.skipped.length)) : tr("There are no Pokémon in that file.")); } catch (e) { importer(); $("#i-acc").value = acc; $("#err").textContent = e.message; return; }
  const id = d => [species[d.species]?.line, d.nature, d.ivs.join()].join();       // by family, so one that evolved is still recognised
  const uids = {}, looks = {}; [...state.pokemon, ...state.missing].forEach(p => { if (p.uid) uids[p.uid] = p; else (looks[p.account_id + "|" + id(p)] ??= []).push(p); });
  const hits = a => r.found.filter(d => d.uid && uids[d.uid] ? uids[d.uid].account_id === a : looks[a + "|" + id(d)]).length;
  // Whose file is it? Go by the player's choice, but ask when the Pokémon say otherwise.
  const best = state.accounts.map(a => a.id).sort((a, b) => hits(b) - hits(a))[0], mine = state.pokemon.filter(p => p.account_id === acc).length;
  const other = best !== acc && hits(best) > Math.max(hits(acc), r.found.length / 4), strange = !other && mine > 0 && hits(acc) < Math.min(mine, r.found.length) / 10;
  if (other || strange) {
    const pick = await new Promise(done => {
      open_(`<div class="stack"><h2>${tr("Whose Pokémon are these?")}</h2><p>${other ? tr("You chose {0}, but {1} of these {2} are in {3}'s list.", esc(account(acc)), hits(best), r.found.length, esc(account(best))) : tr("You chose {0}, but almost none of these {1} are in that list yet.", esc(account(acc)), r.found.length)} ${tr("Pick the character you were playing when you made the file.")}</p>
       <div class="row">${state.accounts.map(a => `<button class="btn" data-who="${a.id}">${esc(a.name)}</button>`).join("")}</div><div class="row"><button class="btn link" data-close>${tr("Cancel")}</button></div></div>`);
      $$("[data-who]").forEach(b => b.onclick = () => done(+b.dataset.who)); dlg.addEventListener("close", () => done(null), { once: true });
    });
    if (!pick) return;
    acc = pick;
  }
  const LOOK = { species: tr("evolved"), level: tr("Level"), moves: tr("Moves"), evs: tr("EVs"), ability: tr("Ability"), hidden: tr("Hidden Ability"), gender: tr("Gender"), shiny: tr("Shiny"), alpha: tr("Alpha"), nature: tr("Nature"), ivs: tr("IVs") };
  const same = (k, a, b) => k === "evs" ? String(a || [0, 0, 0, 0, 0, 0]) === String(b) : k === "moves" ? [...a].sort().join() === [...b].sort().join() : String(a) === String(b);
  // Exact ones first, then one that evolved, so twins of a family don't swap places.
  const taken = new Set(), claim = (d, a, strict) => { const p = (looks[a + "|" + id(d)] || []).find(p => !taken.has(p.id) && (!strict || p.species === d.species && p.level === d.level)); if (p) taken.add(p.id); return p; };
  const list = r.found.map(d => { const p = uids[d.uid]; if (p) taken.add(p.id); return { d, p }; });
  for (const strict of [true, false]) list.forEach(x => { x.p ||= claim(x.d, acc, strict); });
  // Not in its own account's export any more, but in this one: it was moved here.
  const left = new Set(state.pokemon.filter(p => p.uid).map(p => p.account_id));
  list.forEach(x => { if (!x.p) { const p = state.accounts.filter(a => a.id !== acc && left.has(a.id)).flatMap(a => looks[a.id + "|" + id(x.d)] || []).find(p => !taken.has(p.id)); if (p) { taken.add(p.id); x.p = p; } } });
  list.forEach(x => { if (!x.p) x.other = state.accounts.find(a => a.id !== acc && looks[a.id + "|" + id(x.d)]?.some(p => !taken.has(p.id)))?.name;
    x.diff = x.p ? Object.keys(LOOK).filter(k => !same(k, x.p[k], x.d[k])).map(k => LOOK[k]) : []; if (x.p && x.p.account_id !== acc) x.diff.unshift(tr("moved here from {0}", account(x.p.account_id))); x.on = !x.other; });
  // Only offer to clear these when the file is clearly this character's and every Pokémon in it could be read.
  const gone = r.skipped.length || hits(acc) < r.found.length / 4 ? [] : state.pokemon.filter(p => p.account_id === acc && !taken.has(p.id));
  const news = list.filter(x => !x.p), changed = list.filter(x => x.diff.length), rest = list.length - news.length - changed.length;
  // Players breed on one character for the others, so the commonest OT isn't always this one's name. Ask unless it's clear.
  const me = state.accounts.find(a => a.id === acc), plain = s => String(s || "").toLowerCase().replace(/[^a-z0-9]/g, ""), [top, many] = r.names[0] || [];
  const own = me.ot || r.names.find(([n]) => plain(n) === plain(me.name))?.[0] || (many >= r.found.length * .6 && !state.accounts.some(a => a.id !== acc && a.ot === top) ? top : "");
  const names = [...new Set([own, ...r.names.map(n => n[0])])].filter(Boolean);
  const table = (rows, tick) => `<div class="scroll" style="max-height:34vh"><table><tbody>${rows.map(x => `<tr><td>${tick ? `<input type="checkbox" data-new="${list.indexOf(x)}" ${x.on ? "checked" : ""} aria-label="${esc(tr("Include {0}", N.sp(x.d.species)))}">` : ""}</td><td>${face(x.d.species, "s", x.d.shiny, x.d.costume)}</td><td><span class="name">${esc(N.sp(x.d.species))}</span> ${sex(x.d.gender)} <span class="small muted">${tr("Lv {0}", x.d.level)}${x.d.alpha ? " · " + tr("Alpha") : ""}${x.d.shiny ? " · " + tr("Shiny") : ""}</span></td><td>${strip(x.d.ivs, is31)}</td><td>${esc(N.nt(x.d.nature))}</td><td class="small">${x.other ? tr("Already under {0}", esc(x.other)) : esc(x.diff.join(", ") || x.d.moves.map(N.mv).join(", "))}</td></tr>`).join("")}</tbody></table></div>`;
  open_(`<div class="stack"><h2>${tr("{0} Pokémon in the game's export", count(list.length))}</h2>
   ${r.skipped.length ? `<p class="error">${tr("Couldn't read {0}: {1}", r.skipped.length, esc(r.skipped.join(", ")))}</p>` : ""}
   ${news.length ? `<h3>${tr("New: {0}", news.length)}</h3>${table(news, true)}` : ""}${changed.length ? `<h3>${tr("Changed since last time: {0}", changed.length)}</h3>${table(changed)}` : ""}
   ${rest ? `<p>${tr("Already in your list with the same details: {0}", rest)}</p>` : ""}
   ${gone.length ? `<details><summary>${tr("In your list but not in this file: {0}", gone.length)}</summary><p class="small">${tr("They may be in your Account Box, which the game leaves out. If you bred, sold or released them, tick this to clear them from your list.")}</p><label class="check"><input type="checkbox" id="gone"> ${trn(gone.length, "Remove it from my list", "Remove all {0} from my list")}</label><p class="small muted">${esc(gone.map(p => `${N.sp(p.species)} (${p.nature ? N.nt(p.nature) : tr("nature unknown")}, ${tr("Lv {0}", p.level ?? "?")})`).join(", "))}</p></details>` : ""}
   ${names.length ? `<label>${tr("What is this character called in the game?")}<select id="own">${options([["", tr("Not sure")], ...names.map(n => [n, n])], own)}</select></label><p class="small muted">${tr("These are the OT names on its Pokémon. Raids need Pokémon with this character's own OT.")}</p>` : ""}
   <p class="small muted">${tr("Your own marks, like Keep and Raids, stay as they are.")}</p>
   <p class="error" id="err"></p><div class="row"><button class="btn" data-close>${tr("Cancel")}</button><button class="btn go" id="save">${tr("Save to {0}", esc(account(acc)))}</button></div></div>`, true);
  $$("[data-new]").forEach(b => b.onchange = () => { list[+b.dataset.new].on = b.checked; });
  $("#save").onclick = async () => { $("#save").disabled = true; try { state = await api("import-export", { account_id: acc, ot: $("#own")?.value, gone: $("#gone")?.checked ? gone.map(p => p.id) : [], pokemon: list.filter(x => x.p || x.on).map(x => ({ ...x.d, id: x.p?.id })) }); dlg.close(); toast(tr("Saved")); lastPlan = null; filter.account = String(acc); boxView(); } catch (e) { $("#err").textContent = e.message; $("#save").disabled = false; } };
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
  $("#read").innerHTML = `<div class="who row">${face(p.species, "", p.shiny, p.costume)}<div><span class="name">${esc(N.sp(p.species))}</span> ${sex(p.gender)} ${p.alpha ? MARK : ""}${p.shiny ? STAR : ""}<div class="small muted">Level ${p.level ?? "?"}${n.box ? ` · ${esc(n.box)}` : ""}</div></div></div>${strip(p.ivs, is31, true)}
    <p class="small"><b>${esc(p.nature || "Nature?")}</b> · ${esc(p.ability || "Ability?")} ${p.hidden ? GEM : ""}</p><p class="small muted">${esc(p.moves.join(", "))}</p>${n.unsure.length ? `<span class="chip item">Check ${esc(n.unsure.join(", "))}</span>` : ""}`;
  $("#caught").insertAdjacentHTML("afterbegin", j.last.filter(m => m.id > watch.top).reverse().map(m => face(m.species, "s", m.shiny, m.costume)).join("")); watch.top = j.seen;
  while ($("#caught").children.length > 40) $("#caught").lastChild.remove();
}
function review(found, acc, failed, missed) {
  const draw = () => {
    const n = found.filter(r => r.on).length, bad = found.filter(r => r.on && r.unsure.length).length;
    open_(`<div class="stack"><h2>Check these ${found.length} Pokémon</h2><p>Compare them with the game before saving. A wrong IV makes a plan that won't work.${bad ? ` <b>${bad} need${bad === 1 ? "s" : ""} something filled in.</b>` : ""}</p>${failed.length ? `<p class="error">${esc(failed.join(" "))}</p>` : ""}${missed.length ? `<p class="error">Skipped ${missed.length}, so record these again: ${esc(missed.map(m => `${m.box} ${m.slot}`).join("; "))}</p>` : ""}
     <div class="scroll" style="max-height:55vh"><table><tbody>${found.map((r, i) => `<tr class="${r.on ? "" : "off"}"><td><input type="checkbox" data-on="${i}" ${r.on ? "checked" : ""} aria-label="Include ${esc(N.sp(r.draft.species))}"></td><td>${face(r.draft.species, "s", r.draft.shiny, r.draft.costume)}</td><td><span class="name">${esc(r.draft.species || "Unknown")}</span> ${sex(r.draft.gender)} <span class="small muted">Lv ${r.draft.level ?? "?"}${r.draft.alpha ? " · Alpha" : ""}${r.draft.shiny ? " · Shiny" : ""}${r.box ? ` · ${esc(r.box)}, ${esc(r.slot)}` : ""}</span></td><td>${strip(r.draft.ivs, is31)}</td><td>${esc(N.nt(r.draft.nature))}</td><td>${esc(N.ab(r.draft.ability))}</td><td class="small">${esc(r.draft.moves.join(", "))}</td>
     <td class="small">${r.dup ? "Already in your list" : r.shared ? `Shared Account Box, already under ${esc(account(r.shared))}` : r.unsure.length ? `<span class="chip item">Check ${esc(r.unsure.join(", "))}</span>` : r.frames === 1 ? "Seen briefly" : ""}</td><td><button class="btn link" data-fix="${i}">Edit</button> <button class="btn link" data-see="${i}">See image</button></td></tr>`).join("")}</tbody></table></div>
     <p class="small muted">Shiny and Alpha are read from the game. Use Edit to tick Keep on any you never want used for breeding.</p>
     <p class="error" id="err"></p><div class="row"><button class="btn" data-close>Discard</button><button class="btn go" id="save" ${n ? "" : "disabled"}>Save ${n} to ${esc(account(acc))}</button></div></div>`, true);
    $$("[data-on]").forEach(b => b.onchange = () => { found[+b.dataset.on].on = b.checked; draw(); });
    $$("[data-fix]").forEach(b => b.onclick = () => { const r = found[+b.dataset.fix]; form({ ...r.draft, account_id: acc }, { title: "Correct this Pokémon", unsure: r.unsure, save: d => { r.draft = d; r.unsure = []; r.on = true; draw(); } }); $("[data-close]", dlg).onclick = draw; });
    $$("[data-see]").forEach(b => b.onclick = () => { const r = found[+b.dataset.see]; open_(`<div class="stack"><h2>${esc(N.sp(r.draft.species))}</h2><img src="${esc(r.shot)}" alt="The frame this was read from" style="max-width:100%;border-radius:8px"><div>${strip(r.draft.ivs, is31, true)}</div><button class="btn" id="back">Back to the list</button></div>`, true); $("#back").onclick = draw; });
    $("#save").onclick = async () => { try { state = await api("pokemon-batch", { account_id: acc, pokemon: found.filter(r => r.on).map(r => r.draft) }); dlg.close(); toast("Saved"); lastPlan = null; filter.account = String(acc); boxView(); } catch (e) { $("#err").textContent = e.message; } };
  };
  draw();
}

/* ----------------------------------------------------------------- start */
$$("[data-tr]").forEach(el => { el.textContent = tr(el.textContent); });
$("#lang").innerHTML = options(Object.entries(LANGS), LANG); $("#lang").setAttribute("aria-label", tr("Language"));
$("#lang").onchange = e => { localStorage.setItem("lang", e.target.value); location.reload(); };
const systemDark = matchMedia("(prefers-color-scheme: dark)");
const isDark = () => (document.documentElement.dataset.theme || (systemDark.matches ? "dark" : "light")) === "dark";
const themeLabel = () => { $("#theme").textContent = isDark() ? tr("Light mode") : tr("Dark mode"); };
$("#theme").onclick = () => { const t = isDark() ? "light" : "dark"; document.documentElement.dataset.theme = t; localStorage.setItem("theme", t); themeLabel(); };
systemDark.onchange = themeLabel; themeLabel();
/* Asks GitHub once a day for the newest version's number. Nothing about the player or their list is sent. */
const newer = (a, b) => { const x = a.split(".").map(Number), y = b.split(".").map(Number); for (let i = 0; i < Math.max(x.length, y.length); i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0); return false; };
async function news() {
  if (!state.version || PANEL) return;
  let n = saved.news || {};
  if (!(Date.now() - n.at < 864e5 && Date.now() >= n.at)) {
    try {
      const r = await fetch("https://api.github.com/repos/nothing17777/pokemmo-breeder/releases/latest"), v = r.ok && /^v?(\d+(?:\.\d+)*)$/.exec((await r.json()).tag_name);
      if (!v) return;
      remember({ news: n = Object.assign({}, n, { at: Date.now(), version: v[1] }) });
    } catch { return; }
  }
  if (!newer(n.version, state.version) || n.skip === n.version) return;
  const get = `<a href="https://github.com/nothing17777/pokemmo-breeder/releases/latest" target="_blank" rel="noopener">${tr("Get the new version")}</a>`;
  $("#news").innerHTML = `<div class="banner" role="status"><span>${tr("Version {0} is out. You have {1}. Your list stays when you update.", n.version, state.version)}</span>${state.can_update ? `<button class="btn" id="news-get">${tr("Update now")}</button>` : get}<button class="btn link" id="news-skip" style="color:inherit">${tr("Not now")}</button></div>`;
  $("#news-skip").onclick = () => { remember({ news: Object.assign({}, n, { skip: n.version }) }); $("#news").innerHTML = ""; };
  if (state.can_update) $("#news-get").onclick = () => update(get);
}
/* The app downloads the new version, checks it, swaps itself and opens again. See app/update.py. */
async function update(get) {
  const box = $("#news .banner");
  try {
    let u = await api("update", {});
    box.innerHTML = `<span id="news-at">${tr("Downloading the new version…")}</span>`;
    while (u.state === "loading") {
      if (u.total) $("#news-at").textContent = u.done < u.total ? tr("Downloading the new version: {0}%", Math.floor(100 * u.done / u.total)) : tr("Putting the new version in place…");
      await new Promise(r => setTimeout(r, 400));
      u = await api("update");
    }
    if (u.state !== "ready") throw Error(msg(u.error));
    $("#news-at").textContent = tr("Done. The app closes and opens again by itself.");
    if (u.quit) setTimeout(() => { location.href = "breeder-quit:"; }, 900);
  } catch (e) { box.innerHTML = `<span>${esc(e.message)}</span>${get}`; }
}
function go(t) { tab = t; remember({ tab }); $$("#tabs button").forEach(b => b.dataset.tab === t ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current")); ({ plan: planView, sweep: sweepView, alpha: sweepView, costume: sweepView, shiny: shinyView, pair: pairView, raids: raidsView, box: boxView })[t](); }
(async () => {
  try {
    [ref, state, colours] = await Promise.all([api("reference"), api("state"), fetch("pokemon/colours.json").then(r => r.ok ? r.json() : {}).catch(() => ({}))]);
    ref.species.forEach(s => species[s.name] = s);
    $("#dl-species").innerHTML = options(ref.species.map(s => N.sp(s.name))); $("#dl-moves").innerHTML = options(ref.moves.map(N.mv));
    $$("#tabs button").forEach(b => b.onclick = () => go(b.dataset.tab));
    go(["plan", "sweep", "alpha", "shiny", "costume", "pair", "raids", "box"].includes(saved.tab) && !PANEL ? saved.tab : PANEL ? "box" : "plan");
    syncWatch(); news();
  } catch (e) { $("#main").innerHTML = `<p class="error">${esc(e.message)}</p>`; }
})();
