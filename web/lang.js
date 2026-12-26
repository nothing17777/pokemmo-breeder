"use strict";
/* Languages. The app is written in English, and lang/<code>.js holds the same texts in another language.
   Anything missing there simply stays English. Names of Pokemon, moves and so on come from lang/names-<code>.js. */
const LANGS = { en: "English", es: "Español", "pt-BR": "Português (Brasil)", fr: "Français", de: "Deutsch", it: "Italiano", zh: "简体中文" };
const LANG = (() => {
  let own; try { own = localStorage.getItem("lang"); } catch {}
  if (LANGS[own]) return own;
  for (const l of navigator.languages || [navigator.language || "en"]) {
    if (/^zh-(hant|tw|hk|mo)/i.test(l)) continue;
    const hit = Object.keys(LANGS).find(k => k.split("-")[0] === l.toLowerCase().split("-")[0]); if (hit) return hit;
  }
  return "en";
})();
document.documentElement.lang = LANG === "zh" ? "zh-Hans" : LANG;
if (LANG !== "en") document.write(`<script src="lang/${LANG}.js"><\/script><script src="lang/names-${LANG}.js"><\/script>`);

const words = part => (window.WORDS || {})[part] || {}, nameList = kind => (window.NAMES || {})[kind] || {};
const put = (s, a) => s.replace(/\{(\d)\}/g, (_, i) => a[i]);
const number = n => n.toLocaleString(LANG === "en" ? "en-US" : LANG);
/* tr("Step {0} of {1}", 2, 5): the text in the player's language. trn picks between one and many by the number, which is {0}. */
const tr = (text, ...a) => put(words("screen")[text] ?? text, a);
const trn = (n, one, many, ...a) => tr(n === 1 || n === 0 && /^(fr|pt)/.test(LANG) ? one : many, number(n), ...a);
const either = list => list.length > 1 ? tr("{0} or {1}", list.slice(0, -1).join(", "), list.at(-1)) : list[0] ?? "";
const both = list => list.length > 1 ? tr("{0} and {1}", list.slice(0, -1).join(", "), list.at(-1)) : list[0] ?? "";
/* Names. The list on disk and the planner always use the English ones; these are only for showing. */
const N = {
  sp(n) {
    const own = nameList("species"); if (!n || LANG === "en" || own[n]) return own[n] || n;
    let m;
    if (m = /^baby of (.+)$/.exec(n)) return tr("baby of {0}", N.sp(m[1]));
    if (m = /^(.+) that knows (.+)$/.exec(n)) return tr("{0} that knows {1}", N.sp(m[1]), N.mv(m[2]));
    if (m = /^any (.+)-group Pokémon$/.exec(n)) return tr("any {0}-group Pokémon", N.eg(m[1]));
    if (n.includes(" / ")) return n.split(" / ").map(N.sp).join(" / ");
    return n.includes(" or ") ? either(n.split(" or ").map(N.sp)) : n;
  },
  nt: n => String(n ?? "").split(" / ").map(x => nameList("natures")[x] || x).join(" / "),
  mv: n => nameList("moves")[n] || n, ab: n => nameList("abilities")[n] || n, ty: n => nameList("types")[n] || n,
  eg: n => nameList("groups")[n] || n.replace(/^Water(?=[ABC]$)/, "Water "), it: n => nameList("items")[n] || n,
  /* What the player typed, back to the English name. Their own language goes first: French "Barrage" is Block, not the English Barrage. */
  back(kind, typed, all) { const k = typed.trim().toLowerCase(), own = nameList(kind); return all.find(n => (own[n] || n).toLowerCase() === k) || all.find(n => n.toLowerCase() === k); },
};
/* Messages from the planner arrive in English with the names already filled in, so they're matched against its known sentences. */
const RULES = () => RULES.list ??= Object.entries(words("engine")).filter(([k]) => k.includes("{0}")).sort((a, b) => b[0].length - a[0].length)
  .map(([k, v]) => { const order = []; return [new RegExp("^" + k.replace(/[.*+?^$()|[\]\\]/g, "\\$&").replace(/\{(\d)\}/g, (_, i) => { order.push(+i); return "(.+?)"; }) + "$"), order, v]; });
function msg(text) {
  if (LANG === "en" || !text) return text;
  const known = words("engine")[text] ?? words("screen")[text]; if (known) return known;
  for (const [rx, order, to] of RULES()) { const m = rx.exec(text); if (m) { const a = []; order.forEach((i, j) => { a[i] = part(m[j + 1]); }); return put(to, a); } }
  return text;
}
function part(x) { const s = N.sp(x); if (s !== x) return s; for (const k of ["mv", "ab", "nt", "it", "eg"]) if (N[k](x) !== x) return N[k](x); return msg(x); }
