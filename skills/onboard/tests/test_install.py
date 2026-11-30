#!/usr/bin/env python3
"""install.py — the verdict an agent narrates to someone being set up.

Earned 2026-11-06 (SupersuitUp/agentic-brand-universe#65), on a fresh marketplace install:
`--check` printed "42 newly linked" while linking nothing, and a failing suite never reached
`blockers`, so the only blocker named was the missing image key while the onboard skill says
not to proceed when the tests fail.

NO SUITE RUNS HERE: the tests result is passed in, so this never recurses into run-tests.sh.
"""
import importlib.util
import io
import pathlib
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE.parent / "scripts" / "install.py"
_spec = importlib.util.spec_from_file_location("abu_install", SRC)
inst = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(inst)

GOOD_PROVIDERS = [{"provider": "gpt-image-2", "script": "x", "script_found": True,
                   "key_env": "OPENAI_API_KEY", "key_set": True}]
GOOD_TOOLS = [{"tool": "git", "found": True, "why": "w"}]


class CheckModeLinksNothing(unittest.TestCase):
    def test_check_reports_would_link_and_creates_no_link(self):
        with tempfile.TemporaryDirectory() as d:
            skills = pathlib.Path(d) / "skills"
            r = inst.link_skills(skills, apply=False)
            self.assertFalse(skills.exists() and any(skills.iterdir()),
                             "check mode created links")
            self.assertEqual(r["linked"], [], "check mode claims it linked skills")
            self.assertGreater(len(r["would_link"]), 0)
            self.assertEqual(r["total"], len(r["would_link"]) + len(r["already"]))

    def test_install_links_and_says_so(self):
        with tempfile.TemporaryDirectory() as d:
            skills = pathlib.Path(d) / "skills"
            r = inst.link_skills(skills, apply=True)
            self.assertGreater(len(r["linked"]), 0)
            self.assertEqual(r["would_link"], [])
            self.assertTrue((skills / r["linked"][0]).is_symlink())

    def test_check_summary_line_says_would_link(self):
        result = {"skills": {"linked": [], "would_link": ["a", "b"], "already": [],
                             "failed": [], "dir": "/x", "total": 2},
                  "mode": "check"}
        buf = io.StringIO()
        with redirect_stdout(buf):
            print(inst.skills_line(result))
        out = buf.getvalue()
        self.assertIn("2 would be linked", out)
        self.assertNotIn("newly linked", out)


class FailingTestsBlock(unittest.TestCase):
    def result(self, tests):
        return {"providers": GOOD_PROVIDERS, "tools": GOOD_TOOLS,
                "skills": {"failed": []}, "tests": tests}

    def test_failing_suite_is_a_blocker(self):
        b = inst.blockers(self.result({"ok": False, "summary": "FAILURES ABOVE"}))
        self.assertTrue(any("test" in x for x in b), b)

    def test_green_suite_is_not(self):
        self.assertEqual(inst.blockers(self.result({"ok": True, "summary": "ALL GREEN"})), [])

    def test_skipped_suite_is_not(self):
        self.assertEqual(inst.blockers(self.result({"skipped": True})), [])


if __name__ == "__main__":
    unittest.main()
