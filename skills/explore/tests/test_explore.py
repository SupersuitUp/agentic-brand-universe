"""explore forwards a canon entity to the adapter on every roll.

Until 2026-09-06 an explore of a canon character (six gym outfits for the same woman) had no way to
carry her locked identity plates, so every caller hand-picked plates and passed them as --ref, each
one differently. The fix is a passthrough: --entity, --entity-required-only and --no-wardrobe go to
generate.py, which already resolves sheets, alt-looks and invariants from canon. These tests run the
script in --dry-run, which spends nothing and prints the exact commands it would run.
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
SCRIPT = HERE.parent / "scripts" / "explore.py"


def dry_run(extra):
    with tempfile.TemporaryDirectory() as td:
        d = pathlib.Path(td)
        (d / "subject.txt").write_text("SUBJECT.\n")
        (d / "variants.txt").write_text("a-one: first\nb-two: second\n")
        cmd = [sys.executable, str(SCRIPT), "--subject-file", str(d / "subject.txt"),
               "--variants", str(d / "variants.txt"), "--out-dir", str(d / "out"), "--dry-run"] + extra
        return subprocess.run(cmd, capture_output=True, text=True)


class ExploreEntityPassthrough(unittest.TestCase):
    def test_entity_reaches_every_roll(self):
        r = dry_run(["--entity", "/u:the-relieved-woman", "--entity", "/u:the-terrace"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        lines = [l for l in r.stdout.splitlines() if l.strip().startswith(("a-one:", "b-two:"))]
        self.assertEqual(len(lines), 2)
        for l in lines:
            self.assertIn("--entity /u:the-relieved-woman", l)
            self.assertIn("--entity /u:the-terrace", l)

    def test_look_suffix_survives(self):
        r = dry_run(["--entity", "/u:the-relieved-woman@gym"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("--entity /u:the-relieved-woman@gym", r.stdout)

    def test_adapter_flags_forward(self):
        r = dry_run(["--entity", "/u:x", "--entity-required-only", "--no-wardrobe"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("--entity-required-only", r.stdout)
        self.assertIn("--no-wardrobe", r.stdout)

    def test_without_entity_nothing_is_added(self):
        r = dry_run([])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("--entity", r.stdout)
        self.assertNotIn("--no-wardrobe", r.stdout)



class ContactSheetIsEmittedForEveryFanOut(unittest.TestCase):
    """A fan-out must hand back a labelled contact sheet, not a pile of files.

    Earned 2026-09-12. Gary, after a dozen rounds of being shown variants one at a time:
    "Moving forward show me contact sheets when there are multiple images to review so I have
    images ids". A fan-out exists to be chosen between, and choosing means seeing the variants
    together with their ids attached. Sent individually, the operator holds the differences in
    their head and has no way to name a pick except by describing the picture.

    It is emitted by the script rather than by the caller because a step that depends on an agent
    remembering happens most of the time, and the comparison IS the point of the verb.
    """

    SRC = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "explore.py"

    def test_it_calls_the_framework_contact_sheet_verb(self):
        src = self.SRC.read_text()
        self.assertIn("contact_sheet.py", src,
                      "explore.py must build its sheet with render-readback's contact_sheet verb "
                      "rather than hand-rolling a montage")

    def test_the_cells_are_labelled_so_a_pick_is_one_word(self):
        src = self.SRC.read_text()
        self.assertIn('"--label"', src,
                      "the sheet must be labelled; unlabelled cells give the operator no id to "
                      "name a pick with, which is the whole reason this exists")

    def test_a_single_roll_gets_no_sheet(self):
        """One image is not a comparison, and a one-cell sheet is noise."""
        src = self.SRC.read_text()
        self.assertIn("len(made) > 1", src,
                      "a sheet should only be built when there is more than one roll to compare")

    def test_a_failed_sheet_never_fails_the_run(self):
        """The rolls are the deliverable and they cost money. A montage is a convenience."""
        src = self.SRC.read_text()
        self.assertIn("the rolls are unaffected", src,
                      "a contact-sheet failure must be reported and must not abort or fail the "
                      "run, because the renders already exist and are not reproducible")

    def test_it_only_sheets_rolls_that_actually_landed(self):
        src = self.SRC.read_text()
        self.assertIn('(out / f"{vid}.png").exists()', src,
                      "a failed variant has no png; sheeting it would crash the sheet builder")


class AFailedRollSaysWhy(unittest.TestCase):
    """`FAIL <id>` alone hid a missing API key in a log nobody opened (issue #61)."""

    def _reason(self, text):
        import importlib.util
        spec = importlib.util.spec_from_file_location("explore_mod", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        with tempfile.TemporaryDirectory() as td:
            log = pathlib.Path(td) / "a.log"
            if text is not None:
                log.write_text(text)
            return mod.failure_reason(log)

    def test_the_error_line_is_surfaced(self):
        why = self._reason("[generate] model not specified\nError: OPENAI_API_KEY is not set. "
                           "It is not in the environment\ngenerate.py: generation FAILED\n")
        self.assertIn("OPENAI_API_KEY", why)

    def test_otherwise_the_last_line(self):
        self.assertEqual(self._reason("a\nb\n\n"), "b")

    def test_no_log_is_no_reason(self):
        self.assertIsNone(self._reason(None))


class AtSizeSheet(unittest.TestCase):
    """`--at-size` and `--background` reach contact_sheet.py (issue #59)."""

    def _mod(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("explore_mod2", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_without_the_flags_only_the_ordinary_sheet(self):
        cmds = self._mod().sheet_commands("cs.py", "/o", ["a", "b"])
        self.assertEqual([c[0].name for c in cmds], ["CONTACT-SHEET.png"])
        self.assertNotIn("--background", cmds[0][1])

    def test_at_size_adds_a_second_sheet_with_every_roll(self):
        cmds = self._mod().sheet_commands("cs.py", "/o", ["a", "b", "c"], ["64,240"], "#FBF5E7")
        names = [c[0].name for c in cmds]
        self.assertEqual(names, ["CONTACT-SHEET.png", "AT-SIZE-SHEET.png"])
        at = cmds[1][1]
        self.assertIn("--at-size", at)
        self.assertEqual(at[at.index("--at-size") + 1], "64,240")
        for v in ("a", "b", "c"):
            self.assertIn(f"/o/{v}.png", at)
        for _, cmd in cmds:
            self.assertEqual(cmd[cmd.index("--background") + 1], "#FBF5E7")

    def test_one_roll_still_gets_its_at_size_sheet(self):
        cmds = self._mod().sheet_commands("cs.py", "/o", ["a"], ["64"])
        self.assertEqual([c[0].name for c in cmds], ["AT-SIZE-SHEET.png"])

    def test_the_flags_parse(self):
        r = dry_run(["--at-size", "64,240", "--background", "#FBF5E7"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class UseReachesEveryRoll(unittest.TestCase):
    """A scoped pack refuses a render with no --use (SPEC v0.62), so explore must forward it."""

    def test_use_is_forwarded(self):
        r = dry_run(["--style-pack", "/p", "--use", "book:reader-portraits"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rolls = [l for l in r.stdout.splitlines() if l.strip().startswith(("a-one:", "b-two:"))]
        self.assertEqual(len(rolls), 2)
        for l in rolls:
            self.assertIn("--use book:reader-portraits", l)

    def test_no_use_adds_nothing(self):
        self.assertNotIn("--use", dry_run([]).stdout)


class TheUniverseRegisterReachesEveryRoll(unittest.TestCase):
    """Issue #69: explore rendered outside the universe's register.

    A set made inside a universe whose register was not blessed rendered anyway, because explore
    passed no universe unless an entity was given. The register sentence and its rejected looks
    were pasted into the subject file by hand. And a missing key was found four times, once per
    roll, instead of once before the fan-out.
    """

    def universe(self, d, register):
        u = d / "uni"
        (u / "reference" / "style" / "my-pack").mkdir(parents=True)
        (u / "reference" / "style" / "my-pack" / "a.png").write_bytes(b"x")
        (u / "reference" / "style" / "my-pack" / "pack.json").write_text(
            json.dumps({"id": "my-pack", "anchor": "a.png", "refs": ["a.png"]}))
        (u / "reference" / "anchor.png").write_bytes(b"x")
        (u / "universe.json").write_text(json.dumps({"identity": {"register": register}}))
        return u

    def run_in(self, d, extra, env=None, dry=True):
        (d / "subject.txt").write_text("SUBJECT.\n")
        (d / "variants.txt").write_text("a-one: first\nb-two: second\n")
        cmd = [sys.executable, str(SCRIPT), "--subject-file", str(d / "subject.txt"),
               "--variants", str(d / "variants.txt"), "--out-dir", str(d / "out")] + extra
        if dry:
            cmd.append("--dry-run")
        return subprocess.run(cmd, capture_output=True, text=True, cwd=str(d), env=env)

    def test_an_unlocked_register_refuses_before_any_render(self):
        with tempfile.TemporaryDirectory() as td:
            d = pathlib.Path(td)
            u = self.universe(d, {"name": "not yet"})
            r = self.run_in(d, ["--universe", str(u)])
            self.assertNotEqual(r.returncode, 0, r.stdout)
            self.assertIn("register is not locked", r.stderr)
            self.assertNotIn("a-one:", r.stdout)

    def test_the_working_directory_names_the_universe(self):
        with tempfile.TemporaryDirectory() as td:
            d = pathlib.Path(td)
            self.universe(d, {"name": "not yet"})
            r = self.run_in(d / "uni", [])
            self.assertNotEqual(r.returncode, 0, r.stdout)
            self.assertIn("register is not locked", r.stderr)

    def test_no_register_renders_outside_it(self):
        with tempfile.TemporaryDirectory() as td:
            d = pathlib.Path(td)
            u = self.universe(d, {})
            r = self.run_in(d, ["--universe", str(u), "--no-register"])
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("a-one:", r.stdout)

    def test_an_inline_register_passes_its_anchor_and_poles(self):
        with tempfile.TemporaryDirectory() as td:
            d = pathlib.Path(td)
            u = self.universe(d, {"anchor": "reference/anchor.png", "name": "Soft ink.",
                                  "rejectedPoles": ["photoreal", "3D render"]})
            r = self.run_in(d, ["--universe", str(u)])
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            anchor = str((u / "reference" / "anchor.png").resolve())
            rolls = [l for l in r.stdout.splitlines() if l.strip().startswith(("a-one:", "b-two:"))]
            self.assertEqual(len(rolls), 2)
            for l in rolls:
                self.assertIn(f"--ref {anchor}", l)
            words = (d / "out" / "a-one.prompt.txt").read_text()
            self.assertIn("Soft ink.", words)
            self.assertIn("photoreal, 3D render", words)

    def test_a_pack_register_passes_the_pack(self):
        with tempfile.TemporaryDirectory() as td:
            d = pathlib.Path(td)
            u = self.universe(d, {"stylePack": "my-pack"})
            r = self.run_in(d, ["--universe", str(u)])
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            pack = str((u / "reference" / "style" / "my-pack").resolve())
            self.assertIn(f"--style-pack {pack}", r.stdout)

    def test_a_callers_style_pack_is_the_look(self):
        with tempfile.TemporaryDirectory() as td:
            d = pathlib.Path(td)
            u = self.universe(d, {"anchor": "reference/anchor.png"})
            r = self.run_in(d, ["--universe", str(u), "--style-pack", "/p"])
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertNotIn("anchor.png", r.stdout)
            self.assertIn("--style-pack /p", r.stdout)

    def test_a_missing_key_refuses_once_before_the_fan_out(self):
        with tempfile.TemporaryDirectory() as td:
            d = pathlib.Path(td)
            env = {k: v for k, v in os.environ.items()
                   if k not in ("OPENAI_API_KEY", "GEMINI_API_KEY")}
            env["ABU_CREDENTIALS_FILE"] = str(d / "no-such-credentials.env")
            r = self.run_in(d, [], env=env, dry=False)
            self.assertNotEqual(r.returncode, 0, r.stdout)
            self.assertIn("OPENAI_API_KEY is not set", r.stderr)
            self.assertFalse((d / "out").exists(), "no roll may start without a key")


if __name__ == "__main__":
    unittest.main()
