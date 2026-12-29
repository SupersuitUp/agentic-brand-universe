"""A Style Pack as a checked record (SPEC §4.7, v0.69): `abu check-pack`, and `validate` for the packs inside a universe.
Until v0.69 only the scope and the sounds of a pack were validated, so a pack outside a universe was checked by nothing."""
import hashlib
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from agenticstory.cli import main
from agenticstory.pack import STANDARD, approval, pack_problems
from agenticstory.store import CanonStore


class PackTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="abu-pack-"))
        self.dir = self.root / "reference" / "style" / "flat-poster"
        (self.dir / "refs").mkdir(parents=True)
        for n in "abc":
            (self.dir / "refs" / f"{n}.png").write_bytes(b"png" + n.encode())
        (self.root / "canon" / "entities").mkdir(parents=True)
        (self.root / "universe.json").write_text(json.dumps({"id": "t", "name": "T", "assetRoot": ".", "identity": {}}))

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def pack(self, **over):
        p = {"standard": STANDARD, "id": "flat-poster", "name": "Flat poster", "anchor": "refs/a.png",
             "refs": ["refs/a.png", "refs/b.png", "refs/c.png"], "palette": {"ground": ["#F6E7C5"]},
             "styleLine": "flat shapes, crisp edges", "rejectedPoles": ["gradients"], "gate": ["every shape is flat"],
             "textPolicy": "none", "maxElements": 3}
        p.update(over)
        return {k: v for k, v in p.items() if v is not ...}

    def write(self, p):
        (self.dir / "pack.json").write_text(json.dumps(p))

    def bless(self, ref="refs/a.png", **over):
        m = {"ref": ref, "sha256": hashlib.sha256((self.dir / ref).read_bytes()).hexdigest(), "blessedBy": "Ada Reyes", "blessedOn": "2026-12-20", **over}
        (self.dir / (ref + ".blessed.json")).write_text(json.dumps(m))

    def run_check(self, *a):
        with redirect_stdout(io.StringIO()) as out:
            code = main(["check-pack", str(self.dir), *a])
        return code, out.getvalue()

    def refused(self, word, **over):
        got = pack_problems(self.pack(**over), self.dir, "p")
        self.assertTrue(any(word in g for g in got), (word, over, got))

    def test_a_sound_pack_passes_everywhere(self):
        self.write(self.pack())
        self.assertEqual(pack_problems(self.pack(), self.dir, "p"), [])
        self.assertEqual(self.run_check()[0], 0)
        self.assertEqual([p for p in CanonStore(self.root).validate_canon() if "flat-poster" in p], [])

    def test_each_defect_is_named(self):
        for word, over in (("standard", {"standard": STANDARD[:-1] + "2"}), ("standard", {"standard": None}),
                           ("id", {"id": "Flat Poster"}), ("name", {"name": ""}), ("styleLine", {"styleLine": ...}),
                           ("anchor", {"anchor": ...}), ("anchor", {"anchor": "refs/z.png"}), ("refs", {"refs": "refs/a.png"}),
                           ("refs", {"refs": []}), ("anchorSubject", {"anchorSubject": 3}), ("anchor", {"anchor": []}), ("same picture", {"refs": ["refs/a.png", "refs/a.png", "refs/b.png"]}),
                           ("not in the pack", {"refs": ["refs/a.png", "refs/b.png", "refs/gone.png"]}),
                           ("inside the pack", {"refs": ["refs/a.png", "refs/b.png", "../../../universe.json"]}),
                           ("refs", {"refs": ["refs/a.png", "refs/b.png", 3]}), ("palette", {"palette": "teal"}),
                           ("palette", {"palette": {"ground": "#FFF"}}), ("rejectedPoles", {"rejectedPoles": "neon"}),
                           ("gate", {"gate": []}), ("gate", {"gate": ["ok", ""]}), ("textPolicy", {"textPolicy": ...}),
                           ("textPolicy", {"textPolicy": "some"}), ("maxElements", {"maxElements": 0}), ("maxElements", {"maxElements": True}),
                           ("requiredEntities", {"requiredEntities": "mark"}), ("scope", {"scope": "readers only"})):
            with self.subTest(word=word, over=over):
                self.refused(word, **over)

    def test_a_look_with_no_fixed_colours_leaves_the_palette_out(self):
        self.assertEqual(pack_problems(self.pack(palette=...), self.dir, "p"), [])

    def test_one_picture_is_never_counted_twice(self):
        (self.dir / "refs" / "copy.png").write_bytes((self.dir / "refs" / "a.png").read_bytes())
        for refs in (["refs/a.png", "./refs/a.png"], ["refs/a.png", "refs//a.png"], ["refs/a.png", "refs/../refs/a.png"]):
            self.refused("plain path", refs=refs)
        self.refused("same picture", refs=["refs/a.png", "refs/copy.png"])

    def test_a_path_that_only_works_on_this_computer_is_refused(self):
        full = str((self.dir / "refs" / "a.png").resolve())
        self.refused("plain path", refs=[full, "refs/b.png"], anchor=full)
        self.refused("plain path", refs=["refs/a.png", "refs\\b.png"])
        self.refused("plain path", refs=["refs/a.png", "refs/b\0.png"])

    def test_a_home_mark_or_a_file_that_is_no_picture_is_refused(self):
        (self.dir / "~").mkdir(); (self.dir / "~" / "a.png").write_bytes(b"x")
        self.refused("plain path", refs=["~/a.png", "refs/b.png"])
        self.write(self.pack())
        self.refused("not a picture", refs=["pack.json"], anchor="pack.json")

    def test_a_picture_that_cannot_be_opened_is_reported(self):
        import os
        if os.name == "nt" or os.geteuid() == 0:
            self.skipTest("this account can open every file")
        self.bless(); f = self.dir / "refs" / "a.png"; f.chmod(0)
        try:
            got = pack_problems(self.pack(gate=[]), self.dir, "p")
            state = approval(self.dir, "refs/a.png")[0]
        finally:
            f.chmod(0o644)
        self.assertEqual(state, "BAD", "an unopened picture was not shown to have changed")
        self.assertTrue(any("cannot be opened" in g for g in got), got); self.assertTrue(any("gate" in g for g in got))

    def test_a_bad_entry_does_not_hide_the_others(self):
        got = pack_problems(self.pack(refs=["refs/a.png", None, "refs/gone.png"]), self.dir, "p")
        self.assertEqual(len(got), 2, got)

    def test_a_count_outside_3_to_8_is_advice(self):
        self.write(self.pack(refs=["refs/a.png"])); code, out = self.run_check()
        self.assertEqual(code, 0); self.assertIn("3 to 8", out)

    def test_every_defect_at_once(self):
        got = pack_problems(self.pack(gate=[], textPolicy="some", styleLine=""), self.dir, "p")
        self.assertEqual(len(got), 3, got)

    def test_a_link_out_of_the_pack_is_outside_it(self):
        (self.root / "x.png").write_bytes(b"x")
        (self.dir / "refs" / "x.png").symlink_to(self.root / "x.png")
        self.refused("outside the pack", refs=["refs/a.png", "refs/b.png", "refs/x.png"])

    def test_a_changed_picture_loses_its_approval(self):
        self.write(self.pack()); self.bless(); self.bless("refs/b.png")
        code, out = self.run_check()
        self.assertEqual(code, 0); self.assertIn("2 of 3", out)
        (self.dir / "refs" / "a.png").write_bytes(b"another picture")
        self.refused("changed since")
        self.assertEqual(self.run_check()[0], 1)

    def test_an_approval_with_nobody_or_nothing_behind_it_is_refused(self):
        self.bless(blessedBy=""); self.refused("blessedBy")
        self.bless(blessedOn="yesterday"); self.refused("blessedOn")
        self.bless(blessedOn="2026-02-30"); self.refused("blessedOn")
        self.bless(blessedOn="2026-12-20T17:30:18+00:00"); self.assertEqual(approval(self.dir, "refs/a.png")[0], "blessed")
        self.bless(blessedBy="", blessedOn="", sha256="")
        why = approval(self.dir, "refs/a.png")[1]
        for word in ("blessedBy", "blessedOn", "64"):
            self.assertIn(word, why)
        self.bless(sha256="9f2c1e"); self.refused("64")
        m = self.dir / "refs/a.png.blessed.json"
        m.write_text("{not json"); self.refused("not readable")
        m.unlink(); m.symlink_to(self.root / "nowhere.json"); self.refused("not readable")
        m.unlink(); (self.root / "yes.json").write_text("{}"); m.symlink_to(self.root / "yes.json"); self.refused("outside the pack")

    def test_an_unapproved_anchor_is_said_out_loud_and_not_refused(self):
        self.write(self.pack()); self.bless("refs/b.png")
        code, out = self.run_check()
        self.assertEqual(code, 0); self.assertIn("1 of 3", out); self.assertIn("anchor", out)

    def test_validate_checks_a_stamped_pack_and_leaves_an_older_one_to_the_lint(self):
        self.write(self.pack(gate=[]))
        self.assertTrue(any("gate" in p for p in CanonStore(self.root).validate_canon()))
        self.write(self.pack(gate=[], standard=...))
        self.assertEqual([p for p in CanonStore(self.root).validate_canon() if "gate" in p], [])
        (self.dir / "pack.json").write_text("{")
        self.assertTrue(any("flat-poster" in p for p in CanonStore(self.root).validate_canon()), "a broken file is not a pass")
        self.write(self.pack(standard="style-pack"))
        self.assertTrue(any("standard" in p for p in CanonStore(self.root).validate_canon()))

    def test_check_pack_holds_an_older_pack_to_the_rules_too(self):
        self.write(self.pack(standard=...)); code, out = self.run_check()
        self.assertEqual(code, 1); self.assertIn("standard", out)

    def test_check_pack_cannot_judge_what_is_not_a_pack(self):
        self.assertEqual(self.run_check()[0], 2)
        (self.dir / "pack.json").write_text("[1]")
        self.assertEqual(self.run_check()[0], 2)
        (self.dir / "pack.json").write_text("{")
        self.assertEqual(self.run_check()[0], 2)

    def test_a_malformed_pack_is_reported_not_a_crash(self):
        (self.root / "reference" / "out.png").write_bytes(b"x")
        for p in ({"anchor": []}, {"refs": [[], {}], "anchor": {}}, {"refs": ["../../out.png"], "anchor": "../../out.png"}):
            self.write(p); code, out = self.run_check()
            self.assertEqual(code, 1); self.assertIn("0 of", out)
        (self.dir / "pack.json").write_text("{"); code, out = self.run_check("--json")
        self.assertEqual(code, 2); self.assertIn("error", json.loads(out))

    def test_json(self):
        self.write(self.pack(gate=[])); code, out = self.run_check("--json")
        got = json.loads(out)
        self.assertEqual(code, 1); self.assertEqual(len(got["problems"]), 1); self.assertEqual(got["refs"]["refs/a.png"], "unblessed")


if __name__ == "__main__":
    unittest.main()
