"use strict";
/* The list updating itself after each export (app/sync.py), and the small panel that floats over the game (?panel).
*/
const PANEL = new URLSearchParams(location.search).has("panel");
if (PANEL) document.documentElement.classList.add("panel-mode");
function updateText(u) {
  const n = l => number(l.length);
  return [u.hatched.length && tr("{0} hatched", n(u.hatched)), u.caught.length && tr("{0} caught", n(u.caught)), u.got.length && tr("{0} traded or bought", n(u.got)), u.evolved.length && tr("{0} evolved", n(u.evolved)), u.moved.length && tr("{0} moved here", n(u.moved)), u.back.length && tr("{0} back", n(u.back)),
    u.bred.length && tr("{0} probably bred away", n(u.bred)), u.gone.length && tr("{0} gone", n(u.gone)), u.changed && tr("{0} leveled up or changed", number(u.changed))].filter(Boolean).join(", ") || tr("nothing changed");
}
function updateDetails(u) {
  const each = l => { const n = {}; l.forEach(x => n[x] = (n[x] || 0) + 1); return Object.entries(n).map(([x, k]) => esc(x) + (k > 1 ? ` ×${k}` : "")).join(", "); };
  return [[tr("Hatched"), u.hatched.map(N.sp)], [tr("Caught"), u.caught.map(N.sp)], [tr("Traded or bought"), u.got.map(N.sp)], [tr("Evolved"), u.evolved.map(([a, b]) => `${N.sp(a)} → ${N.sp(b)}`)], [tr("Moved here"), u.moved.map(([n, from]) => tr("{0} from {1}", N.sp(n), from))], [tr("Back"), u.back.map(N.sp)],
    [tr("Probably used for breeding"), u.bred.map(N.sp)], [tr("Gone from this character"), u.gone.map(N.sp)]].filter(([, l]) => l.length).map(([t, l]) => `<li><b>${t}:</b> ${each(l)}</li>`).join("") + (u.unread ? `<li class="error">${tr("Couldn't read some Pokémon ({0}). They were left as they were.", number(u.unread))}</li>` : "");
}
const ago = at => { const m = Math.max(0, Math.round((Date.now() / 1000 - at) / 60)); return m < 1 ? tr("just now") : m < 60 ? trn(m, "{0} minute ago", "{0} minutes ago") : m < 1440 ? trn(Math.round(m / 60), "{0} hour ago", "{0} hours ago") : trn(Math.round(m / 1440), "{0} day ago", "{0} days ago"); };
let syncSeen = null, syncNow = null;
/* The part of My Pokémon about updates. Called by boxView. */
function syncBox() {
  const el = $("#sync"); if (!el || !state.auto) return;
  const p = syncNow?.pending, last = state.updates[0], lost = state.missing.filter(m => !filter.account || m.account_id == filter.account);
  el.innerHTML = `${p ? `<div class="banner"><h3 style="margin:0 0 6px">${tr("Whose Pokémon are these?")}</h3><p>${tr("There's a new export with {0} Pokémon. Which character were you playing?", number(p.count))}${p.names.length ? ` ${tr("Most common OT: {0}.", esc(p.names[0]))}` : ""}</p><div class="chips">${state.accounts.map(a => `<button class="btn" data-whose="${a.id}">${a.id === p.best ? tr("{0} (likely)", esc(a.name)) : esc(a.name)}</button>`).join("")}<button class="btn" id="whose-new">${tr("A new character")}</button><button class="btn link" id="whose-skip" style="color:inherit">${tr("Skip it")}</button></div></div>` : ""}
   ${syncNow?.error ? `<p class="error">${esc(msg(syncNow.error))}</p>` : ""}
   <div class="syncline small">${last ? `<details><summary>${esc(account(last.account_id))}, ${ago(last.at)}: ${last.undone ? tr("undone") : updateText(last)}</summary><ul>${updateDetails(last) || `<li>${tr("Your list was already up to date.")}</li>`}</ul>${last.undone ? "" : `<button class="btn link" id="sync-undo">${tr("Undo this update")}</button>`}</details>` : `<span class="muted">${tr("Updates itself after each dump in the game")}</span>`}</div>
   ${lost.length ? `<details class="panel" id="lost"><summary>${tr("Not in the last dump: {0}", number(lost.length))}</summary><p class="small" style="margin-top:8px">${tr("Bred, traded, sold, released or in your Account Box, which the dump leaves out. Plans don't use them. If one turns up in another character's dump, it moves there by itself.")}</p>
    <ul class="lost">${lost.map(m => `<li><label class="check"><input type="checkbox" data-lost="${m.id}">${face(m.species, "s", m.shiny, m.costume)}<span><b>${esc(N.sp(m.species))}</b> ${sex(m.gender)} <span class="small muted">${m.level ? tr("Lv {0}", m.level) + ", " : ""}${esc(account(m.account_id))}${m.away === "bred" ? ", " + tr("probably used for breeding") : ""}</span></span></label></li>`).join("")}</ul>
    <div class="row"><button class="btn link" id="lost-all">${tr("Select all")}</button><button class="btn" id="lost-box">${tr("In my Account Box")}</button><button class="btn danger" id="lost-del">${tr("Forget them")}</button></div></details>` : ""}`;
  const act = async (path, body) => { try { state = await api(path, body); syncNow = await api("sync"); syncSeen = syncNow.version; lastPlan = null; if (PANEL) dlg.close(); boxView(); } catch (e) { toast(e.message); } };
  $$("[data-whose]", el).forEach(b => b.onclick = () => act("sync-answer", { key: p.key, account_id: +b.dataset.whose }));
  if (p) { $("#whose-skip").onclick = () => act("sync-answer", { key: p.key });
    $("#whose-new").onclick = () => { open_(`<form class="stack"><h2>${tr("A new character")}</h2><label>${tr("Its name")}<input id="who-name" maxlength="40" value="${esc(p.names[0])}"></label><p class="error" id="err"></p><div class="row"><button type="button" class="btn" data-close>${tr("Cancel")}</button><button class="btn go">${tr("Save")}</button></div></form>`);
      $("form", dlg).onsubmit = async e => { e.preventDefault(); try { state = await api("sync-answer", { key: p.key, name: $("#who-name").value.trim() || " " }); syncNow = await api("sync"); syncSeen = syncNow.version; dlg.close(); boxView(); } catch (x) { $("#err").textContent = x.message; } }; }; }
  if ($("#sync-undo")) $("#sync-undo").onclick = () => ask(tr("Undo this update?"), tr("Your list goes back to how it was before it. Nothing changes in the game."), tr("Undo"), async () => { state = await api("sync-undo", { id: last.id }); lastPlan = null; boxView(); });
  if (lost.length) {
    const picked = () => $$("[data-lost]", el).filter(b => b.checked).map(b => +b.dataset.lost), need = fn => () => { const ids = picked(); ids.length ? fn(ids) : toast(tr("Tick some first")); };
    $("#lost-all").onclick = () => $$("[data-lost]", el).forEach(b => { b.checked = true; });
    $("#lost-box").onclick = need(ids => act("missing", { ids, still: true }));
    $("#lost-del").onclick = need(ids => ask(tr("Forget {0} Pokémon?", number(ids.length)), tr("This removes them from this app for good. Nothing changes in the game."), tr("Forget"), async () => { state = await api("missing", { ids }); boxView(); }));
  }
}
/* My Pokémon in the panel: made for a quick look while playing. */
const PANEL_TABS = { box: tr("Pokémon"), plan: tr("Plan"), sweep: tr("Can breed"), pair: tr("Pair") };
if (PANEL) for (const [k, n] of Object.entries(PANEL_TABS)) { const b = document.querySelector(`#tabs [data-tab="${k}"]`); b.removeAttribute("data-tr"); b.textContent = n; }
function panelBox() {
  evolved.ids = new Set(Object.values(species).map(s => s.from).filter(Boolean));
  const on = filter.kinds.length + filter.types.length + Object.keys(MORE).filter(k => filter[k]).length + Object.keys(filter.ivs).length, u = state.updates[0], lost = state.missing.length;
  $("#main").innerHTML = `<div class="p-top"><input id="q" type="search" placeholder="${tr("Search name, nature, ability, move or OT")}" aria-label="${tr("Search")}" value="${esc(filter.text)}"><button class="btn" id="p-filter">${tr("Filter")}${on ? ` (${on})` : ""}</button><button class="btn" id="p-menu" aria-label="${tr("More")}" title="${tr("More")}">•••</button>
    <div class="p-pair"><select id="p-acc" aria-label="${tr("Account")}">${options(state.accounts.map(a => [a.id, `${a.name} (${number(state.pokemon.filter(p => p.account_id === a.id).length)})`]), filter.account, `${tr("All accounts")} (${number(state.pokemon.length)})`)}</select><select id="p-sort" aria-label="${tr("Sort by")}">${options(Object.entries(SORTS).map(([k, v]) => [k, v[0]]), filter.sort)}</select></div></div>
   <div class="chips" id="active"></div><div id="p-ask"></div>
   <div class="p-news"><button id="p-last">${syncNow?.error ? `<span class="error">${esc(msg(syncNow.error))}</span>` : u ? `<b>${esc(account(u.account_id))}</b> ${u.undone ? tr("undone") : updateText(u)}, ${ago(u.at)}` : tr("Updates itself after each dump in the game")}</button>${lost ? `<button id="p-lost">${tr("{0} missing", number(lost))}</button>` : ""}</div>
   <div id="p-rows"></div>`;
  $("#q").oninput = e => { filter.text = e.target.value; filter.show = 60; panelRows(); };
  $("#p-acc").onchange = e => { filter.account = e.target.value; filter.show = 60; panelRows(); };
  $("#p-sort").onchange = e => { filter.sort = e.target.value; panelRows(); };
  $("#p-filter").onclick = panelFilter; $("#p-menu").onclick = panelMenu;
  $("#p-last").onclick = panelNews; if (lost) $("#p-lost").onclick = panelNews;
  if (syncNow?.pending) { $("#p-ask").innerHTML = `<div class="banner" style="padding:12px 14px;margin-bottom:10px"><b>${tr("New dump: whose Pokémon are these?")}</b> <button class="btn" id="p-whose" style="margin-top:6px">${tr("Choose")}</button></div>`; $("#p-whose").onclick = panelNews; }
  panelRows();
}
function panelRows() {
  active();
  const list = matches();
  $("#p-rows").innerHTML = list.length ? `<div class="p-count"><span>${tr("{0} Pokémon", number(list.length))}</span><span class="p-ivs head">${SHORT.map(s => `<span>${esc(s)}</span>`).join("")}</span></div>${filter.kinds.includes("material") ? `<p class="muted small">${tr("Plans may use these up. Everything else is protected or can't breed.")}</p>` : ""}<div class="p-list">${list.slice(0, filter.show).map(p => `<details data-p="${p.id}"><summary>${face(p.species, "", p.shiny, p.costume)}<span class="who"><span class="name">${esc(N.sp(p.species))} ${sex(p.gender)}${p.shiny ? " " + STAR : ""}${p.alpha ? " " + MARK : ""}${p.hidden ? " " + GEM : ""}${p.costume ? " " + worn(p).trim() : ""}</span><span class="sub">${[p.level && tr("Lv {0}", p.level), N.nt(p.nature), p.ability && N.ab(p.ability)].filter(Boolean).map(esc).join(" · ")}</span>${why(p) ? `<span class="chips p-why">${why(p)}</span>` : ""}</span><span class="p-ivs">${p.ivs.map(v => `<i class="${v === 31 ? "hit" : ""}">${v ?? "–"}</i>`).join("")}</span></summary></details>`).join("")}</div>${list.length > filter.show ? `<div style="text-align:center;margin-top:12px"><button class="btn" id="load">${tr("Show more")}</button></div>` : ""}`
    : `<p class="muted">${state.pokemon.length ? tr("No Pokémon match.") : tr("No Pokémon yet. In the game, run Settings, Utilities, Dump Moddable Resources with Possessed Pokémon ticked, and they show up here.")}</p>`;
  if ($("#load")) $("#load").onclick = () => { filter.show += 120; panelRows(); };
  $$("[data-p]").forEach(d => d.ontoggle = () => { if (!d.open || d.children.length > 1) return;
    const p = state.pokemon.find(x => x.id === +d.dataset.p); if (!p) return;
    d.insertAdjacentHTML("beforeend", `<div class="p-more"><p>${p.moves.length ? esc(p.moves.map(N.mv).join(", ")) : tr("No moves listed")}</p><p class="muted">${esc(account(p.account_id))}${p.ot ? (ownOT(p) ? `, <b class="own">${tr("Own OT")}</b> (${esc(p.ot)})` : `, ${tr("OT {0}", esc(p.ot))}`) : ""}${p.evs?.some(v => v) ? `<br>EVs ${p.evs.map((v, i) => v ? `${v} ${esc(SHORT[i])}` : "").filter(Boolean).join(" / ")}` : ""}</p>${tags(p) ? `<div class="chips">${tags(p)}</div>` : ""}<div class="row"><button class="btn">${tr("Edit")}</button></div></div>`);
    $(".p-more .btn", d).onclick = () => form(p, { id: p.id, title: tr("Edit {0}", N.sp(p.species)) }); });
}
/* All the filters of the full page. The list behind the window follows along. */
function panelFilter() {
  const inside = ["nature", "gender", "perfect", "zero", "evs", "ability", "move", "moveType", "group", "stage", "from", "to"].some(k => filter[k]) || Object.keys(filter.ivs).length;
  open_(`<div class="stack p-filters"><div class="row between"><h2>${tr("Filter")}</h2><span class="muted small" id="p-found" role="status"></span></div>
   <div class="chips">${kindButtons(k => k[0] && COMMON.includes(k[0]))}</div>
   <fieldset><legend>${tr("Raid Pokémon by training left")}</legend><div class="chips">${kindButtons(k => k[3] === "train")}</div></fieldset>
   <fieldset><legend>${tr("High enough level for")}</legend><div class="chips">${TIERS.map(([n, from]) => `<button class="pick" data-kind="tier${n}" aria-pressed="${filter.kinds.includes("tier" + n)}">${tr("{0}★ raids", n)} <span class="lv">${tr("Lv {0}", from + (from < 100 ? "+" : ""))}</span></button>`).join("")}</div></fieldset>
   <fieldset><legend>${tr("Is this type, or knows a strong move of it")}</legend><div class="chips types">${TYPES.map(t => `<button class="pick type" data-type="${t}" aria-pressed="${filter.types.includes(t)}"><i class="t-${t}"></i>${N.ty(t)}</button>`).join("")}</div></fieldset>
   <fieldset><legend>${tr("Also")}</legend><div class="chips">${kindButtons(k => k[0] && !["tier", "train"].includes(k[3]) && !COMMON.includes(k[0]))}</div></fieldset>
   <label>${tr("OT")}<select data-more="ot">${options([...state.accounts.filter(a => a.ot).map(a => [a.ot, plainName(a.ot) === plainName(a.name) ? a.name : `${a.name} (${a.ot})`]), ["other", tr("Someone else's")], ["none", tr("Not known")]], filter.ot, tr("Anyone's"))}</select></label>
   <details ${inside ? "open" : ""}><summary>${tr("IVs, nature, moves, ability, level and more")}</summary><div style="margin-top:12px">${filterFields()}</div></details>
   <div class="row between p-foot"><button class="btn link" id="p-clear">${tr("Clear all")}</button><button class="btn go" data-close>${tr("Show them")}</button></div></div>`);
  const flip = (l, v) => l.includes(v) ? l.filter(x => x !== v) : [...l, v], redo = () => { filter.show = 60; panelBox(); $("#p-found").textContent = tr("{0} Pokémon", number(matches().length)); };
  $$("[data-kind]", dlg).forEach(b => b.onclick = () => { filter.kinds = flip(filter.kinds, b.dataset.kind); b.setAttribute("aria-pressed", filter.kinds.includes(b.dataset.kind)); redo(); });
  $$("[data-type]", dlg).forEach(b => b.onclick = () => { filter.types = flip(filter.types, b.dataset.type); b.setAttribute("aria-pressed", filter.types.includes(b.dataset.type)); redo(); });
  $$("[data-more]", dlg).forEach(i => i.oninput = () => { filter[i.dataset.more] = i.value.trim(); redo(); });
  $$("[data-fiv]", dlg).forEach(i => i.oninput = () => { const v = parseInt(i.value); v >= 1 && v <= 31 ? filter.ivs[i.dataset.fiv] = v : delete filter.ivs[i.dataset.fiv]; redo(); });
  $("#p-clear").onclick = () => { Object.assign(filter, NO_FILTER()); panelBox(); panelFilter(); };
  redo();
}
/* Everything else the full page has: adding, importing, accounts, looks and language. */
function panelMenu() {
  const id = +filter.account, one = (k, t, c = "") => `<button class="btn ${c}" data-do="${k}">${t}</button>`;
  open_(`<div class="stack"><h2>${tr("More")}</h2><div class="p-menu">${one("import", tr("Import from game"))}${one("add", tr("Add by hand"))}${one("acc", tr("Add account"))}${id ? one("edit", tr("Edit {0}", esc(account(id)))) + one("del", tr("Delete {0}", esc(account(id))), "danger") : ""}${one("theme", $("#theme").textContent)}</div>
   ${id ? "" : `<p class="small muted">${tr("To rename or delete an account, pick it in the list of accounts first.")}</p>`}<label>${tr("Language")}<select id="p-lang">${options(Object.entries(LANGS), LANG)}</select></label><button class="btn" data-close>${tr("Close")}</button></div>`);
  const run = { import: () => needAccount(importer), add: () => needAccount(() => form({ account_id: id || state.accounts[0].id })), acc: () => nameAccount(), edit: () => nameAccount(id), theme: () => { $("#theme").click(); dlg.close(); },
    del: () => { const n = state.pokemon.filter(p => p.account_id === id).length; ask(tr("Delete {0}?", account(id)), n ? tr("This also removes its {0} Pokémon from this app. Nothing changes in the game.", count(n)) : tr("It has no Pokémon in it."), tr("Delete account"), async () => { state = await api("delete-account", { id }); filter.account = ""; lastPlan = null; boxView(); }); } };
  $$("[data-do]", dlg).forEach(b => b.onclick = () => run[b.dataset.do]());
  $("#p-lang").onchange = e => { localStorage.setItem("lang", e.target.value); location.reload(); };
}
/* The last update, the missing ones and "whose are these?", in a window of their own. */
function panelNews() { open_(`<div class="stack"><h2>${tr("Updates")}</h2><div id="sync"></div><button class="btn" data-close>${tr("Close")}</button></div>`); syncBox(); $$("#sync .syncline details, #lost", dlg).forEach(d => { d.open = true; }); }
/* Looks for news every few seconds. A plan or a half-filled form on screen is left alone. */
async function syncWatch() {
  if (!state.auto) return;
  try {
    const s = await api("sync");
    if (syncSeen !== null && s.version !== syncSeen) {
      const before = state.updates[0]?.id; state = await api("state"); syncNow = s; lastPlan = null;
      const u = state.updates[0]; if (s.pending) toast(tr("New dump: whose Pokémon are these?")); else if (s.error) toast(msg(s.error)); else if (u && u.id !== before) toast(`${account(u.account_id)}: ${updateText(u)}`);
      if (tab === "box" && !dlg.open) { const q = document.activeElement?.id === "q" && $("#q").selectionStart, y = scrollY; boxView(); if (q !== false) { $("#q").focus(); $("#q").setSelectionRange(q, q); } scrollTo(0, y); }
    } else if (syncSeen === null) { syncNow = s; if (tab === "box" && !dlg.open && (s.pending || s.error)) boxView(); }
    syncSeen = s.version;
  } catch {}          // the app is closing or the Mac just woke up; the next look will tell
  setTimeout(syncWatch, 2000);
}
