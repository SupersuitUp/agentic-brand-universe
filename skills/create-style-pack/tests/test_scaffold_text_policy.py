"""scaffold.py writes textPolicy and refuses without it (gap G41, #44).

SPEC 4.7 made textPolicy REQUIRED on new packs in v0.12 and the scaffolder could not write it,
so every new pack silently fell back to 'diegetic', including one whose gate forbids every glyph.
"""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

SCAFFOLD = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "scaffold.py"
LINT = pathlib.Path(__file__).resolve().parents[2] / "lint-universe" / "scripts" / "lint.py"
PNG = b"\x89PNG\r\n\x1a\n"


class TestTextPolicy(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.src = pathlib.Path(self.t.name) / "src"
        self.src.mkdir()
        self.args = []
        for n in ("a", "b", "c"):
            (self.src / f"{n}.png").write_bytes(PNG + n.encode())
            self.args += ["--ref", str(self.src / f"{n}.png")]

    def tearDown(self):
        self.t.cleanup()

    def scaffold(self, *extra):
        out = pathlib.Path(self.t.name) / "pack"
        r = subprocess.run([sys.executable, str(SCAFFOLD), "--dir", str(out), "--id", "p",
                            "--name", "P", "--anchor", str(self.src / "a.png"), *self.args,
                            "--style-line", "x", "--gate", "no glyph anywhere", *extra],
                           capture_output=True, text=True)
        return r, out

    def test_refuses_without_a_text_policy(self):
        r, _ = self.scaffold()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--text-policy", r.stderr)

    def test_writes_the_declared_policy(self):
        r, out = self.scaffold("--text-policy", "none")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads((out / "pack.json").read_text())["textPolicy"], "none")

    def test_sounds_are_named_by_role_and_absent_unless_asked_for(self):
        r, out = self.scaffold("--text-policy", "none", "--sound", "intro=warm-sting", "--sound", "error=soft-buzz")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads((out / "pack.json").read_text())["sounds"],
                         {"intro": "warm-sting", "error": "soft-buzz"})
        self.scaffold("--text-policy", "none")
        self.assertNotIn("sounds", json.loads((out / "pack.json").read_text()))
        r, _ = self.scaffold("--text-policy", "none", "--sound", "warm-sting")
        self.assertIn("--sound takes role=sound-id", r.stderr)

    def test_a_rebuild_that_breaks_the_standard_leaves_the_working_pack_alone(self):
        r, out = self.scaffold("--text-policy", "none")
        before = (out / "pack.json").read_text()
        r, _ = self.scaffold("--text-policy", "none", "--id", "Flat Poster")
        self.assertNotEqual(r.returncode, 0); self.assertIn("kebab-case", r.stderr)
        self.assertEqual((out / "pack.json").read_text(), before)

    def test_a_rebuild_with_a_bad_approval_leaves_the_working_pack_alone(self):
        r, out = self.scaffold("--text-policy", "none")
        before = (out / "pack.json").read_text()
        (out / "refs" / "b.png.blessed.json").write_text("{}")
        r, _ = self.scaffold("--text-policy", "none", "--name", "Another")
        self.assertNotEqual(r.returncode, 0); self.assertIn("blessedBy", r.stderr)
        self.assertEqual((out / "pack.json").read_text(), before)

    def test_a_refused_rebuild_puts_every_file_back(self):
        r, out = self.scaffold("--text-policy", "none")
        good = out / "refs" / "b.png.blessed.json"; good.write_text('{"kept": true}')
        (self.src / "b.png.blessed.json").write_text("{}")
        (self.src / "b.png.recipe.json").write_text("{}")
        self.scaffold("--text-policy", "none", "--name", "Another")
        self.assertEqual(good.read_text(), '{"kept": true}')
        self.assertFalse((out / "refs" / "b.png.recipe.json").exists())

    def test_one_picture_is_enough_and_the_advice_is_said(self):
        self.args = []
        r, out = self.scaffold("--text-policy", "none")
        self.assertEqual(r.returncode, 0, r.stderr); self.assertIn("3 to 8", r.stdout)
        self.assertEqual(json.loads((out / "pack.json").read_text())["refs"], ["refs/a.png"])

    def test_it_runs_through_a_link(self):
        link = pathlib.Path(self.t.name) / "s.py"; link.symlink_to(SCAFFOLD)
        r = subprocess.run([sys.executable, str(link), "--help"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_an_unknown_policy_is_rejected(self):
        r, _ = self.scaffold("--text-policy", "some")
        self.assertNotEqual(r.returncode, 0)

    def test_lint_names_a_silent_pack(self):
        with tempfile.TemporaryDirectory() as t:
            u = pathlib.Path(t)
            (u / "canon" / "entities").mkdir(parents=True)
            d = u / "reference" / "style" / "old"
            (d / "refs").mkdir(parents=True)
            for n in ("a", "b", "c"):
                (d / "refs" / f"{n}.png").write_bytes(PNG)
            (d / "pack.json").write_text(json.dumps({
                "id": "old", "anchor": "refs/a.png", "refs": ["refs/a.png", "refs/b.png",
                                                               "refs/c.png"],
                "styleLine": "s", "gate": ["g"]}))
            (u / "universe.json").write_text(json.dumps({"name": "u"}))
            r = subprocess.run([sys.executable, str(LINT), str(u)], capture_output=True, text=True)
            self.assertIn("PACK-NO-TEXT-POLICY", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
