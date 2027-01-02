"""The app putting a new version of itself in place."""
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import update

DATA = b"a new version" * 1000
SHA = hashlib.sha256(DATA).hexdigest()


def release(tag="v9.1.0", **more):
    return {"tag_name": tag, "assets": [{"name": "other.zip", "digest": "sha256:" + "0" * 64, "size": 1, "browser_download_url": update.FILES + "x"},
                                        dict({"name": update.asset(), "digest": "sha256:" + SHA, "size": len(DATA), "browser_download_url": update.FILES + tag + "/" + update.asset()}, **more)]}


class Update(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name).resolve()
        for k, v in {"VERSION": "9.0.0", "DIR": self.dir / "update", "now": {"state": "idle"}}.items():
            p = mock.patch.object(update, k, v)
            p.start()
            self.addCleanup(p.stop)

    def newest(self, found):
        with mock.patch.object(update, "fetch", lambda url: io.BytesIO(json.dumps(found).encode())):
            return update.newest()

    def test_only_a_newer_release_from_this_project_with_a_known_checksum(self):
        self.assertEqual(self.newest(release())[0::3], ("9.1.0", SHA))
        self.assertEqual(self.newest(release("v9.0.10"))[0], "9.0.10")
        for bad in (release("v9.0.0"), release("v8.9.9"), release("nightly"), release(digest=None), release(digest="md5:1"), release(browser_download_url="https://example.com/x"), release(name="x"), dict(release(), assets=[])):
            with self.assertRaises(update.UpdateError):
                self.newest(bad)

    def test_a_download_that_differs_is_thrown_away(self):
        to = self.dir / "f"
        for data, good in ((DATA, True), (DATA[:-1], False), (DATA + b"x", False), (b"b" + DATA[1:], False)):
            with mock.patch.object(update, "fetch", lambda url: io.BytesIO(data)):
                if good:
                    update.download("x", len(DATA), SHA, to)
                    self.assertEqual((to.read_bytes(), update.now["done"]), (DATA, len(DATA)))
                else:
                    self.assertRaises(update.UpdateError, update.download, "x", len(DATA), SHA, to)
                    self.assertFalse(to.exists())

    def test_no_internet_leaves_everything_as_it_was(self):
        def no(url):
            raise OSError("offline")
        with mock.patch.object(update, "fetch", no):
            update.work()
        self.assertEqual(update.now["state"], "error")
        self.assertIn("internet connection", update.now["error"])

    def test_a_copy_that_isnt_installed_or_has_its_own_teams_doesnt_update(self):
        self.assertFalse(update.can())          # running from the project
        self.assertRaises(update.UpdateError, update.start)
        with mock.patch.multiple(update, PACKED=True, OWN=True, BUNDLE=self.dir):
            self.assertFalse(update.can())
        if os.name != "nt":
            with mock.patch.multiple(update, PACKED=True, OWN=False, BUNDLE=self.dir):
                self.assertTrue(update.can())
            with mock.patch.multiple(update, PACKED=True, OWN=False, BUNDLE=Path("/private/var/x/AppTranslocation/y/d/PokeMMO Breeder.app")):
                self.assertFalse(update.can())

    @unittest.skipIf(os.name == "nt", "the Windows installer does this part")
    def test_it_waits_for_the_app_to_close_and_keeps_the_old_one_if_it_has_to(self):
        (self.dir / "update").mkdir()
        app, new = self.dir / "Some App.app", self.dir / ".Some App.app.new"
        swap = update.SWAP.replace('open "$3"', 'touch "$3/opened"')
        for there in (True, False):
            app.mkdir(exist_ok=True)
            (app / "opened").unlink(missing_ok=True)
            (app / "which").write_text("old")
            if there:
                new.mkdir()
                (new / "which").write_text("new")
            window = subprocess.Popen(["sleep", "1"])
            with mock.patch.object(update, "SWAP", swap):
                helper = update.swap_mac(new, app, window.pid)
            time.sleep(.5)
            self.assertEqual((app / "which").read_text(), "old")            # still open
            window.wait()
            helper.wait(timeout=10)
            self.assertEqual(((app / "which").read_text(), (app / "opened").exists()), ("new" if there else "old", True))


class InABrowser(unittest.TestCase):
    def test_the_browser_version_starts_without_what_a_browser_lacks(self):
        """site/demo runs this same code in Pyodide, which leaves these modules out."""
        code = """import sys, json
sys.modules.update(dict.fromkeys(["ssl", "lzma", "tkinter", "readline", "curses", "winreg", "msvcrt"]))
sys.path[:0] = [".", "site/demo"]
import demo
app = demo.start(sys.argv[1], [], True)
for path in ("state", "raids"):
    status, reply = json.loads(demo.answer(app, path, "{}"))
    assert status == 200, (path, reply)
    assert path != "state" or not reply["can_update"]
"""
        with tempfile.TemporaryDirectory() as tmp:
            run = subprocess.run([sys.executable, "-c", code, str(Path(tmp) / "list.sqlite")], cwd=Path(__file__).resolve().parent.parent, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)


if __name__ == "__main__":
    unittest.main()
