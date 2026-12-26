// The planner, running in the background so the page never freezes.
const PY = "https://cdn.jsdelivr.net/pyodide/v0.28.3/full/";
importScripts(PY + "pyodide.js");
const ready = (async () => {
  const [py, zip, db, found] = await Promise.all([loadPyodide({ indexURL: PY, packages: ["sqlite3"] }),
    ...["app.zip", "demo.sqlite", "found.json"].map(async f => { const r = await fetch(f); if (!r.ok) throw new Error(f); return r.arrayBuffer(); })]);
  py.unpackArchive(zip, "zip", { extractDir: "/home/pyodide" });
  py.FS.writeFile("/home/pyodide/demo.sqlite", new Uint8Array(db));
  py.FS.writeFile("/home/pyodide/found.json", new Uint8Array(found));
  py.runPython(`import json, sys
sys.path.insert(0, "/home/pyodide")
import demo
app = demo.start("/home/pyodide/demo.sqlite", json.load(open("/home/pyodide/found.json")))`);
  const app = py.globals.get("app"), demo = py.globals.get("demo");
  return (path, body) => demo.answer(app, path, body);
})();
ready.then(() => postMessage({ ready: true }), () => postMessage({ failed: true }));
onmessage = async e => { try { const [status, data] = JSON.parse((await ready)(e.data.path, e.data.body)); postMessage({ id: e.data.id, status, data }); } catch { postMessage({ id: e.data.id, status: 500, data: { error: "The demo couldn't load its planner. Check your connection and reload the page." } }); } };
