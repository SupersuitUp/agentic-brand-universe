#!/usr/bin/env python3
"""A work's sounds come from the palette (SPEC §13.3, issue #67)."""
import importlib.util, json, pathlib, tempfile, unittest

HERE = pathlib.Path(__file__).resolve().parent


def codes(root):
    spec = importlib.util.spec_from_file_location("lint_sounds", HERE.parent / "scripts" / "lint.py")
    lint = importlib.util.module_from_spec(spec); spec.loader.exec_module(lint)
    lint.lint(str(root))
    return ([m for c, m in lint.E if c.startswith("SOUND")], [m for c, m in lint.W if c.startswith("SOUND")])


class SoundsLintTest(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory(); self.addCleanup(self._t.cleanup)
        self.root = pathlib.Path(self._t.name)
        for d in ("canon/entities", "canon/craft", "works/w", "reference/style/p"):
            (self.root / d).mkdir(parents=True)
        (self.root / "universe.json").write_text(json.dumps({"identity": {}}))

    def put(self, rel, data):
        (self.root / rel).write_text(json.dumps(data))

    def palette(self):
        self.put("canon/craft/brand-sounds.json", {"id": "brand-sounds", "kind": "sounds", "summary": "s", "sounds": [
            {"id": "sting", "status": "golden"}, {"id": "draft", "status": "candidate"},
            {"id": "old", "status": "retired", "instead": "sting"}]})

    def test_a_work_that_names_no_sounds_is_silent(self):
        self.put("works/w/work.json", {"id": "w"})
        self.assertEqual(codes(self.root), ([], []))
        self.palette()
        self.put("works/w/work.json", {"id": "w", "sounds": ["sting"]})
        self.assertEqual(codes(self.root), ([], []))

    def test_a_sound_outside_the_palette_is_an_error(self):
        self.put("works/w/work.json", {"id": "w", "sounds": ["whoosh"]})
        self.assertIn("'whoosh'", codes(self.root)[0][0])  # a universe with no palette holds nothing
        self.palette()
        self.put("works/w/work.json", {"id": "w", "sounds": ["sting", "sfx/whoosh.mp3"]})
        errs, _ = codes(self.root)
        self.assertEqual(len(errs), 1)
        self.assertIn("work 'w' uses the sound 'sfx/whoosh.mp3'", errs[0])

    def test_a_field_that_is_not_a_list_is_an_error(self):
        self.palette()
        self.put("works/w/work.json", {"id": "w", "sounds": "sting"})
        self.assertIn("must be a list", codes(self.root)[0][0])

    def test_retired_and_unapproved_sounds_are_warned_in_works_and_packs(self):
        self.palette()
        self.put("works/w/work.json", {"id": "w", "sounds": ["old", "draft"]})
        self.put("reference/style/p/pack.json", {"id": "p", "sounds": {"intro": "old"}})
        errs, warns = codes(self.root)
        self.assertEqual(errs, [])
        got = "\n".join(warns)
        self.assertEqual(len(warns), 3)
        self.assertIn("work 'w' uses 'old', which is retired; use 'sting'", got)
        self.assertIn("work 'w' uses 'draft', which nobody has approved", got)
        self.assertIn("pack 'p' uses 'old', which is retired", got)


if __name__ == "__main__":
    unittest.main()
