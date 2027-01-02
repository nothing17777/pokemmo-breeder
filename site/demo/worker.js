// The planner, running in the background so the page never freezes.
const PY = "https://cdn.jsdelivr.net/pyodide/v0.28.3/full/", MINE = self.location.search === "?mine", DB = "/home/pyodide/list.sqlite";
importScripts(PY + "pyodide.js");
// The player's own list lives in this browser's storage (IndexedDB). It's never sent anywhere.
const shelf = (mode, use) => new Promise((done, fail) => {
  const open = indexedDB.open("pokemmo-breeder", 1);
  open.onupgradeneeded = () => open.result.createObjectStore("files");
  open.onerror = () => fail(open.error);
  open.onsuccess = () => { const db = open.result, t = db.transaction("files", mode), r = use(t.objectStore("files"));
    t.oncomplete = () => { db.close(); done(r.result); }; t.onabort = t.onerror = () => { db.close(); fail(t.error); }; };
});
const LOOKS = ["state", "sweep", "plan", "pair", "shiny", "hunt", "raids", "raid-cost", "read-export"];      // these change nothing
const ready = (async () => {
  const get = async f => { const r = await fetch(f); if (!r.ok) throw new Error(f); return r.arrayBuffer(); };
  const [py, zip, db, found] = await Promise.all([loadPyodide({ indexURL: PY, packages: ["sqlite3"] }), get("app.zip"), ...(MINE ? [] : [get("demo.sqlite"), get("found.json")])]);
  py.unpackArchive(zip, "zip", { extractDir: "/home/pyodide" });
  let stamp = 0;
  // Read again when another tab has saved since, so two open tabs can't undo each other.
  const load = async () => { const kept = await shelf("readonly", s => s.get("list")); if (kept && kept.stamp !== stamp) { py.FS.writeFile(DB, new Uint8Array(kept.bytes)); stamp = kept.stamp; } };
  const save = async () => { const next = Date.now() + Math.random(); await shelf("readwrite", s => s.put({ stamp: next, bytes: py.FS.readFile(DB) }, "list")); stamp = next; };
  let kept = true;
  if (MINE) await load().catch(() => { kept = false; });
  else { py.FS.writeFile(DB, new Uint8Array(db)); py.FS.writeFile("/home/pyodide/found.json", new Uint8Array(found)); }
  py.globals.set("mine", MINE);
  py.runPython(`import json, sys
sys.path.insert(0, "/home/pyodide")
import demo
app = demo.start("${DB}", [] if mine else json.load(open("/home/pyodide/found.json")), mine)`);
  const app = py.globals.get("app"), demo = py.globals.get("demo");
  return async (path, body) => {
    if (MINE && kept) await load();
    if (body instanceof ArrayBuffer) { py.FS.writeFile("/home/pyodide/dump.zip", new Uint8Array(body)); body = null; }
    const [status, data] = JSON.parse(demo.answer(app, path, body));
    if (MINE && status === 200 && !LOOKS.includes(path)) await save().catch(() => { kept = false; });
    return { status, data, unsaved: MINE && !kept && !LOOKS.includes(path) };
  };
})();
ready.then(() => postMessage({ ready: true }), () => postMessage({ failed: true }));
let turn = Promise.resolve();       // one at a time, so a save is finished before the next question
onmessage = ({ data: { id, path, body } }) => { turn = turn.then(async () => {
  try { postMessage({ id, ...await (await ready)(path, body) }); } catch { postMessage({ id, status: 500, data: { error: "The demo couldn't load its planner. Check your connection and reload the page." } }); }
}); };
