"use strict";
/* The Raids tab: each raid's guide with the player's own Pokémon filled in. The matching is in app/raids.py.
   Its texts are only in English for now, so the languages test leaves this file out. */
let raidData = null, raidTurn = 0;
const RAID_KINDS = [["permanent", "Open all year"], ["Christmas event", "Christmas", "2026-12-25", "2027-01-08"], ["Lunar New Year event", "Lunar New Year"], ["Halloween event", "Halloween"]];
const raidOn = ([, , from, to]) => { const now = new Date().toLocaleDateString("en-CA"); return !!from && now >= from && now <= to; };
/* Where a raid den is: event raids have one in every region, written as "Route 212 (Sinnoh, needs Cut)". */
const REGIONS = ["Kanto", "Johto", "Hoenn", "Sinnoh", "Unova"];
const dens = r => [...r.where.matchAll(/([^(]+) \((Kanto|Johto|Hoenn|Sinnoh|Unova)(?:, ([^)]*))?\)(?:, )?/g)].map(([, place, region, need = ""]) => ({ place, region, need }));
/* When an event raid opens, in the player's own time. Empty once it's open. */
const opens = r => r.opens && new Date(r.opens) > new Date() ? `Opens ${new Date(r.opens).toLocaleString("en", { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}` : "";
const upper = s => s && s[0].toUpperCase() + s.slice(1);
function denPanel(r) {
  const d = dens(r);
  return `<div class="panel"><h3>Where the raid den is</h3>${d.length ? `<p class="small muted">There's one in every region, all with the same boss. Go to whichever is easiest for you.</p>
    <ul class="rdens">${d.map(x => `<li><span class="muted">${x.region}</span><b>${esc(upper(x.place))}</b><span class="small">${esc(upper(x.need))}</span></li>`).join("")}</ul>${d.some(x => x.need) ? "" : `<p class="small muted" style="margin:12px 0 0">The guide doesn't list the moves you need to get there, like Surf or Cut.</p>`}`
    : `<p style="margin:0"><b>${esc(r.where)}</b></p>${r.how ? `<p style="margin:4px 0 0">${esc(r.how)}</p>` : ""}`}</div>`;
}
/* Every den of the event that's on, side by side. */
const denTable = list => `<details class="panel" style="margin-bottom:14px"><summary>Where every raid den is</summary><p class="small muted" style="margin-top:12px">Each boss is the same in every region, so one den per boss is enough.</p>
  <div class="scroll"><table class="rdent"><thead><tr><th>Raid</th>${REGIONS.map(x => `<th>${x}</th>`).join("")}</tr></thead><tbody>${list.map(r => { const d = dens(r);
    return `<tr><td><button class="btn link" data-raid="${esc(raidKey(r))}">${esc(N.sp(r.name))}</button><br><small class="muted">${opens(r) || "Open now"}</small></td>${d.length ? REGIONS.map(g => { const x = d.find(x => x.region === g); return `<td>${x ? `<b>${esc(upper(x.place))}</b>${x.need ? `<br><small class="muted">${esc(upper(x.need))}</small>` : ""}` : "–"}</td>`; }).join("") : `<td colspan="5"><b>${esc(r.where)}</b><br><small class="muted">${esc(r.how || "")}</small></td>`}</tr>`; }).join("")}</tbody></table></div></details>`;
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
const short = s => SHORT[ref.stats.indexOf(s)], idea = ` <span class="muted">(our idea, the guide doesn't say)</span>`;
/* What to train. Never left empty: the guide's EVs, its rule, or our idea. */
const wantEVs = b => { const not = b.no_evs ? `, none in ${listed(b.no_evs.map(short))}` : "";
  return b.evs ? b.evs.map(e => spread(e) || "None").join(", or ") : b.ev_any ? `None needed. If you train it, only ${listed(b.ev_any.map(short))}${not}` : b.evs_idea ? spread(b.evs_idea) + idea + (not && `${not} (the guide says so)`) : ""; };
/* The same for the event raids, which name a job: IVs and EVs that do it well. */
function jobNeeds(b, c) {
  if (!b.attack) return ["Drought", "Drizzle"].includes(c?.move) || b.use?.includes("Trick Room") ? ["Any", "None needed"] : ["Any, high Spe helps", "252 Spe"];
  const side = c?.hit?.[0] || b.side, a = side ? short(side) : "Atk or SpA";
  return b.pace === "slow" ? [`30+ ${a}`, `252 ${a}, none in Spe`, `One that raises ${a}`] : [`30+ ${a}, 30+ Spe`, `252 ${a} / 252 Spe`, `One that raises ${a} or Spe, and doesn't lower ${a}`];
}
/* A long list of natures, said the short way. */
function wantNature(list) {
  if (!list?.length) return "";
  const stat = s => SHORT[ref.stats.indexOf(s)], ups = new Set(list.map(n => ref.natures[n][0])), downs = new Set(list.map(n => ref.natures[n][1]));
  if (list.length < 7) return ups.size === 1 && list.length === 4 && !ups.has(null) ? `Any that raises ${stat([...ups][0])}` : listed(list.map(N.nt));
  const no = ref.stats.slice(1), up = no.filter(s => !ups.has(s)).map(stat), down = no.filter(s => !downs.has(s)).map(stat);
  return "Any that doesn't " + [up.length && "raise " + listed(up), down.length && "lower " + listed(down)].filter(Boolean).join(" or ");
}
const wantStat = ([lo, hi]) => lo == null ? `${hi} or less` : hi == null ? `${lo} or more` : lo === hi ? `exactly ${lo}` : `${lo} to ${hi}`;
/* The stats a guide asks for at level 100. */
const wantStats = b => { const w = b.stats || b.limits; return w ? ref.stats.filter(s => w[s]).map(s => `${short(s)} ${wantStat(w[s])}`).join(", ") + (b.or_ability ? ` <span class="muted">(Speed doesn't matter with ${esc(N.ab(b.or_ability))})</span>` : "") : ""; };
/* The guide's EVs with this Pokémon's own numbers where a stat has to land on an exact value, never over 510. */
function ownEVs(e, todo) {
  const fixed = todo.filter(t => t[0] === "stat"), out = { ...e, ...Object.fromEntries(fixed.map(t => [t[1], t[5]])) };
  for (const s of Object.keys(out).filter(s => !fixed.some(t => t[1] === s)).sort((a, b) => out[a] - out[b])) out[s] = Math.max(0, out[s] - Math.max(0, Object.values(out).reduce((n, v) => n + v, 0) - 510));
  return out;
}
const job = (t, b, todo = []) => ({ spread: () => `Set its EVs to ${spread(t[1]) || "none"}`, stat: () => `Its ${short(t[1])} is ${t[2]} at level 100 and has to be ${wantStat([t[3], t[4]])}: ${t[5] ? `set its ${short(t[1])} EVs to ${t[5]}` : `take out its ${short(t[1])} EVs`}`, train: () => `EV train ${SHORT[ref.stats.indexOf(t[1])]}`, level: () => `Level it to ${t[1]}${t[2] ? ` (now ${t[2]})` : ""}`, evolve: () => `Evolve it into ${N.sp(t[1])}`, evs: () => `EV train: ${[...new Set((b.evs || []).map(e => spread(ownEVs(e, todo))))].join(", or ")}`, drop: () => `Take the EVs out of ${listed(t.slice(1).map(short), "and")}`,
  unlock: () => `Unlock ${N.ab(t[1])} with ${t[2].startsWith("Ability") ? "an" : "a"} ${t[2]}${t[2] === "Prismatic Pearl" ? ", which takes it from another one of its family" : ""}`, herb: () => `Change its nature with a Nature Herb (now ${t[1] ? N.nt(t[1]) : "unknown"})`, ivs: () => `Change its ${listed(t.slice(3).map(short), "and")} ${t.length > 4 ? "IVs" : "IV"} with ${t[2] === 1 ? `1 ${t[1].replace("Plumes", "Plume").replace(/([^s])s$/, t[1].startsWith("Plume") ? "$&" : "$1")}` : `${t[2]} ${t[1]}`}`,
  teach: () => `Teach ${N.mv(t[1])}`, egg: () => `Get ${N.mv(t[1])} (egg move)`, learn: () => `Get ${N.mv(t[1])} (check in the game how it learns it)` })[t[0]]();
const differs = o => o[0] === "stat" ? `${short(o[1])} is ${o[2]} at level 100 and has to be ${wantStat([o[3], o[4]])}, which no EVs fix` : o[0] === "near" ? `${SHORT[ref.stats.indexOf(o[1])]} IV is ${o[2]}, not ${wantIV([o[3], o[4]])}: only slightly weaker` : o[0] === "iv" ? `${SHORT[ref.stats.indexOf(o[1])]} IV is ${o[2] ?? "unknown"}, the guide wants ${wantIV([o[3], o[4]])}` : o[0] === "nature" ? `${o[1] ? N.nt(o[1]) : "Unknown"} nature` : `Ability is ${o[1] ? N.ab(o[1]) : "unknown"}, and unlocking the right one takes a Prismatic Pearl and another one of its family that has it`;
const STATUS = { ready: ["good", "Ready"], picked: ["good", "Your pick"], near: ["good", "Close enough"], work: ["", "In progress"], off: ["", "Not to the guide"] };
const stateChip = c => c ? `<span class="chip ${STATUS[c.status][0]}">${c.status === "off" && "hit" in c ? "Not built for this" : STATUS[c.status][1]}</span>` : `<span class="chip raid">Missing</span>`;
/* Which other position of the same raid it is already in, when all four go in together. */
const elsewhere = (r, pos, id) => r.together ? r.teams.findIndex((t, i) => i !== pos && t.places.some(p => p.use === id)) + 1 : 0;
const allReady = r => r.teams.reduce((n, t) => n + readyIn(t) + nearIn(t), 0);
const allWork = r => r.teams.reduce((n, t) => n + workIn(t), 0);
const raider = id => state.accounts.find(a => a.id === id);
const ownFor = (p, who) => !!raider(who)?.ot && p.ot === raider(who).ot;

/* Several plans for one raid: which to go for. Every missing Pokémon counts against a plan, more so while an event is on and there's no time to breed.
   A plan that needs luck, or that nobody has tried, has to make up for it. One that a newer plan replaced is never the pick. */
const plansFor = r => raidData.filter(x => x.name === r.name && x.stars === r.stars);
const covered = r => r.together ? allReady(r) + allWork(r) : (t => readyIn(t) + nearIn(t) + workIn(t))(r.teams[bestTeam(r)]);
const places = r => r.together ? 24 : 6;
function recommended(r) {
  const now = raidOn(RAID_KINDS.find(k => k[0] === r.kind) || []) ? 1.5 : 1;
  const bad = x => (places(x) - covered(x)) * 24 / places(x) * now + [0, 6, 12, 1000][x.trust || 0];
  return plansFor(r).sort((a, b) => bad(a) - bad(b) || (a.trust || 0) - (b.trust || 0))[0];
}
function adviceFor(r) {
  const all = plansFor(r), best = recommended(r);
  if (all.length < 2) return "";
  const n = covered(best), of = places(best), todo = best.together ? allWork(best) : workIn(best.teams[bestTeam(best)]), still = todo ? `, but ${todo} still need${todo === 1 ? "s" : ""} levels, EVs or moves` : "", whose = best.together ? "" : " for your best position", owned = state.pokemon.length ? n === of ? ` You already own all ${of} Pokémon it needs${whose}${still}.` : ` You already own ${n} of the ${of} Pokémon it needs${whose}${still}.` : "";
  const safer = all.filter(x => (x.trust || 0) < (best.trust || 0)).sort((a, b) => (a.trust || 0) - (b.trust || 0) || covered(b) - covered(a))[0];
  return `<div class="banner"><h3 style="margin:0">${best === r ? "We recommend this team" : `We recommend ${esc(best.strategy)} instead`}</h3><div>${esc(best.why || "")}${owned}</div>${safer ? `<div>If you have time to get ${places(safer) - covered(safer)} more Pokémon, ${esc(safer.strategy)} is the more proven plan.</div>` : ""}${best === r ? "" : `<div class="row" style="margin-top:12px"><button class="btn" data-strat="${esc(raidKey(best))}">Show ${esc(best.strategy)}</button></div>`}</div>`;
}
/* `only`: the one guide whose choices changed, so the others needn't be worked out again. */
let raidAll = false;          // every guide is being worked out, so one alone won't do
async function raidsView(only) {
  const turn = ++raidTurn;
  if (!raidData || raidAll) only = null;
  raidAll = !only;
  if (!raidData) $("#main").innerHTML = `<p class="muted">Checking your Pokémon against the raid guides…</p>`;
  if (saved.raidWho && !raider(saved.raidWho)) remember({ raidWho: null });
  try { const d = await api("raids", { picks: raidPicks(), character: saved.raidWho || null, ...(only ? { only } : {}) }); if (turn !== raidTurn || tab !== "raids") return;
    raidAll = false;
    raidData = only ? raidData.map(r => raidKey(r) === only && d.raids.find(x => raidKey(x) === only) || r) : d.raids; raidData.boosters = d.boosters; }
  catch (e) { if (turn === raidTurn && tab === "raids") $("#main").innerHTML = `<p class="error">${esc(e.message)}</p>`; return; }
  const r = raidData.find(r => raidKey(r) === saved.raid);
  r ? raidPage(r) : raidList();
}
function openRaid(key, pos) { remember({ raid: key, raidPos: pos ?? null }); const r = raidData?.find(r => raidKey(r) === key); !raidData ? raidsView() : r ? raidPage(r) : raidList(); scrollTo(0, 0); }
const whoPicker = () => state.accounts.length < 2 ? "" : `<label class="rwho">Raid with<select id="r-who">${options([["", raidData[0].together ? "All four: a character for each position" : "Whoever suits each position best"], ...state.accounts.map(a => [a.id, a.name])], saved.raidWho || "")}</select></label>`;
function bindWho() { if ($("#r-who")) $("#r-who").onchange = e => { remember({ raidWho: +e.target.value || null }); raidsView(); }; }
const noOT = () => state.accounts.filter(a => !a.ot && (!saved.raidWho || a.id === saved.raidWho));

function raidList() {
  const main = raidData.filter((r, i) => raidData.findIndex(x => x.name === r.name && x.kind === r.kind) === i);
  const kindOf = k => main.filter(r => r.kind === k[0]).sort((a, b) => k[0] === "permanent" ? 0 : (a.opens || "").localeCompare(b.opens || "") || a.stars - b.stars);
  const card = r => { const top = recommended(r), i = bestTeam(top), t = top.teams[i];
    return `<button class="card" data-raid="${esc(raidKey(top))}"><div class="top tint" style="${tint(r.name)}"><span><span class="title">${esc(N.sp(r.name))}</span><br>${raidStars(r.stars)}</span>${face(r.name)}</div>
      <div class="body">${top.together ? `<div><b>${top.teams.every(t => complete(top, t)) ? "All four teams are ready" : `${allReady(top)} of 24 ready`}</b>${allWork(top) ? `, ${allWork(top)} in progress` : ""}, for four players</div>` : ""}<div><b>${complete(top, t) ? top.together ? `Position ${i + 1} is ready` : "Your team is ready" : `${readyIn(t)} of 6 ready`}</b>${progress(t)}</div>
      <div class="small muted">${complete(top, t) ? "Position" : "Closest: position"} ${i + 1}${t.who ? ` with ${esc(account(t.who))}` : ""}</div>
      <div class="rbars" aria-hidden="true">${top.teams.map(t => `<span>${t.places.map(p => `<i class="${usable(chosenAt(p)) ? "on" : chosenAt(p)?.status === "work" ? "half" : ""}"></i>`).join("")}</span>`).join("")}</div>
      ${plansFor(r).length > 1 ? `<div class="small">Recommended: <b>${esc(top.strategy)}</b></div>` : ""}<div class="small muted">Level ${r.level} · ${r.own} with own OT</div>${opens(r) ? `<div class="small"><b>${opens(r)}</b></div>` : ""}</div></button>`; };
  $("#main").innerHTML = `<div class="stack"><div class="row between"><div><h2>Raids</h2><p style="margin:0">Pick a raid to see its team, which of your Pokémon fit, and what's left to do.</p></div>${whoPicker()}</div>
    ${state.pokemon.length ? "" : `<div class="banner"><h3 style="margin:0">Your list is empty</h3>The guides work without it. Add your Pokémon in My Pokémon to see which ones fit.</div>`}
    ${[...RAID_KINDS].sort((a, b) => raidOn(b) - raidOn(a)).map(k => `<div><h3 class="row">${k[1]}${raidOn(k) ? ` <span class="chip good">On now, until ${new Date(k[3] + "T12:00").toLocaleDateString("en", { month: "long", day: "numeric" })}</span>` : ""}</h3>${raidOn(k) ? denTable(kindOf(k)) : ""}<div class="cards rcards">${kindOf(k).map(card).join("")}</div></div>`).join("")}
    ${buildNext()}
    <details class="panel" ${saved.raidSeen ? "" : "open"} id="r-how"><summary>How raids work</summary><div style="margin-top:12px">
      <div class="scroll"><table><thead><tr><th>Raid</th><th>Lowest level</th><th>Own OT needed</th></tr></thead><tbody>${[[3, 60, 1], [4, 75, "1, or 2 for a legendary"], [5, 95, 2], [6, 100, 4]].map(([s, l, o]) => `<tr><td>${raidStars(s)}</td><td>${l}</td><td>${o}</td></tr>`).join("")}</tbody></table></div>
      <ul class="tips"><li>Four players each bring six Pokémon. Agree who plays which position (1 to 4) before you start.</li>
      <li>No two of your six can be from the same family, and no two can hold the same item.</li>
      <li>Event raids open in steps: win all the 3★ ones to unlock 4★, and all of those to unlock the legendary.</li>
      <li>Your attackers want items that add damage: Choice Band or Specs, Life Orb, or a Plate. Gems are used up, so save them for 5★ and 6★ raids. Choice Scarf adds none, so only use it when a Pokémon has to move first.</li>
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
  raidData.filter(r => r.kind === "permanent" && recommended(r) === r).forEach(r => r.teams.forEach((t, i) => t.places.forEach((p, k) => {
    const c = chosenAt(p); if (usable(c)) return;
    const n = r.positions[i][k][c ? c.build : 0].species; if (!n) return; const x = all[n] ??= { n, uses: {}, count: 0, go: raidKey(r) + "#" + i, work: false };
    (x.uses[r.name] ??= []).push(i + 1); x.count++; x.work ||= c?.status === "work"; })));
  const top = Object.values(all).sort((a, b) => Object.keys(b.uses).length - Object.keys(a.uses).length || b.count - a.count).slice(0, 8);
  return top.length ? `<div><h3>Worth building next</h3><p class="small muted">You don't have these ready, and they're used in the most permanent raids.</p><div class="tiles rnext">${top.map(x => `<button class="tile tint" style="${tint(x.n)}" data-next="${esc(x.go)}">${face(x.n)}<b>${esc(N.sp(x.n))}</b><small>${Object.entries(x.uses).map(([r, p]) => `${esc(N.sp(r))} ${p.map(i => "P" + i).join(", ")}`).join("<br>")}</small>${x.work ? `<small><b>In progress</b></small>` : ""}</button>`).join("")}</div></div>` : "";
}

/* What to trade to the raiding character first, under the character that has it now. */
const tradeList = (mons, me) => mons.length ? `<div class="rtrade"><b>Trade ${mons.length === 1 ? "this one" : `these ${mons.length}`} to ${esc(me.name)} first:</b>${[...new Set(mons.map(p => p.account_id))].map(id => `<div><div>From <b>${esc(account(id))}</b></div><ul>${mons.filter(p => p.account_id === id).map(p => `<li>${face(p.species, "", p.shiny, p.costume)}<span><b>${esc(N.sp(p.species))}${p.gender === "M" ? " ♂" : p.gender === "F" ? " ♀" : ""}</b><small>${tr("Lv {0}", p.level ?? "?")}${p.nature ? ` · ${esc(N.nt(p.nature))}` : ""}<br>IVs ${p.ivs.map(v => v ?? "?").join("/")}</small></span></li>`).join("")}</ul></div>`).join("")}</div>` : "";

/* What to level and EV train before the raid, from the player's own Pokémon. */
function trainPanel(r) {
  if (!r.train) return "";
  const text = ([kind, a, b, c], i, all) => kind === "level" ? `<b>Level ${a ?? "?"} → ${b}</b>${c < b ? ` <span class="muted">(${all.some(t => t[1] === "spe") ? `needs ${b} to move first` : `${c} is enough to enter`})</span>` : ""}` : kind === "nature" ? `<b>Nature ${esc(N.nt(a))} → ${listed(b.map(N.nt))}</b> <span class="muted">(Nature Herb)</span>` : kind === "iv" ? `<b>${ref.stat_names[a]} IV ${b} → 30+</b> <span class="muted">(${esc(c)})</span>` : kind === "teach" ? `<b>Teach ${esc(N.mv(a))}</b>` : c ? `<span class="muted">${ref.stat_names[a]} EVs are optional</span>` : `<b>${ref.stat_names[a]} EVs ${b} → 252</b>`;
  const side = x => x.physical ? 1 : 3;
  const line = (x, where) => { const p = state.pokemon.find(q => q.id === x.id); return p ? `<li>${face(p.species, "", p.shiny, p.costume)}<div><b>${esc(N.sp(p.species))}</b> <span class="muted small">${esc(N.nt(p.nature))}, ${p.ivs[side(x)] ?? "?"} ${side(x) === 1 ? "Atk" : "SpA"} / ${p.ivs[5] ?? "?"} Spe</span><br><span class="small">On <b>${esc(account(p.account_id))}</b> · ${where(x)}</span></div><div class="small">${x.todo.map(text).join("<br>")}</div></li>` : ""; };
  const spot = x => `Position ${x.position + 1}, turn ${x.turn + 1}${x.fits ? ` · <span class="chip good">Meets your rule</span>` : ""}`;
  const { team, spare, legends } = r.train, fits = x => `Uses ${esc(N.mv(x.move))}, fits ${x.turns.length > 5 ? "any turn" : `turn ${listed(x.turns.map(k => k + 1))}`}${x.evolves ? " · evolve it while levelling" : ""}`;
  const rule = spare.length ? `<h4>Meet your raid rule, not in a team yet</h4><p class="small muted">30+ in Speed and their attack, and Adamant, Lonely or Naughty, or Modest, Mild or Rash. Least levelling first. To put one in a team, use "Other choices" on that turn.</p><ul class="rtrain">${spare.slice(0, 6).map(x => line(x, fits)).join("")}</ul>${spare.length > 6 ? `<details class="ropts"><summary>${spare.length - 6} more</summary><ul class="rtrain">${spare.slice(6).map(x => line(x, fits)).join("")}</ul></details>` : ""}` : "";
  return `<div class="panel"><h3>Train before this raid</h3><p class="small muted">Only Pokémon you already own. Nothing here needs breeding.</p>
    <h4>In your teams</h4>${team.length ? `${team.some(x => !x.fits) ? `<p class="small muted">Those without the green label don't meet your rule. They're here because you own nothing better for that turn.</p>` : ""}<ul class="rtrain">${team.map(x => line(x, spot)).join("")}</ul>` : `<p class="small">Everyone in your teams is trained.</p>`}${legends.length ? `<h4>Upgrade your legendaries (optional)</h4><p class="small muted">Nature Herbs change their nature, and the item shown changes their IVs. Each team can hold only one of each species.</p><ul class="rtrain">${legends.map(x => line(x, x => x.used ? `<span class="chip good">In your team</span>` : "Spare")).join("")}</ul>` : ""}${rule}</div>`;
}
/* Choices the player made by hand, so an old one can't quietly change a team. */
const namesOf = ids => listed(ids.map(id => state.pokemon.find(p => p.id === id)).filter(Boolean).map(p => esc(N.sp(p.species))), "and");
const ownChoices = t => t.chosen.length || t.aside.length ? `<div class="banner" style="margin-top:10px">${t.chosen.length ? `<div><b>You chose ${namesOf(t.chosen.map(k => t.places[k].use))} for this team yourself.</b></div>` : ""}${t.aside.length ? `<div>You also chose ${namesOf(t.aside)}, but this team can't use ${t.aside.length > 1 ? "them" : "it"} and still meet the raid's rules.</div>` : ""}<div class="row" style="margin-top:12px"><button class="btn" id="r-auto">Let the app choose instead</button></div></div>` : "";
function raidPage(r) {
  const pos = Math.min(3, saved.raidPos ?? bestTeam(r)), t = r.teams[pos], other = raidData.filter(x => x.name === r.name), n = readyIn(t), me = raider(t.who);
  const fits = t.places.map(chosenAt).filter(c => c && c.status !== "off").map(c => state.pokemon.find(p => p.id === c.id)).filter(Boolean);
  const move = me ? fits.filter(p => p.account_id !== me.id) : [], own = fits.filter(p => ownFor(p, t.who)).length, hatch = r.own - own;
  $("#main").innerHTML = `<section class="hero tint rhero" style="${tint(r.name)}"><div><button class="btn" id="r-back">← All raids</button><h2 style="margin-top:14px">${esc(N.sp(r.name))}</h2>
      <p>${raidStars(r.stars)} · ${r.kind === "permanent" ? "open all year" : esc(r.kind)} · level ${r.level} · ${r.own} with your own OT${opens(r) ? ` · <b>${opens(r)}</b>` : ""}</p>
      ${other.length > 1 ? `<div class="presets">${other.map(x => `<button class="preset" data-strat="${esc(raidKey(x))}" aria-pressed="${x === r}">${other.some(y => y.stars !== x.stars) && !x.strategy.includes("★") ? x.stars + "★ " : ""}${esc(x.strategy)}${plansFor(x).length > 1 && recommended(x) === x ? "<small>Recommended</small>" : x.trust === 3 ? "<small>Old plan</small>" : ""}</button>`).join("")}</div>` : `<p><b>${esc(r.strategy)}</b></p>`}
      <p class="small">By ${esc(r.by)}. ${r.link ? `<a href="${esc(r.link)}" target="_blank" rel="noopener">Open the full guide</a>` : ""}</p></div><div class="art">${face(r.name)}</div></section>
   <div class="stack">${adviceFor(r)}${denPanel(r)}${r.warning ? `<div class="banner need"><b>Before you build this:</b> ${esc(r.warning)}</div>` : ""}
    ${trainPanel(r)}
    <div><div class="row between" style="margin-bottom:10px;align-items:end"><div><h3 style="margin:0">${r.together ? `Your four teams: ${allReady(r)} of 24 ready${allWork(r) ? `, ${allWork(r)} in progress` : ""}` : "Which position do you play?"}</h3>${r.together ? `<p class="small muted" style="margin:0">A different character for each position, and no Pokémon used twice.</p>` : ""}</div>${whoPicker()}</div>
    <div class="switch rpos">${r.teams.map((x, i) => `<button data-pos="${i}" aria-pressed="${i === pos}">Position ${i + 1}<small>${r.together ? `<b>${esc(account(x.who))}</b><br>` : ""}${readyIn(x)} of 6 ready${progress(x)}</small></button>`).join("")}</div>
    <div class="banner ${complete(r, t) ? "" : "need"}"><h3 style="margin:0">${complete(r, t) ? `This team is ready${progress(t) && ` (${progress(t).slice(2)})`}` : `${readyIn(t)} of 6 ready${progress(t)}`}</h3>
      ${me ? `<div>${saved.raidWho || r.together ? "Raiding with" : "Best with"} <b>${esc(me.name)}</b>${me.ot ? `: it needs ${r.own} own-OT Pokémon and has ${own}${hatch > 0 ? `${fits.length < 6 ? " that fit" : ""}. The game won't let this team in yet: catch or hatch ${hatch} more of ${fits.length < 6 ? "the missing ones" : "these"} on ${esc(me.name)}` : ""}.` : ". Its OT name isn't set, so own-OT Pokémon can't be counted."}</div>${tradeList(move, me)}` : noOT().length ? `<div>Set your characters' OT names by importing from the game, so this page can check the own-OT rule.</div>` : ""}${n < 6 && t.places.every(p => chosenAt(p) && !chosenAt(p).todo.length) ? `<div class="row" style="margin-top:12px"><button class="btn" id="r-won">I've won with this team</button></div>` : ""}</div>${ownChoices(t)}</div>
    ${r.event ? "" : `<div class="panel" id="r-cost"></div>`}
    <div class="rteam">${t.places.map((p, k) => placeCard(r, pos, k, p, t.who)).join("")}</div>
    <p class="small muted">${r.event ? `${r.top ? `In this raid, Pokémon above level ${r.top} are lowered to ${r.top}, so the Speeds here are lower than in your summary. ` : ""}Each Pokémon is for one turn, because most faint after attacking. Picks count the move, stats, nature, training and level. The items are our suggestion: the most damage for your strongest attackers, and never the same one twice.` : "Gold IVs meet the guide. Where it says 31, a 30 is as good. 25 to 29 shows as close enough, except for Speed, which decides who moves first. Items aren't in the game's export, so check those yourself."}</p>
    <div class="panel"><h3>Turn by turn</h3><div class="scroll"><table class="rturns"><thead><tr><th>Turn</th>${[0, 1, 2, 3].map(i => `<th class="${i === pos ? "me" : ""}">${i === pos ? "You (P" + (i + 1) + ")" : "P" + (i + 1)}</th>`).join("")}${r.turns.some(x => x[4]) ? "<th>Boss HP and notes</th>" : ""}</tr></thead>
      <tbody>${r.turns.map((x, i) => `<tr><td class="num">${i + 1}${r.name === "Heatran" && i === 4 ? "+" : ""}</td>${x.slice(0, 4).map((m, j) => `<td class="${j === pos ? "me" : ""}">${turnCell(r, pos, i, j, m)}</td>`).join("")}${r.turns.some(y => y[4]) ? `<td class="small">${esc(x[4])}</td>` : ""}</tr>`).join("")}</tbody></table></div>${r.together || !state.pokemon.length ? "" : `<p class="small muted" style="margin:12px 0 0">Your column shows your own team. The others show the guide, because other players bring those.</p>`}</div>
    <div class="grid3"><div class="panel"><h3>What the boss does</h3><ul class="rmech">${r.mechanics.map(([hp, x]) => `<li><b class="num">${esc(hp)}</b><span>${esc(x)}</span></li>`).join("")}</ul>${r.boss_moves.length ? `<p class="small muted" style="margin:12px 0 0">Attacks: ${esc(r.boss_moves.map(N.mv).join(", "))}</p>` : ""}</div>
    ${r.notes?.length ? `<div class="panel"><h3>Good to know</h3><ul class="tips" style="margin:0">${r.notes.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}</div></div>`;
  if ($("#r-won")) $("#r-won").onclick = () => { const all = { ...raidPicks() }; t.places.forEach((p, k) => all[`${raidKey(r)}|${pos}|${k}`] = p.use); if (t.who) all[`${raidKey(r)}|${pos}|who`] = t.who; remember({ raidPicks: all }); raidsView(raidKey(r)); };
  if ($("#r-auto")) $("#r-auto").onclick = () => { remember({ raidPicks: Object.fromEntries(Object.entries(raidPicks()).filter(([k]) => !k.startsWith(`${raidKey(r)}|${pos}|`))) }); raidsView(raidKey(r)); };
  $("#r-back").onclick = () => openRaid(null);
  $$("[data-strat]").forEach(b => b.onclick = () => openRaid(b.dataset.strat, saved.raidPos));
  $$("[data-pos]").forEach(b => b.onclick = () => { remember({ raidPos: +b.dataset.pos }); raidPage(r); });
  $$("[data-all]").forEach(b => b.onclick = () => placeChoices(r, pos, +b.dataset.all, t.who));
  $$("[data-breed]").forEach(b => b.onclick = () => breedFor(r.positions[pos][+b.dataset.breed][+b.dataset.b]));
  bindWho();
  if (!r.event) costTeams(r);
}
const meets = (b, p) => (v, i) => { const w = b.ivs?.[ref.stats[i]]; return !!w && v !== null && v >= Math.min(w[0], 30) && v <= w[1]; };
/* The guide's item, and its second one unless a teammate holds that. An attacker the guide gives no item gets our idea. */
const itemText = (b, p, team = []) => { const or = b.or_item && b.or_item !== p?.item && !team.some(x => x !== p && x.item === b.or_item) ? ` or ${itemName(b.or_item)}` : "";
  return p?.item ? heldText(p) + (p.instead ? "" : b.item ? or : ` <span class="muted">(our idea, the guide doesn't say)</span>`) : b.item && itemName(b.item) + or; };
/* All the good items for one of the six, to browse. */
const ITEM_DOES = { "Loaded Dice": "Moves that hit 2 to 5 times hit at least 4: about +50% damage", "Choice Band": "+50% Attack, but only one move until it switches out", "Choice Specs": "+50% Sp. Atk, but only one move until it switches out", "Choice Scarf": "+50% Speed, no extra damage. Only when it has to move first", "Life Orb": "+30% damage, costs 10% of its HP each hit",
  "Expert Belt": "+20% damage, only when the move is super effective", "Muscle Band": "+10% to physical moves", "Wise Glasses": "+10% to special moves", "Focus Sash": "Survives one hit from full HP", "Rocky Helmet": "Hurts the boss when it makes contact", "Mental Herb": "Cures Taunt once",
  "Lum Berry": "Cures any status once", "Sitrus Berry": "Heals a quarter of its HP once", "Leftovers": "Heals a little every turn", "Light Clay": "Screens last 8 turns instead of 5", "No item": "It needs free hands to steal", "White Herb": "Restores lowered stats once", "Chesto Berry": "Wakes it up once" };
const itemDoes = i => ITEM_DOES[i] || (i.endsWith(" Gem") ? `+50% to its first ${i.slice(0, -4)} move, then it's used up` : raidData.boosters?.[i] ? `+20% to ${raidData.boosters[i]} moves` : "");
function itemList(p, b, team) {
  if (!(p.options?.length > 1)) return "";
  return `<details class="ropts"><summary>All item options (${p.options.length})</summary><ul>${p.options.map(i => { const by = team.find(x => x !== p && x.item === i && i !== "No item"), c = by && chosenAt(by), who = c && state.pokemon.find(x => x.id === c.id);
    const tag = i === p.item ? "Suggested" : by ? `Taken${who ? ` by ${esc(N.sp(who.species))}` : ""}` : i === b.item || i === b.or_item ? "In the guide" : "";
    return `<li class="${by ? "taken" : ""}"><span>${itemName(i)}</span>${tag ? `<span class="chip ${i === p.item ? "good" : ""}">${tag}</span>` : ""}<small class="muted">${esc(itemDoes(i))}</small></li>`; }).join("")}</ul></details>`;
}
const buildText = (b, p, team) => [["Moves", b.moves.map(c => c.map(N.mv).join(" or ")).join(", ") + (b.nice ? ` <span class="muted">(also useful: ${esc(b.nice.map(N.mv).join(", "))})</span>` : "")], ["Item", itemText(b, p, team)], ["Nature", wantNature(b.nature) || "Any"], ["Ability", b.ability && listed(b.ability.map(a => abilityName(a, b.species)))], ["IVs", wantIVs(b) || "Any"], ["EVs", wantEVs(b)], ["At level 100", wantStats(b)]]
  .filter(x => x[1]).map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("");
const owned = (c, b, who) => { const p = state.pokemon.find(x => x.id === c.id); return `<div class="who">${face(p.species, "", p.shiny, p.costume)}<div><div class="title">${p.alpha ? MARK + " " : ""}${worn(p)}${esc(N.sp(p.species))} ${sex(p.gender)}</div><div class="small muted">On <b class="own">${esc(account(p.account_id))}</b> · ${tr("Lv {0}", p.level ?? "?")} · ${esc(p.nature ? N.nt(p.nature) : "?")}${p.ability ? ` · ${esc(N.ab(p.ability))}` : ""}${p.hidden ? ` ${GEM}` : ""}${who && raider(who)?.ot ? ` · ${ownFor(p, who) ? "own OT" : `OT ${esc(p.ot || "unknown")}`}` : ""}</div></div></div>
    ${strip(p.ivs, meets(b, p), true)}${p.evs ? `<p class="small muted" style="margin:6px 0 0">EVs now: ${spread(Object.fromEntries(ref.stats.map((s, i) => [s, p.evs[i]]))) || "none"}</p>` : ""}${c.off.length ? `<ul class="rtodo off">${c.off.map(o => `<li class="${o[0] === "near" ? "near" : ""}">${esc(differs(o))}</li>`).join("")}</ul>` : ""}${c.todo.length ? `<ul class="rtodo">${c.todo.map(x => `<li>${x[0] === "ability" ? `Change its ability to ${abilityName(x[1], b.species)}` : esc(job(x, b, c.todo))}</li>`).join("")}</ul>` : ""}${c.better?.length ? `<p class="small" style="margin:8px 0 0"><b>To hit harder:</b> ${c.better.map(([kind, x]) => kind === "ability" ? `change its ability to ${esc(N.ab(x))}` : `teach it ${esc(N.mv(x))}`).join(", and ")}. It can go in without.</p>` : ""}`; };
const usedMove = c => ["Drought", "Drizzle"].includes(c.move) ? N.ab(c.move) : N.mv(c.move);
/* One turn of one position: what your own Pokémon there does. Other players' columns stay as the guide has them, unless you play all four. */
const turnCell = (r, pos, i, j, guide) => { const [move, name] = r.together || j === pos ? r.teams[j].turns[i] : [guide]; return (esc(usedMove({ move })) || "–") + (name ? `<br><small class="muted">${esc(N.sp(name))}</small>` : ""); };
/* The server picks the items, so that no two of the six hold the same one. */
const heldText = p => itemName(p.item) + (p.instead ? ` <span class="muted">(the guide says ${esc(N.it(p.instead))}, but another of your six holds it)</span>` : "");
const FIRST = ["Sucker Punch", "Bullet Punch", "Mach Punch", "Vacuum Wave", "Ice Shard", "Shadow Sneak", "Aqua Jet", "Quick Attack", "Extreme Speed"];          // priority moves: they go before the boss at any Speed
/* Its Speed on that turn against the boss's, so you can see who moves first. */
const raceText = ([mine, tail, boss, scarf], slow, move) => { const now = tail || mine, first = now > boss; return `<dt>Speed</dt><dd>${now}${[tail && " with Tailwind", scarf && " with Choice Scarf"].filter(Boolean).join(" and")} <span class="muted">(boss ${boss})</span><br><small class="muted">${FIRST.includes(move) ? "Moves first at any Speed: it's a priority move." : now === boss ? "A tie: either can move first." : first ? `${slow ? "Moves before the boss" : "Moves first"}${tail && mine <= boss ? ", but not without Tailwind" : ""}${scarf ? (tail && mine <= boss ? " and the Scarf" : ", but only with the Scarf") : ""}.` : "The boss moves first."}</small></dd>`; };
const jobText = (p, c, b) => { const [ivs, evs, nature] = jobNeeds(b, c); return (c ? `<dt>Uses</dt><dd>${esc(c.move ? usedMove(c) : "")}${c.chance ? ` <span class="muted">(hits ${c.chance}%)</span>` : ""}${c.safer ? `<br><small class="muted">Optional: ${esc(N.mv(c.safer))} hits 100%, for about the same damage on average.</small>` : ""}</dd>${c.speed ? raceText(c.speed, b.pace === "slow", c.move) : ""}${p.item ? `<dt>Item idea</dt><dd>${heldText(p)}</dd>` : ""}` : "") + `<dt>IV idea</dt><dd>${ivs}</dd><dt>EV idea</dt><dd>${evs}</dd>${nature ? `<dt>Nature idea</dt><dd>${nature}</dd>` : ""}${b.use?.includes("Tailwind") ? `<dt>Ability idea</dt><dd>Prankster, so it goes up before anyone else moves</dd>` : ""}`; };
function placeCard(r, pos, k, p, who) {
  const slot = r.positions[pos][k], c = chosenAt(p), b = slot[c ? c.build : 0], others = [...new Set(slot.map(x => x.species))].filter(n => n && n !== b.species), more = p.found.length + p.more - (c ? 1 : 0);
  return `<article class="mon rslot ${c ? "" : "buy"}"><div class="row between"><b class="small">${r.event ? `Turn ${k + 1}:` : `${k + 1}.`} ${esc(placeName(b))}</b>${stateChip(c)}</div>${r.lead?.[pos] === k + 1 ? `<div><span class="chip gold">Send out first</span></div>` : ""}
    ${c ? owned(c, b, who) : `<div class="who">${face(b.species)}<div class="small">${b.job ? "None of yours can do this yet" : `You don't have ${slot.length > 1 ? "any of the Pokémon that fit here" : "one yet"}`}${more ? " that can go in this team" : ""}.</div></div>`}
    <dl class="rbuild">${b.job ? jobText(p, c, b) : buildText(b, p, r.teams[pos].places)}</dl>${itemList(p, b, r.teams[pos].places)}${b.note ? `<p class="small muted">${esc(b.note)}</p>` : ""}
    ${others.length ? `<div class="small"><b>Or use:</b> ${esc(others.map(N.sp).join(", "))}</div>` : ""}
    ${!r.event && toBreed(r, pos, k) ? `<p class="small rneed" data-cost="${pos}|${k}"></p>` : ""}
    <div class="row rgo"><button class="btn" data-all="${k}">${b.job && !more ? "" : more || p.ideas.length ? `Other choices (${more + p.ideas.length})` : "Builds"}</button>${usable(c) || c?.status === "work" || !species[hatches(b.species)]?.target ? "" : `<button class="btn go" data-breed="${k}" data-b="${slot.indexOf(b)}">Plan a breed</button>`}</div></article>`;
}
function placeChoices(r, pos, k, who) {
  const slot = r.positions[pos][k], p = r.teams[pos].places[k], key = `${raidKey(r)}|${pos}|${k}`, picked = raidPicks()[key];
  const pick = id => { const all = { ...raidPicks() }; id ? all[key] = id : delete all[key]; remember({ raidPicks: all }); dlg.close(); raidsView(raidKey(r)); };
  open_(`<div class="stack"><div class="row between"><h2>Position ${pos + 1}, ${r.event ? `turn ${k + 1}: ${esc(placeName(slot[0]))}` : `place ${k + 1}`}</h2><button class="btn" data-close>${tr("Close")}</button></div>
    ${p.found.length ? `<div><h3>Yours that fit</h3><p class="small muted">${slot[0].job ? "Best first. Choose another if you'd rather bring it." : "Used one that isn't to the guide and it worked? Choose it, and it counts from now on."}</p><div class="rteam">${p.found.map(c => { const b = slot[c.build]; return `<article class="mon rslot"><div class="row between"><b class="small">${b.job ? `With ${esc(usedMove(c))}` : `As ${esc(N.sp(b.species))} with ${esc(b.moves.map(m => m.map(N.mv).join(" or ")).join(", "))}`}${elsewhere(r, pos, c.id) ? `<br><span class="muted">Now in position ${elsewhere(r, pos, c.id)}</span>` : ""}</b>${stateChip(c)}</div>${owned(c, b, who)}<div class="row rgo">${c.id === picked ? `<button class="btn" data-drop>Undo my choice</button>` : `<button class="btn ${c.id === p.use ? "" : "go"}" data-use="${c.id}">${c.id === p.use ? "Keep using this one" : "Use this one"}</button>`}</div></article>`; }).join("")}</div>${p.more ? `<p class="small muted">${p.more} more fit less well.</p>` : ""}</div>` : ""}
    ${slot[0].job ? "" : `<div><h3>Builds from the guide</h3><div class="rteam">${slot.map((b, i) => `<article class="mon rslot"><div class="who">${face(b.species)}<div class="title">${esc(N.sp(b.species))}</div></div><dl class="rbuild">${buildText(b)}</dl>${b.note ? `<p class="small muted">${esc(b.note)}</p>` : ""}${species[hatches(b.species)]?.target ? `<div class="row rgo"><button class="btn" data-plan="${i}">Plan a breed</button></div>` : ""}</article>`).join("")}</div></div>`}
    ${p.ideas.length ? `<div><h3>Not in the guide, but already know the move</h3><p class="small muted">Nobody has tested these for this raid. Ask your group first.</p><div class="tiles">${p.ideas.map(id => { const x = state.pokemon.find(q => q.id === id); return `<div class="tile tint" style="${tint(x.species)};cursor:default">${face(x.species, "", x.shiny)}<b>${esc(N.sp(x.species))}</b><small>${esc(account(x.account_id))}<br>${tr("Lv {0}", x.level ?? "?")}, ${esc(x.nature ? N.nt(x.nature) : "?")}${ownFor(x, who) ? "<br>own OT" : ""}</small></div>`; }).join("")}</div></div>` : ""}</div>`, true);
  $$("[data-use]", dlg).forEach(b => b.onclick = () => pick(+b.dataset.use));
  if ($("[data-drop]", dlg)) $("[data-drop]", dlg).onclick = () => pick(null);
  $$("[data-plan]", dlg).forEach(b => b.onclick = () => { dlg.close(); breedFor(slot[+b.dataset.plan]); });
}
/* What to breed for a build. A 30 is as good as the 31 a guide asks for. */
function breedWish(b) {
  const s = species[hatches(b.species)], final = species[b.species], at = final.abilities.indexOf(b.ability?.[0]);
  return { species: s.name, nature: b.nature?.length < 7 ? b.nature : [], ivs: Object.fromEntries(Object.entries(b.ivs || {}).filter(([, [lo]]) => lo > 0).map(([k, [lo]]) => [k, Math.min(lo, 30)])),
    ability: !b.ability ? "" : b.ability[0] === final.hidden ? s.hidden || "" : s.abilities[at] || "", moves: b.moves.map(c => c[0]).filter(m => s.egg.includes(m) && !final.natural?.includes(m)).slice(0, 4) };
}
/* Hands a build over to Plan a breed, without the Pokémon that already have a place in a raid team. */
function breedFor(b, known) {
  const w = breedWish(b);
  Object.assign(goal, w, { gender: "", alpha: false, shiny: false, costume: false, nature: known?.nature || w.nature[0] || "", spare: inTeams() });
  lastPlan = null; keep(); go("plan"); scrollTo(0, 0);
}

/* ---- What it costs to breed the Pokémon a team is still missing. Worked out one at a time, because each takes a second or so. */
const toBreed = (r, pos, k) => { const p = r.teams[pos].places[k], c = chosenAt(p), b = r.positions[pos][k][c ? c.build : 0]; return usable(c) || c?.status === "work" || !b.species ? null : b; };
const inTeams = () => [...new Set(raidData.flatMap(r => r.kind === "permanent" || raidKey(r) === saved.raid ? r.teams.flatMap(t => t.places.map(chosenAt).filter(c => usable(c) || c?.status === "work").map(c => c.id)) : []))].sort((a, b) => a - b);
const costs = { from: null, known: new Map(), run: 0 };
const costOf = x => x.cost + x.bought;
const costText = x => !x ? "Working out the cost…" : x.none ? "Can't be bred, so you have to catch or get one. Not in the total." : x.error_text ? `No cost: ${esc(x.error_text)}` :
  `<b>About ${money(costOf(x))} to breed</b><br><span class="muted">${breeds(x.breeds)}${x.buys ? `, and ${x.buys} ${x.buys === 1 ? "parent" : "parents"} to buy${x.hidden ? ` (${x.hidden} with its hidden ability, which can cost a lot more)` : ""}` : ", all from Pokémon you own"}${x.low ? `. It also needs a low ${x.low} IV, which isn't in the cost` : ""}</span>`;
async function costTeams(r) {
  const run = ++costs.run, prices = JSON.stringify(state.prices), seats = r.together ? [0, 1, 2, 3] : [Math.min(3, saved.raidPos ?? bestTeam(r))], spare = inTeams(), rows = [];
  if (costs.from !== state.pokemon || costs.prices !== prices) Object.assign(costs, { from: state.pokemon, prices, known: new Map() });
  for (const pos of seats) r.teams[pos].places.forEach((p, k) => { const b = toBreed(r, pos, k); if (b) rows.push({ pos, k, b, x: species[hatches(b.species)]?.target ? null : { none: true } }); });
  const show = () => {
    for (const { pos, k, x } of rows) { const el = $(`[data-cost="${pos}|${k}"]`); if (el) el.innerHTML = costText(x); }
    const box = $("#r-cost"), sum = l => l.reduce((n, { x }) => n + (x && "cost" in x ? costOf(x) : 0), 0), left = rows.filter(y => !y.x).length, get = rows.filter(y => y.x?.none).length, odd = rows.filter(y => y.x?.error_text).length;
    if (!box) return;
    box.innerHTML = !rows.length ? `<h3 style="margin:0">Nothing to breed</h3><p class="small muted" style="margin:0">You own something that fits every place${r.together ? "" : " in this position"}. What's left is on the cards below.</p>` :
      `<div class="row between"><h3 style="margin:0">Breeding cost${r.together ? " for all four" : " for this position"}: about ${money(sum(rows))}${left ? " so far" : ""}</h3>${left ? `<span class="muted small">Working out ${left} more…</span>` : ""}</div>
      ${r.together ? `<ul class="rcost">${seats.map(i => { const l = rows.filter(y => y.pos === i), n = l.filter(y => !y.x?.none).length; return `<li><span>Position ${i + 1}</span><b>${n ? money(sum(l)) : "$0"}</b><small class="muted">${n ? `${n} to breed` : "Nothing to breed"}</small></li>`; }).join("")}</ul>` : ""}
      <p class="small muted">Only for places where you own nothing that fits. Your raid Pokémon are never used as parents, and no parent is counted twice. ${get ? `${get} can't be bred and ${get === 1 ? "isn't" : "aren't"} counted. ` : ""}${odd ? `${odd} couldn't be worked out. ` : ""}Items and gender fees use your prices. Training, moves and ability items aren't included.</p>
      <label class="rprice small">Your price for each parent you have to buy (our default is a rough guess) <input id="r-parent" inputmode="numeric" value="${state.prices.parent}"></label>`;
    if ($("#r-parent")) $("#r-parent").onchange = async e => { try { state = await api("settings", { parent: parseInt(e.target.value.replace(/\D/g, "")) || 0 }); costTeams(r); } catch (x) { toast(x.message); } };
  };
  show();
  const old = () => run !== costs.run || tab !== "raids" || saved.raid !== raidKey(r);
  if (rows.some(y => !y.x)) await new Promise(ok => setTimeout(ok, 250));          // flicking through positions shouldn't queue up work for each
  if (old()) return;
  const taken = [];
  for (const row of rows) {
    if (row.x) continue;
    const ask = { ...breedWish(row.b), home: r.teams[row.pos].who, spare: [...spare, ...taken] }, key = JSON.stringify(ask);
    let x = costs.known.get(key);
    if (!x) {
      try { x = await api("raid-cost", ask); } catch (e) { x = { error_text: e.message }; }
      const low = Object.entries(row.b.ivs || {}).filter(([, [, hi]]) => hi < 30).map(([s]) => short(s));
      if (low.length) x.low = listed(low, "and");
      costs.known.set(key, x);
      if (old()) return;
    }
    row.x = x; taken.push(...x.uses || []);
    show();
  }
}
