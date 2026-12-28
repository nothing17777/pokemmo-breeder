"use strict";
/* The Raids tab: each raid's guide with the player's own Pokémon filled in. The matching is in app/raids.py.
   Its texts are only in English for now, so the languages test leaves this file out. */
let raidData = null, raidTurn = 0;
const RAID_KINDS = [["permanent", "Open all year"], ["Christmas event", "Christmas", "2026-12-25", "2027-01-08"], ["Lunar New Year event", "Lunar New Year"], ["Halloween event", "Halloween"]];
const raidOn = ([, , from, to]) => { const now = new Date().toLocaleDateString("en-CA"); return !!from && now >= from && now <= to; };
/* What a place in the team is called: the guide's Pokémon, or in the smaller event raids a job. */
const placeName = b => b.species ? N.sp(b.species) : b.job;
const raidKey = r => r.name + "|" + r.strategy;
const raidStars = n => `<span class="rstars" role="img" aria-label="${n} stars">${"★".repeat(n)}</span>`;
const listed = (a, or = "or") => a.length > 1 ? `${a.slice(0, -1).join(", ")} ${or} ${a.at(-1)}` : a[0] || "";
const chosenAt = place => place.found.find(c => c.id === place.use);
const done = c => c && (c.status === "ready" || c.status === "picked");
const usable = c => done(c) || c?.status === "near";
const nearIn = t => t.places.filter(p => chosenAt(p)?.status === "near").length;
const readyIn = t => t.places.filter(p => done(chosenAt(p))).length;
const workIn = t => t.places.filter(p => chosenAt(p)?.status === "work").length;
const progress = t => `${nearIn(t) ? `, ${nearIn(t)} close enough` : ""}${workIn(t) ? `, ${workIn(t)} in progress` : ""}`;
const complete = (r, t) => readyIn(t) + nearIn(t) === 6 && legal(r, t);
const legal = (r, t) => !t.who || t.own >= r.own;
const bestTeam = r => r.teams.map((t, i) => ({ t, i })).sort((a, b) => legal(r, b.t) - legal(r, a.t) || readyIn(b.t) + nearIn(b.t) - readyIn(a.t) - nearIn(a.t) || readyIn(b.t) - readyIn(a.t) || workIn(b.t) - workIn(a.t))[0].i;
const raidPicks = () => saved.raidPicks || {};
/* The picture is made from the player's own game; without it the name is enough. */
const itemName = i => (i === "Any" || i === "No item" ? "" : `<img class="ritem" src="pokemon/item-${i.toLowerCase().replaceAll(" ", "-")}.png" alt="" onerror="this.remove()">`) + esc(N.it(i));
const abilityName = (a, n) => esc(N.ab(a)) + (species[n]?.hidden === a && !species[n].abilities.includes(a) ? ` ${GEM}` : "");
const spread = e => ref.stats.filter(s => e[s]).map(s => `${e[s]} ${SHORT[ref.stats.indexOf(s)]}`).join(" / ");
const wantIV = ([lo, hi]) => hi === 31 ? lo === 31 ? "31" : lo + "+" : lo === hi ? String(lo) : `${lo}–${hi}`;
const wantIVs = b => ref.stats.filter(s => b.ivs?.[s]).map(s => `${wantIV(b.ivs[s])} ${SHORT[ref.stats.indexOf(s)]}`).join(", ");
/* A long list of natures, said the short way. */
function wantNature(list) {
  if (!list?.length) return "";
  const stat = s => SHORT[ref.stats.indexOf(s)], ups = new Set(list.map(n => ref.natures[n][0])), downs = new Set(list.map(n => ref.natures[n][1]));
  if (list.length < 7) return ups.size === 1 && list.length === 4 && !ups.has(null) ? `Any that raises ${stat([...ups][0])}` : listed(list.map(N.nt));
  const no = ref.stats.slice(1), up = no.filter(s => !ups.has(s)).map(stat), down = no.filter(s => !downs.has(s)).map(stat);
  return "Any that doesn't " + [up.length && "raise " + listed(up), down.length && "lower " + listed(down)].filter(Boolean).join(" or ");
}
const job = (t, b) => ({ train: () => `EV train ${SHORT[ref.stats.indexOf(t[1])]}`, level: () => `Level it to ${t[1]}${t[2] ? ` (now ${t[2]})` : ""}`, evolve: () => `Evolve it into ${N.sp(t[1])}`, evs: () => `EV train: ${(b.evs || []).map(spread).join(", or ")}`,
  teach: () => `Teach ${N.mv(t[1])}`, egg: () => `Get ${N.mv(t[1])} (egg move)`, learn: () => `Get ${N.mv(t[1])} (check in the game how it learns it)` })[t[0]]();
const differs = o => o[0] === "near" ? `${SHORT[ref.stats.indexOf(o[1])]} IV is ${o[2]}, not ${wantIV([o[3], o[4]])}: only slightly weaker` : o[0] === "iv" ? `${SHORT[ref.stats.indexOf(o[1])]} IV is ${o[2] ?? "unknown"}, the guide wants ${wantIV([o[3], o[4]])}` : o[0] === "nature" ? `${o[1] ? N.nt(o[1]) : "Unknown"} nature` : `Ability is ${o[1] ? N.ab(o[1]) : "unknown"}, and the right one can't be added`;
const STATUS = { ready: ["good", "Ready"], picked: ["good", "Your pick"], near: ["good", "Close enough"], work: ["", "In progress"], off: ["", "Not to the guide"] };
const stateChip = c => c ? `<span class="chip ${STATUS[c.status][0]}">${STATUS[c.status][1]}</span>` : `<span class="chip raid">Missing</span>`;
/* Which other position of the same raid it is already in, when all four go in together. */
const elsewhere = (r, pos, id) => r.together ? r.teams.findIndex((t, i) => i !== pos && t.places.some(p => p.use === id)) + 1 : 0;
const allReady = r => r.teams.reduce((n, t) => n + readyIn(t) + nearIn(t), 0);
const raider = id => state.accounts.find(a => a.id === id);
const ownFor = (p, who) => !!raider(who)?.ot && p.ot === raider(who).ot;

async function raidsView() {
  const turn = ++raidTurn;
  if (!raidData) $("#main").innerHTML = `<p class="muted">Checking your Pokémon against the raid guides…</p>`;
  if (saved.raidWho && !raider(saved.raidWho)) remember({ raidWho: null });
  try { const d = await api("raids", { picks: raidPicks(), character: saved.raidWho || null }); if (turn !== raidTurn || tab !== "raids") return; raidData = d.raids; raidData.boosters = d.boosters; }
  catch (e) { if (turn === raidTurn && tab === "raids") $("#main").innerHTML = `<p class="error">${esc(e.message)}</p>`; return; }
  const r = raidData.find(r => raidKey(r) === saved.raid);
  r ? raidPage(r) : raidList();
}
function openRaid(key, pos) { remember({ raid: key, raidPos: pos ?? null }); raidsView(); scrollTo(0, 0); }
const whoPicker = () => state.accounts.length < 2 ? "" : `<label class="rwho">Raid with<select id="r-who">${options([["", raidData[0].together ? "All four: a character for each position" : "Whoever suits each position best"], ...state.accounts.map(a => [a.id, a.name])], saved.raidWho || "")}</select></label>`;
function bindWho() { if ($("#r-who")) $("#r-who").onchange = e => { remember({ raidWho: +e.target.value || null }); raidsView(); }; }
const noOT = () => state.accounts.filter(a => !a.ot && (!saved.raidWho || a.id === saved.raidWho));

function raidList() {
  const main = raidData.filter((r, i) => raidData.findIndex(x => x.name === r.name && x.kind === r.kind) === i);
  const card = r => { const all = raidData.filter(x => x.name === r.name), top = all.sort((a, b) => readyIn(b.teams[bestTeam(b)]) - readyIn(a.teams[bestTeam(a)]))[0], i = bestTeam(top), t = top.teams[i];
    return `<button class="card" data-raid="${esc(raidKey(top))}"><div class="top tint" style="${tint(r.name)}"><span><span class="title">${esc(N.sp(r.name))}</span><br>${raidStars(r.stars)}</span>${face(r.name)}</div>
      <div class="body">${top.together ? `<div><b>${top.teams.every(t => complete(top, t)) ? "All four teams are ready" : `${allReady(top)} of 24 ready`}</b> for four players</div>` : ""}<div><b>${complete(top, t) ? top.together ? `Position ${i + 1} is ready` : "Your team is ready" : `${readyIn(t)} of 6 ready`}</b>${progress(t)}</div>
      <div class="small muted">${complete(top, t) ? "Position" : "Closest: position"} ${i + 1}${t.who ? ` with ${esc(account(t.who))}` : ""}</div>
      <div class="rbars" aria-hidden="true">${top.teams.map(t => `<span>${t.places.map(p => `<i class="${usable(chosenAt(p)) ? "on" : chosenAt(p)?.status === "work" ? "half" : ""}"></i>`).join("")}</span>`).join("")}</div>
      <div class="small muted">Level ${r.level} · ${r.own} with own OT</div></div></button>`; };
  $("#main").innerHTML = `<div class="stack"><div class="row between"><div><h2>Raids</h2><p style="margin:0">Pick a raid to see its team, which of your Pokémon fit, and what's left to do.</p></div>${whoPicker()}</div>
    ${state.pokemon.length ? "" : `<div class="banner"><h3 style="margin:0">Your list is empty</h3>The guides work without it. Add your Pokémon in My Pokémon to see which ones fit.</div>`}
    ${[...RAID_KINDS].sort((a, b) => raidOn(b) - raidOn(a)).map(k => `<div><h3 class="row">${k[1]}${raidOn(k) ? ` <span class="chip good">On now, until ${new Date(k[3] + "T12:00").toLocaleDateString("en", { month: "long", day: "numeric" })}</span>` : ""}</h3><div class="cards rcards">${main.filter(r => r.kind === k[0]).sort((a, b) => k[0] === "permanent" ? 0 : a.stars - b.stars).map(card).join("")}</div></div>`).join("")}
    ${buildNext()}
    <details class="panel" ${saved.raidSeen ? "" : "open"} id="r-how"><summary>How raids work</summary><div style="margin-top:12px">
      <div class="scroll"><table><thead><tr><th>Raid</th><th>Lowest level</th><th>Own OT needed</th></tr></thead><tbody>${[[3, 60, 1], [4, 75, "1, or 2 for a legendary"], [5, 95, 2], [6, 100, 4]].map(([s, l, o]) => `<tr><td>${raidStars(s)}</td><td>${l}</td><td>${o}</td></tr>`).join("")}</tbody></table></div>
      <ul class="tips"><li>Four players each bring six Pokémon. Agree who plays which position (1 to 4) before you start.</li>
      <li>No two of your six can be from the same family, and no two can hold the same item.</li>
      <li>Event raids open in steps: win all the 3★ ones to unlock 4★, and all of those to unlock the legendary.</li>
      <li>Your attackers want items that add damage: Choice Band or Specs, a Gem, Life Orb, or a Plate. Choice Scarf adds none, so only use it when a Pokémon has to move first.</li>
      <li>Own OT means the raiding character caught or hatched it. One traded over from your other character doesn't count, so hatch what you need on the character you raid with.</li>
      <li>After you catch a permanent raid's legendary, you can catch it again after 3 months. You can fight it for items every week.</li>
      <li>6★ raids need Mt. Silver unlocked. Permanent raids ask for a completed OT Pokédex.</li>
      <li>Raids change with game updates. Open the guide's link before you spend a lot on a team.</li></ul>
      <p class="small muted">To find players: <a href="https://discord.gg/c943jEUJY9" target="_blank" rel="noopener">Raids Den on Discord</a>. Rules from the <a href="https://pokemmo.shoutwiki.com/wiki/Raid" target="_blank" rel="noopener">PokeMMO wiki</a>.</p></div></details></div>`;
  remember({ raidSeen: true });
  $$("[data-raid]").forEach(b => b.onclick = () => openRaid(b.dataset.raid));
  $$("[data-next]").forEach(b => b.onclick = () => { const [k, p] = b.dataset.next.split("#"); openRaid(k, +p); });
  bindWho();
}
/* What isn't ready yet and gets used in the most places. */
function buildNext() {
  const all = {};
  raidData.filter((r, i) => r.kind === "permanent" && raidData.findIndex(x => x.name === r.name) === i).forEach(r => r.teams.forEach((t, i) => t.places.forEach((p, k) => {
    const c = chosenAt(p); if (usable(c)) return;
    const n = r.positions[i][k][c ? c.build : 0].species; if (!n) return; const x = all[n] ??= { n, uses: {}, count: 0, go: raidKey(r) + "#" + i, work: false };
    (x.uses[r.name] ??= []).push(i + 1); x.count++; x.work ||= c?.status === "work"; })));
  const top = Object.values(all).sort((a, b) => Object.keys(b.uses).length - Object.keys(a.uses).length || b.count - a.count).slice(0, 8);
  return top.length ? `<div><h3>Worth building next</h3><p class="small muted">You don't have these ready, and they're used in the most permanent raids.</p><div class="tiles rnext">${top.map(x => `<button class="tile tint" style="${tint(x.n)}" data-next="${esc(x.go)}">${face(x.n)}<b>${esc(N.sp(x.n))}</b><small>${Object.entries(x.uses).map(([r, p]) => `${esc(N.sp(r))} ${p.map(i => "P" + i).join(", ")}`).join("<br>")}</small>${x.work ? `<small><b>In progress</b></small>` : ""}</button>`).join("")}</div></div>` : "";
}

function raidPage(r) {
  const pos = Math.min(3, saved.raidPos ?? bestTeam(r)), t = r.teams[pos], other = raidData.filter(x => x.name === r.name), n = readyIn(t), me = raider(t.who);
  const move = t.places.map(chosenAt).filter(c => c && me && state.pokemon.find(p => p.id === c.id)?.account_id !== me.id).length;
  $("#main").innerHTML = `<section class="hero tint rhero" style="${tint(r.name)}"><div><button class="btn" id="r-back">← All raids</button><h2 style="margin-top:14px">${esc(N.sp(r.name))}</h2>
      <p>${raidStars(r.stars)} · ${esc(r.where)} · ${r.kind === "permanent" ? "open all year" : esc(r.kind)} · level ${r.level} · ${r.own} with your own OT</p>
      ${other.length > 1 ? `<div class="presets">${other.map(x => `<button class="preset" data-strat="${esc(raidKey(x))}" aria-pressed="${x === r}">${esc(x.strategy)}</button>`).join("")}</div>` : `<p><b>${esc(r.strategy)}</b></p>`}
      <p class="small">By ${esc(r.by)}. <a href="${esc(r.link)}" target="_blank" rel="noopener">Open the full guide</a></p></div><div class="art">${face(r.name)}</div></section>
   <div class="stack">${r.warning ? `<div class="banner need"><b>Before you build this:</b> ${esc(r.warning)}</div>` : ""}
    <div><div class="row between" style="margin-bottom:10px;align-items:end"><div><h3 style="margin:0">${r.together ? `Your four teams: ${allReady(r)} of 24 ready` : "Which position do you play?"}</h3>${r.together ? `<p class="small muted" style="margin:0">A different character for each position, and no Pokémon used twice.</p>` : ""}</div>${whoPicker()}</div>
    <div class="switch rpos">${r.teams.map((x, i) => `<button data-pos="${i}" aria-pressed="${i === pos}">Position ${i + 1}<small>${r.together ? `<b>${esc(account(x.who))}</b><br>` : ""}${readyIn(x)} of 6 ready${progress(x)}</small></button>`).join("")}</div>
    <div class="banner ${complete(r, t) ? "" : "need"}"><h3 style="margin:0">${complete(r, t) ? `This team is ready${progress(t) && ` (${progress(t).slice(2)})`}` : `${readyIn(t)} of 6 ready${progress(t)}`}</h3>
      ${me ? `<div>${saved.raidWho || r.together ? "Raiding with" : "Best with"} <b>${esc(me.name)}</b>${me.ot ? `: it needs ${r.own} own-OT Pokémon and has ${t.own}${t.own >= r.own ? "" : ". The game won't let this team in yet"}.` : ". Its OT name isn't set, so own-OT Pokémon can't be counted."}${move ? ` ${move} of the six ${move === 1 ? "is" : "are"} on another character, so trade ${move === 1 ? "it" : "them"} over first.` : ""}</div>` : noOT().length ? `<div>Set your characters' OT names by importing from the game, so this page can check the own-OT rule.</div>` : ""}${n < 6 && t.places.every(p => chosenAt(p) && !chosenAt(p).todo.length) ? `<div class="row" style="margin-top:12px"><button class="btn" id="r-won">I've won with this team</button></div>` : ""}</div></div>
    <div class="rteam">${t.places.map((p, k) => placeCard(r, pos, k, p, t.who)).join("")}</div>
    <p class="small muted">${r.event ? "Each Pokémon is for one turn, because most faint after attacking. Picks count the move, stats, nature, training and level. The items are our suggestion: the most damage for your strongest attackers, and never the same one twice." : "Gold IVs meet the guide. Where it says 31, a 30 is as good. 25 to 29 shows as close enough, except for Speed, which decides who moves first. Items aren't in the game's export, so check those yourself."}</p>
    <div class="panel"><h3>Turn by turn</h3><div class="scroll"><table class="rturns"><thead><tr><th>Turn</th>${[0, 1, 2, 3].map(i => `<th class="${i === pos ? "me" : ""}">${i === pos ? "You (P" + (i + 1) + ")" : "P" + (i + 1)}</th>`).join("")}${r.turns.some(x => x[4]) ? "<th>Boss HP and notes</th>" : ""}</tr></thead>
      <tbody>${r.turns.map((x, i) => `<tr><td class="num">${i + 1}${r.name === "Heatran" && i === 4 ? "+" : ""}</td>${x.slice(0, 4).map((m, j) => `<td class="${j === pos ? "me" : ""}">${esc(N.mv(m)) || "–"}</td>`).join("")}${r.turns.some(y => y[4]) ? `<td class="small">${esc(x[4])}</td>` : ""}</tr>`).join("")}</tbody></table></div></div>
    <div class="grid3"><div class="panel"><h3>What the boss does</h3><ul class="rmech">${r.mechanics.map(([hp, x]) => `<li><b class="num">${esc(hp)}</b><span>${esc(x)}</span></li>`).join("")}</ul>${r.boss_moves.length ? `<p class="small muted" style="margin:12px 0 0">Attacks: ${esc(r.boss_moves.map(N.mv).join(", "))}</p>` : ""}</div>
    ${r.notes?.length ? `<div class="panel"><h3>Good to know</h3><ul class="tips" style="margin:0">${r.notes.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}</div></div>`;
  if ($("#r-won")) $("#r-won").onclick = () => { const all = { ...raidPicks() }; t.places.forEach((p, k) => all[`${raidKey(r)}|${pos}|${k}`] = p.use); remember({ raidPicks: all }); raidsView(); };
  $("#r-back").onclick = () => openRaid(null);
  $$("[data-strat]").forEach(b => b.onclick = () => openRaid(b.dataset.strat, saved.raidPos));
  $$("[data-pos]").forEach(b => b.onclick = () => { remember({ raidPos: +b.dataset.pos }); raidPage(r); });
  $$("[data-all]").forEach(b => b.onclick = () => placeChoices(r, pos, +b.dataset.all, t.who));
  $$("[data-breed]").forEach(b => b.onclick = () => breedFor(r.positions[pos][+b.dataset.breed][+b.dataset.b]));
  bindWho();
}
const meets = (b, p) => (v, i) => { const w = b.ivs?.[ref.stats[i]]; return !!w && v !== null && v >= Math.min(w[0], 30) && v <= w[1]; };
/* The guide's item, and its second one unless a teammate holds that. An attacker the guide gives no item gets our idea. */
const itemText = (b, p, team = []) => { const or = b.or_item && b.or_item !== p?.item && !team.some(x => x !== p && x.item === b.or_item) ? ` or ${itemName(b.or_item)}` : "";
  return p?.item ? heldText(p) + (p.instead ? "" : b.item ? or : ` <span class="muted">(our idea, the guide doesn't say)</span>`) : b.item && itemName(b.item) + or; };
/* All the good items for one of the six, to browse. */
const ITEM_DOES = { "Choice Band": "+50% Attack, but only one move until it switches out", "Choice Specs": "+50% Sp. Atk, but only one move until it switches out", "Choice Scarf": "+50% Speed, no extra damage. Only when it has to move first", "Life Orb": "+30% damage, costs 10% of its HP each hit",
  "Expert Belt": "+20% damage, only when the move is super effective", "Muscle Band": "+10% to physical moves", "Wise Glasses": "+10% to special moves", "Focus Sash": "Survives one hit from full HP", "Rocky Helmet": "Hurts the boss when it makes contact", "Mental Herb": "Cures Taunt once",
  "Lum Berry": "Cures any status once", "Sitrus Berry": "Heals a quarter of its HP once", "Leftovers": "Heals a little every turn", "Light Clay": "Screens last 8 turns instead of 5", "No item": "It needs free hands to steal", "White Herb": "Restores lowered stats once", "Chesto Berry": "Wakes it up once" };
const itemDoes = i => ITEM_DOES[i] || (i.endsWith(" Gem") ? `+50% to its first ${i.slice(0, -4)} move, then it's used up` : raidData.boosters?.[i] ? `+20% to ${raidData.boosters[i]} moves` : "");
function itemList(p, b, team) {
  if (!(p.options?.length > 1)) return "";
  return `<details class="ropts"><summary>All item options (${p.options.length})</summary><ul>${p.options.map(i => { const by = team.find(x => x !== p && x.item === i && i !== "No item"), c = by && chosenAt(by), who = c && state.pokemon.find(x => x.id === c.id);
    const tag = i === p.item ? "Suggested" : by ? `Taken${who ? ` by ${esc(N.sp(who.species))}` : ""}` : i === b.item || i === b.or_item ? "In the guide" : "";
    return `<li class="${by ? "taken" : ""}"><span>${itemName(i)}</span>${tag ? `<span class="chip ${i === p.item ? "good" : ""}">${tag}</span>` : ""}<small class="muted">${esc(itemDoes(i))}</small></li>`; }).join("")}</ul></details>`;
}
const buildText = (b, p, team) => [["Moves", b.moves.map(c => c.map(N.mv).join(" or ")).join(", ") + (b.nice ? ` <span class="muted">(also useful: ${esc(b.nice.map(N.mv).join(", "))})</span>` : "")], ["Item", itemText(b, p, team)], ["Nature", wantNature(b.nature)], ["Ability", b.ability && listed(b.ability.map(a => abilityName(a, b.species)))], ["IVs", wantIVs(b)], ["EVs", (b.evs || []).map(spread).join(", or ")]]
  .filter(x => x[1]).map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("");
const owned = (c, b, who) => { const p = state.pokemon.find(x => x.id === c.id); return `<div class="who">${face(p.species, "", p.shiny)}<div><div class="title">${p.alpha ? MARK + " " : ""}${esc(N.sp(p.species))} ${sex(p.gender)}</div><div class="small muted">On <b class="own">${esc(account(p.account_id))}</b> · ${tr("Lv {0}", p.level ?? "?")} · ${esc(p.nature ? N.nt(p.nature) : "?")}${p.ability ? ` · ${esc(N.ab(p.ability))}` : ""}${p.hidden ? ` ${GEM}` : ""}${who && raider(who)?.ot ? ` · ${ownFor(p, who) ? "own OT" : `OT ${esc(p.ot || "unknown")}`}` : ""}</div></div></div>
    ${strip(p.ivs, meets(b, p), true)}${c.off.length ? `<ul class="rtodo off">${c.off.map(o => `<li class="${o[0]}">${esc(differs(o))}</li>`).join("")}</ul>` : ""}${c.todo.length ? `<ul class="rtodo">${c.todo.map(x => `<li>${x[0] === "ability" ? `Change its ability to ${abilityName(x[1], b.species)}` : esc(job(x, b))}</li>`).join("")}</ul>` : ""}`; };
const usedMove = c => ["Drought", "Drizzle"].includes(c.move) ? N.ab(c.move) : N.mv(c.move);
/* The server picks the items, so that no two of the six hold the same one. */
const heldText = p => itemName(p.item) + (p.instead ? ` <span class="muted">(the guide says ${esc(N.it(p.instead))}, but another of your six holds it)</span>` : "");
const jobText = (p, c) => c ? `<dt>Uses</dt><dd>${esc(c.move ? usedMove(c) : "")}</dd>${p.item ? `<dt>Item idea</dt><dd>${heldText(p)}</dd>` : ""}` : "";
function placeCard(r, pos, k, p, who) {
  const slot = r.positions[pos][k], c = chosenAt(p), b = slot[c ? c.build : 0], others = [...new Set(slot.map(x => x.species))].filter(n => n && n !== b.species), more = p.found.length + p.more - (c ? 1 : 0);
  return `<article class="mon rslot ${c ? "" : "buy"}"><div class="row between"><b class="small">${r.event ? `Turn ${k + 1}:` : `${k + 1}.`} ${esc(placeName(b))}</b>${stateChip(c)}</div>
    ${c ? owned(c, b, who) : `<div class="who">${face(b.species)}<div class="small">${b.job ? "None of yours can do this yet" : `You don't have ${slot.length > 1 ? "any of the Pokémon that fit here" : "one yet"}`}${more ? " that can go in this team" : ""}.</div></div>`}
    <dl class="rbuild">${b.job ? jobText(p, c) : buildText(b, p, r.teams[pos].places)}</dl>${itemList(p, b, r.teams[pos].places)}${b.note ? `<p class="small muted">${esc(b.note)}</p>` : ""}
    ${others.length ? `<div class="small"><b>Or use:</b> ${esc(others.map(N.sp).join(", "))}</div>` : ""}
    <div class="row rgo"><button class="btn" data-all="${k}">${b.job && !more ? "" : more || p.ideas.length ? `Other choices (${more + p.ideas.length})` : "Builds"}</button>${usable(c) || c?.status === "work" || !species[hatches(b.species)]?.target ? "" : `<button class="btn go" data-breed="${k}" data-b="${slot.indexOf(b)}">Plan a breed</button>`}</div></article>`;
}
function placeChoices(r, pos, k, who) {
  const slot = r.positions[pos][k], p = r.teams[pos].places[k], key = `${raidKey(r)}|${pos}|${k}`, picked = raidPicks()[key];
  const pick = id => { const all = { ...raidPicks() }; id ? all[key] = id : delete all[key]; remember({ raidPicks: all }); dlg.close(); raidsView(); };
  open_(`<div class="stack"><div class="row between"><h2>Position ${pos + 1}, ${r.event ? `turn ${k + 1}: ${esc(placeName(slot[0]))}` : `place ${k + 1}`}</h2><button class="btn" data-close>${tr("Close")}</button></div>
    ${p.found.length ? `<div><h3>Yours that fit</h3><p class="small muted">${slot[0].job ? "Best first. Choose another if you'd rather bring it." : "Used one that isn't to the guide and it worked? Choose it, and it counts from now on."}</p><div class="rteam">${p.found.map(c => { const b = slot[c.build]; return `<article class="mon rslot"><div class="row between"><b class="small">${b.job ? `With ${esc(usedMove(c))}` : `As ${esc(N.sp(b.species))} with ${esc(b.moves.map(m => m.map(N.mv).join(" or ")).join(", "))}`}${elsewhere(r, pos, c.id) ? `<br><span class="muted">Now in position ${elsewhere(r, pos, c.id)}</span>` : ""}</b>${stateChip(c)}</div>${owned(c, b, who)}<div class="row rgo">${c.id === picked ? `<button class="btn" data-drop>Undo my choice</button>` : `<button class="btn ${c.id === p.use ? "" : "go"}" data-use="${c.id}">${c.id === p.use ? "Keep using this one" : "Use this one"}</button>`}</div></article>`; }).join("")}</div>${p.more ? `<p class="small muted">${p.more} more fit less well.</p>` : ""}</div>` : ""}
    ${slot[0].job ? "" : `<div><h3>Builds from the guide</h3><div class="rteam">${slot.map((b, i) => `<article class="mon rslot"><div class="who">${face(b.species)}<div class="title">${esc(N.sp(b.species))}</div></div><dl class="rbuild">${buildText(b)}</dl>${b.note ? `<p class="small muted">${esc(b.note)}</p>` : ""}${species[hatches(b.species)]?.target ? `<div class="row rgo"><button class="btn" data-plan="${i}">Plan a breed</button></div>` : ""}</article>`).join("")}</div></div>`}
    ${p.ideas.length ? `<div><h3>Not in the guide, but already know the move</h3><p class="small muted">Nobody has tested these for this raid. Ask your group first.</p><div class="tiles">${p.ideas.map(id => { const x = state.pokemon.find(q => q.id === id); return `<div class="tile tint" style="${tint(x.species)};cursor:default">${face(x.species, "", x.shiny)}<b>${esc(N.sp(x.species))}</b><small>${esc(account(x.account_id))}<br>${tr("Lv {0}", x.level ?? "?")}, ${esc(x.nature ? N.nt(x.nature) : "?")}${ownFor(x, who) ? "<br>own OT" : ""}</small></div>`; }).join("")}</div></div>` : ""}</div>`, true);
  $$("[data-use]", dlg).forEach(b => b.onclick = () => pick(+b.dataset.use));
  if ($("[data-drop]", dlg)) $("[data-drop]", dlg).onclick = () => pick(null);
  $$("[data-plan]", dlg).forEach(b => b.onclick = () => { dlg.close(); breedFor(slot[+b.dataset.plan]); });
}
/* Hands a build over to Plan a breed. */
function breedFor(b) {
  const s = species[hatches(b.species)], final = species[b.species], at = final.abilities.indexOf(b.ability?.[0]);
  Object.assign(goal, { species: s.name, gender: "", alpha: false, shiny: false, nature: b.nature?.length < 7 ? b.nature[0] : "",
    ivs: Object.fromEntries(Object.entries(b.ivs || {}).filter(([, [lo]]) => lo > 0).map(([k, [lo]]) => [k, lo])),
    ability: !b.ability ? "" : b.ability[0] === final.hidden ? s.hidden || "" : s.abilities[at] || "", moves: b.moves.map(c => c[0]).filter(m => s.egg.includes(m) && !final.natural?.includes(m)).slice(0, 4) });
  lastPlan = null; keep(); go("plan"); scrollTo(0, 0);
}
