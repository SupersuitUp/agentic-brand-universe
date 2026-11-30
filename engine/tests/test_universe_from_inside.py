"""A universe named by its folder name resolves when the command runs INSIDE that universe.

Earned 2026-11-30: `explore.py --entity continental-works-universe:freedom-character`, run from
inside continental-works-universe, looked for continental-works-universe/continental-works-universe
and failed all six rolls with "no universe.json". The name is the universe; where the shell stands
should not change which universe it means.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agenticstory.store import CanonStore  # noqa: E402


def _make_universe(root: Path, name: str) -> Path:
    u = root / name
    (u / "canon" / "entities").mkdir(parents=True)
    (u / "universe.json").write_text(json.dumps({"id": name, "spec": "0.1"}), encoding="utf-8")
    (u / "works" / "a-run").mkdir(parents=True)
    return u


class UniverseFromInside(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.u = _make_universe(self.root, "my-universe")
        self.cwd = os.getcwd()

    def tearDown(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()

    def test_from_the_parent_folder(self):
        os.chdir(self.root)
        self.assertEqual(CanonStore("my-universe").dir, self.u)

    def test_from_inside_the_universe(self):
        os.chdir(self.u)
        self.assertEqual(CanonStore("my-universe").dir, self.u)

    def test_from_a_folder_deep_inside_the_universe(self):
        os.chdir(self.u / "works" / "a-run")
        self.assertEqual(CanonStore("my-universe").dir, self.u)

    def test_a_wrong_name_still_refuses(self):
        os.chdir(self.u)
        with self.assertRaises(FileNotFoundError):
            CanonStore("other-universe")


if __name__ == "__main__":
    unittest.main()
