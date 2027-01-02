"""Every text the app shows has to exist in every language, with the same blanks and the same bold parts."""
import ast
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEXT = r'"((?:[^"\\]|\\.)*)"'
FILES = sorted(p for p in (ROOT / "web/lang").glob("*.js") if not p.name.startswith("names-"))


def load(path):
    return json.loads(path.read_text(encoding="utf-8").split("=", 1)[1].strip().rstrip(";"))


def screen_texts():
    js = (ROOT / "web/app.js").read_text(encoding="utf-8")
    a, b = js.index("/* Shows the reading as it happens"), js.index("/* ----------------------------------------------------------------- start")
    js = js[:a] + js[b:] + (ROOT / "web/lang.js").read_text(encoding="utf-8") + (ROOT / "web/sync.js").read_text(encoding="utf-8")      # the old scanner's screens stay English
    found = [json.loads('"%s"' % t) for t in re.findall(r"\btr\(" + TEXT, js)]
    for m in re.finditer(r"\btrn\([^\"]*?" + TEXT + ", " + TEXT, js):
        found += [json.loads('"%s"' % t) for t in m.groups()]
    return set(found) | set(re.findall(r"data-tr>([^<]+)<", (ROOT / "web/index.html").read_text(encoding="utf-8")))


def planner_texts():
    """Whole sentences in the parts of the app that answer the screen, with %s turned into {0}, {1}..."""
    out = set()
    for name in ("planner", "store", "hunt", "shiny", "export", "sync", "update"):
        tree = ast.parse((ROOT / "app" / (name + ".py")).read_text(encoding="utf-8"))
        notes = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef)) and isinstance(n.body[0], ast.Expr)}
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in notes and re.match(r"(%s|[A-Z]).* .*\.\s?$", n.value):
                count = iter(range(9))
                text = re.sub("%[sd]", lambda _: "{%d}" % next(count), n.value)
                out.add(text + "{0}" if text.endswith(" ") else text)        # followed by how to make the file
    return out


class Languages(unittest.TestCase):
    def test_nothing_is_missing_or_broken(self):
        self.assertEqual([p.stem for p in FILES], ["de", "es", "fr", "it", "pt-BR", "zh"])
        screen, planner, engine = screen_texts(), planner_texts(), None
        self.assertGreater(len(screen), 400)
        for p in FILES:
            words = load(p)
            with self.subTest(p.stem):
                self.assertEqual(set(words["screen"]) ^ screen, set())
                self.assertEqual(planner - set(words["engine"]), set())
                engine = engine or set(words["engine"])
                self.assertEqual(set(words["engine"]), engine)
                for part in words.values():
                    for en, own in part.items():
                        for what in (r"\{\d\}", r"</?\w+>"):
                            count = (lambda x: sorted(x)) if what.startswith("<") else set
                            self.assertEqual(count(re.findall(what, en)), count(re.findall(what, own)), (en, own))
                        self.assertNotIn('"', own)
                        self.assertTrue(own.strip())

    def test_names_can_be_typed_back(self):
        ref = json.loads((ROOT / "data/reference.json").read_text(encoding="utf-8"))
        species = {s["name"] for s in (ref["species"].values() if isinstance(ref["species"], dict) else ref["species"])}
        for p in FILES:
            names = load(p.with_name("names-" + p.name))
            for kind, all_ in (("species", species), ("moves", set(ref["moves"]))):
                own = names[kind]
                self.assertLessEqual(set(own), all_)
                self.assertEqual(len(set(own.values())), len(own), (p.stem, kind))       # no two share a name


if __name__ == "__main__":
    unittest.main()
