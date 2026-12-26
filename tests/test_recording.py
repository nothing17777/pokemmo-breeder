import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.recording import look, merge
from app.reference import Reference

REF = Reference()


def panel(name="Lv. 68 Milotic $", ivs="13/22/31/31/27/30", ability="Cute Charm", gold=60):
    rows = [(name, 0.4, 0, {"pink": 0, "blue": 900}), ("IVs:", 0.1, .2, {}), (ivs, 0.3, .2, {}), ("Nature:", 0.05, .37, {}),
            ("Quiet", 0.3, .37, {}), ("Ability:", 0.06, .45, {}), (ability, 0.3, .45, {"gold": gold}),
            ("Markings:", 0.05, .6, {}), ("Scald", 0.25, .7, {})]
    return [dict({"text": t, "x": x, "y": y, "w": 0.15, "h": 0.04}, **k) for t, x, y, k in rows]


def shot(i, cell, boxes, n=20, title="box", occ="111" + "0" * 57, **k):
    return dict({"i": i, "t0": i, "t1": i + n / 60, "n": n, "cell": cell, "occ": occ, "red": 0, "gold": 0, "title": title, "boxes": boxes}, **k)


class Merge(unittest.TestCase):
    def test_uneven_pace_and_missed_slot(self):
        found, missed = merge([shot(0, 0, panel(), 200), shot(1, 2, panel(ivs="1/2/3/4/5/6"), 3)], REF)
        self.assertEqual([f["slot"] for f in found], ["row 1, column 1", "row 1, column 3"])
        self.assertEqual(missed, [{"box": "box", "slot": "row 1, column 2"}])

    def test_panel_lagging_behind_outline(self):
        found, missed = merge([shot(0, 0, panel()), shot(1, 1, panel(), 4), shot(2, 1, panel(ivs="1/2/3/4/5/6")), shot(3, 2, panel(ivs="1/2/3/4/5/6"), 4)], REF)
        self.assertEqual([f["draft"]["ivs"][0] for f in found], [13, 1])
        self.assertEqual([m["slot"] for m in missed], ["row 1, column 3"])

    def test_empty_slot_is_never_filled(self):
        found, _ = merge([shot(0, 0, panel()), shot(1, 9, panel(), 60)], REF)
        self.assertEqual(len(found), 1)

    def test_real_twins_are_both_kept(self):
        self.assertEqual(len(merge([shot(0, 0, panel()), shot(1, 1, panel(), 20)], REF)[0]), 2)

    def test_revisits_and_covered_title(self):
        found, _ = merge([shot(0, 0, panel()), shot(1, 0, panel(), title="re: Calm /30/31/31 box"), shot(2, 0, panel())], REF)
        self.assertEqual(len(found), 1)

    def test_hover_text_on_both_sides_of_the_title(self):
        found, _ = merge([shot(0, 0, panel(), 200), shot(1, 1, panel(ivs="1/2/3/4/5/6"), 93, title="/30/31/31/31 box 1/0/0/0/0/0"),
                          shot(2, 1, panel(ivs="1/2/3/4/5/6"))], REF)
        self.assertEqual([f["box"] for f in found], ["box", "box"])

    def test_two_boxes_with_one_name(self):
        a = [shot(0, 0, panel()), shot(1, 1, panel(ivs="1/2/3/4/5/6")), shot(2, 2, panel(ivs="7/2/3/4/5/6"))]
        found, missed = merge(a + [shot(3, 0, panel(ivs="9/9/9/9/9/9"), occ="1" + "0" * 40 + "1" * 19)], REF)
        self.assertEqual([f["box"] for f in found], ["box", "box", "box", "box (2)"])
        self.assertEqual(len(missed), 19)

    def test_hover_box_over_the_edge(self):
        edge = [{"text": x, "x": 0.9, "y": y, "w": 0.1, "h": 0.04} for x, y in (("4/5/", 0.2), ("Natu", 0.37))]
        found, missed = merge([shot(0, 0, panel() + edge, occ="1" + "0" * 59)], REF)
        self.assertEqual((found[0]["draft"]["ivs"], found[0]["draft"]["nature"], missed), ([13, 22, 31, 31, 27, 30], "Quiet", []))

    def test_same_name_other_layout_even_on_a_quick_look(self):
        found, missed = merge([shot(0, 0, panel(), occ="1" * 60), shot(1, 0, panel(ivs="1/2/3/4/5/6"), 8, occ="1" + "0" * 59)], REF)
        self.assertEqual(([f["box"] for f in found], len(missed)), (["box", "box (2)"], 59))

    def test_misread_title_goes_to_the_box_with_that_layout(self):
        a, b = "11" + "0" * 58, "1" * 9 + "0" * 51
        found, _ = merge([shot(0, 0, panel(), 60, title="Xp train", occ=a), shot(1, 1, panel(ivs="1/2/3/4/5/6"), 10, title="Xiy train", occ=a),
                          shot(2, 0, panel(ivs="7/2/3/4/5/6"), 60, title="train", occ=b),
                          shot(3, 0, panel(ivs="7/2/3/4/5/6"), 15, title="/e train", occ=b)], REF)
        self.assertEqual([f["box"] for f in found], ["Xp train", "Xp train", "train"])

    def test_hover_box_beside_the_title(self):
        a = "111" + "0" * 57
        found, missed = merge([shot(0, 0, panel(), 200, title="B1", occ=a), shot(1, 1, panel(ivs="1/2/3/4/5/6"), 26, title="B1 Lv. 1 Eevee Type: Normal", occ=a),
                               shot(2, 2, panel(ivs="7/2/3/4/5/6"), 30, title=")eino / Dragon B1", occ=a),
                               shot(3, 0, panel(ivs="9/2/3/4/5/6"), 200, title="B1 2", occ="1" + "0" * 59)], REF)
        self.assertEqual(([f["box"] for f in found], missed), (["B1", "B1", "B1", "B1 2"], []))

    def test_cursor_on_an_empty_slot(self):
        self.assertEqual(merge([shot(0, 0, panel(), occ="11" + "0" * 58), shot(1, 1, [], 9, occ="11" + "0" * 58)], REF)[1], [])

    def test_lookalike_letters_in_a_box_name(self):
        shots = [shot(i, i, panel(ivs="%d/2/3/4/5/6" % i), title=t, occ="1111" + "0" * 56) for i, t in enumerate(["B3", "\u04123", "B3", "\u04123"])]
        found, missed = merge(shots, REF)
        self.assertEqual(({f["box"] for f in found}, len(found), missed), ({"B3"}, 4, []))

    def test_mistakes_seen_in_real_recordings(self):
        extra = lambda text, y, **k: dict({"text": text, "x": 0.3, "y": y, "w": 0.15, "h": 0.04}, **k)
        d = merge([shot(0, 0, panel(), red=44, gold=12)], REF)[0][0]["draft"]           # Fearow's wing in the corner isn't a star
        self.assertEqual((d["alpha"], d["shiny"]), (True, False))
        d = merge([shot(0, 0, panel() + [extra("ROAR", .6), extra("Snowscape", .76), extra("Т\u043eхіс", .82)])], REF)[0][0]["draft"]
        self.assertEqual(d["moves"], ["Scald", "Snowscape", "Toxic"])                     # markings aren't moves, Cyrillic look-alikes are read
        gem = panel(gold=0)
        next(b for b in gem if b["text"] == "Cute Charm").update(text="Marvel Scale", gem=20)
        r = merge([shot(0, 0, gem)], REF)[0][0]
        self.assertTrue(r["draft"]["hidden"])                                             # unlocked, though a normal ability is in use
        self.assertNotIn("ability", r["unsure"])

    def test_what_is_shown_while_reading(self):
        now = look(shot(0, 0, panel(), red=36), REF)
        self.assertEqual((now["draft"]["species"], now["draft"]["alpha"], now["box"], len(now["marks"])), ("Milotic", True, "box", 5))
        self.assertIsNone(look(shot(0, 0, panel()[:1]), REF))

    def test_nature_power_is_a_move(self):
        extra = {"text": "Nature Power", "x": .3, "y": .76, "w": .2, "h": .04}
        d = merge([shot(0, 0, panel() + [extra])], REF)[0][0]["draft"]
        self.assertEqual((d["nature"], "Nature Power" in d["moves"]), ("Quiet", True))

    def test_stats_give_a_misread_away(self):
        for ivs, wrong in (("26/19/28/11/31/31", False), ("26/19/28/11/31/21", True)):
            boxes = panel("Lv. 66 Fearow $", ivs, "Sniper")
            next(b for b in boxes if b["text"] == "Quiet")["text"] = "Jolly"
            boxes += [{"text": t, "x": x, "y": .1, "w": .15, "h": .04} for t, x in (("Stats:", .1), ("178/136/109/82/105/172", .3))]
            self.assertEqual("ivs" in merge([shot(0, 0, boxes)], REF)[0][0]["unsure"], wrong)

    def test_marks(self):
        d = merge([shot(0, 0, panel(), red=36)], REF)[0][0]["draft"]
        self.assertEqual((d["alpha"], d["shiny"], d["hidden"], d["gender"]), (True, False, True, "M"))
        d = merge([shot(0, 0, panel("Lv. 7 Nidoranơ'", ability="Rivalry", gold=0), gold=35)], REF)[0][0]["draft"]
        self.assertEqual((d["species"], d["shiny"], d["hidden"]), ("Nidoran♂", True, False))


if __name__ == "__main__":
    unittest.main()
