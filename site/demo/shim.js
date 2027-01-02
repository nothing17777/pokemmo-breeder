// Answers the app's requests inside the page: first looks are ready-made, the rest go to the planner in worker.js.
// With ?mine in the address it's the player's own list instead, kept in this browser by worker.js.
{
  const MINE = new URLSearchParams(location.search).has("mine"), list = MINE ? "mine" : "demo";
  if (!MINE) localStorage.setItem("breeder", JSON.stringify({ tab: "sweep", role: "raid-atk" }));
  else if (localStorage.getItem("breeder-list") !== "mine") localStorage.setItem("breeder", JSON.stringify({ tab: "box" }));
  localStorage.setItem("breeder-list", list);
  document.querySelectorAll("[data-list]").forEach(el => { el.hidden = el.dataset.list !== list; });
  const real = window.fetch.bind(window), waiting = {}, first = real("first.json").then(r => r.json());
  let worker, count = 0, changed = false, up = false;
  const note = t => { const el = document.getElementById("demo-note"); if (el) el.textContent = t; };
  const boot = () => {
    if (worker) return;
    worker = new Worker(MINE ? "worker.js?mine" : "worker.js");
    worker.onmessage = ({ data: m }) => { if (m.ready) { up = true; note(""); } else if (m.failed) note("The planner couldn't load. Reload to try again."); else { if (m.unsaved) note("This browser couldn't save your list, so it'll be gone when you close the page."); waiting[m.id](m); delete waiting[m.id]; } };
    worker.onerror = () => { note("The planner couldn't load. Reload to try again."); for (const id in waiting) { waiting[id]({ status: 500, data: { error: "The demo couldn't load its planner. Check your connection and reload the page." } }); delete waiting[id]; } };
  };
  const ask = (path, body) => new Promise(done => { boot(); if (!up) note("Starting the planner, a few seconds…"); waiting[++count] = done; worker.postMessage({ id: count, path, body }); });
  const ready = (d, path, b) => {
    if (changed) return;
    if (path === "state") return d.state;
    if (b?.shiny || b?.costume || b?.accounts?.length || b?.use_alpha || b?.use_raid) return;
    if (path === "sweep" && b.minimum === 31) return d.sweeps[b.role + "|" + b.alpha];
    if (path === "plan" && !b.moves.length && !b.ability && !b.gender) return d.plans[[b.species, b.nature, b.alpha, ...["hp", "atk", "def", "spa", "spd", "spe"].map(s => b.ivs[s] || "")].join("|")];
  };
  window.fetch = async (url, o = {}) => {
    if (!String(url).startsWith("/api/")) return real(url, o);
    const path = url.slice(5), d = await first;
    if (path === "reference") return Response.json(d.reference);
    if (path === "export-ready") return Response.json({ at: null });
    let out = MINE ? null : ready(d, path, o.body && JSON.parse(o.body));
    if (out) return Response.json(out);
    if (!["state", "sweep", "plan", "pair", "shiny", "hunt", "raids", "raid-cost"].includes(path)) changed = true;
    out = await ask(path, o.body instanceof Blob ? await o.body.arrayBuffer() : o.body);
    return Response.json(out.data, { status: out.status });
  };
  if (MINE) boot();
  for (const e of ["pointerdown", "pointermove", "keydown"]) addEventListener(e, boot, { once: true, passive: true });
}
