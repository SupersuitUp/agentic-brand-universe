"""The sound palette (SPEC §13.3, v0.66): a universe's saved sounds as a validated record.

Earned by issue #67. Two narrated videos for one brand could not share an intro sound: nothing in
the universe held it, and running its prompt again made a different sound.
"""
import hashlib
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from agenticstory.cli import main
from agenticstory.store import CanonStore

DECIDED = {"by": "Ada Reyes", "on": "2026-12-20", "verbatim": "yes, that is our intro"}
YES = ["--by", "Ada Reyes", "--on", "2026-12-20", "--verbatim", "yes, that is our intro"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


class SoundsBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="abu-sounds-"))
        self.dir = self.tmp / "u"
        for d in ("canon/entities", "canon/craft", "reference/sounds", "reference/style/p"):
            (self.dir / d).mkdir(parents=True)
        (self.dir / "universe.json").write_text(json.dumps({"id": "t", "name": "T", "assetRoot": ".", "identity": {}}))
        self.file = self.dir / "canon" / "craft" / "brand-sounds.json"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def sound(self, sid="warm-sting", data=None, **over):
        """A sound whose file is on disk with its own bytes."""
        data = data if data is not None else f"bytes of {sid}".encode()
        rel = f"reference/sounds/{sid}.mp3"
        (self.dir / rel).write_bytes(data)
        s = {"id": sid, "name": sid.replace("-", " ").title(), "role": "intro", "tone": "warm",
             "status": "golden", "file": rel, "sha256": sha(data), "volume": 0.25,
             "made": {"prompt": "a warm brass sting", "settings": {"seconds": 2}}, "decided": dict(DECIDED)}
        s.update(over)
        return {k: v for k, v in s.items() if v is not ...}

    def candidate(self, sid, **over):
        return self.sound(sid, status="candidate", decided=..., **over)

    def put(self, *sounds, **over):
        rec = {"id": "brand-sounds", "kind": "sounds", "name": "Sounds", "summary": "the brand's sounds",
               "approvers": ["Ada Reyes"], "sounds": list(sounds)}
        rec.update(over)
        self.file.write_text(json.dumps(rec))

    def problems(self, *sounds, **over):
        self.put(*sounds, **over)
        return CanonStore(self.dir).validate_canon()

    def joined(self, *sounds, **over):
        return "\n".join(self.problems(*sounds, **over))

    def run_cli(self, *argv):
        with redirect_stdout(io.StringIO()) as out:
            code = main([argv[0], str(self.dir), *argv[1:]])
        return code, out.getvalue()

    def saved(self):
        return {s["id"]: s for s in json.loads(self.file.read_text())["sounds"]}

    def pack(self, **over):
        p = {"id": "p", "anchor": "refs/a.png", **over}
        (self.dir / "reference/style/p/pack.json").write_text(json.dumps(p))

    def work(self, wid, **over):
        d = self.dir / "works" / wid
        d.mkdir(parents=True)
        (d / "work.json").write_text(json.dumps({"id": wid, **over}))
        return d / "work.json"


class ValidateTest(SoundsBase):
    def test_no_record_is_fine_and_a_sound_one_validates(self):
        self.pack()
        self.work("w")
        self.assertEqual(CanonStore(self.dir).validate_canon(), [])
        self.assertEqual(self.problems(self.sound(), self.candidate("tick", role="check")), [])

    def test_the_file_must_be_the_saved_bytes_inside_the_universe(self):
        s = self.sound()
        (self.dir / s["file"]).write_bytes(b"a different roll of the same prompt")
        self.assertIn("is not the sound that was saved", self.joined(s))
        (self.dir / s["file"]).unlink()
        self.assertIn("is not on disk", self.joined(s))
        (self.tmp / "out.mp3").write_bytes(b"x")
        self.assertIn("outside the universe", self.joined(self.sound(file="../out.mp3", sha256=sha(b"x"))))
        self.assertIn("must be an audio file", self.joined(self.sound(file="universe.json")))

    def test_how_it_was_made_is_required(self):
        self.assertIn("'made' must", self.joined(self.sound(made=...)))
        self.assertIn("'made' must", self.joined(self.sound(made={"prompt": "a sting"})))
        self.assertIn("'made' must", self.joined(self.sound(made={"prompt": "a sting", "settings": {}})))
        self.assertEqual(self.problems(self.sound(made={"source": "recorded in the studio"})), [])

    def test_tone_role_and_volume(self):
        self.assertIn("tone must be", self.joined(self.sound(tone="")))
        self.assertIn("role must be", self.joined(self.sound(role="Big Intro")))
        self.assertEqual(self.problems(self.sound(role="stamp-thud")), [])  # the brand's own role
        for bad in (0, 1.5, True, "0.2", None, float("nan")):
            self.assertIn("volume must be", self.joined(self.sound(volume=bad)), bad)

    def test_only_an_approver_makes_a_sound_golden(self):
        self.assertIn("'decided' is missing", self.joined(self.sound(decided=...)))
        got = self.joined(self.sound(decided=dict(DECIDED, by="An Agent")))
        self.assertIn("only an approver makes a sound golden", got)
        self.assertIn("a candidate carries no 'decided'", self.joined(self.sound(status="candidate")))
        self.assertIn("'approvers' must list", self.joined(self.sound(), approvers=[]))

    def test_a_retired_sound_names_its_replacement_and_keeps_its_file(self):
        old = self.sound("old", status="retired")
        self.assertIn("'instead' is missing", self.joined(self.sound(), old))
        self.assertIn("instead names 'nope'", self.joined(self.sound(), dict(old, instead="nope")))
        self.assertIn("'insteadNote' must say why", self.joined(self.sound(), dict(old, instead=None)))
        ok = dict(old, instead="warm-sting")
        self.assertEqual(self.problems(self.sound(), ok), [])
        (self.dir / old["file"]).unlink()
        self.assertIn("is not on disk", self.joined(self.sound(), ok))
        loop = self.sound("other", status="retired", instead="old")
        self.assertIn("instead chain loops", self.joined(loop, self.sound("old", status="retired", instead="other")))

    def test_ids_are_unique_kebab_case_and_never_a_role(self):
        self.assertIn("id must be kebab-case", self.joined(self.sound(id="Warm Sting")))
        self.assertIn("id is already used", self.joined(self.sound(), self.sound()))
        self.assertIn("is also a role", self.joined(self.sound("intro")))
        self.assertIn("is also a role", self.joined(self.sound("thud"), self.sound("b", role="thud")))

    def test_one_file_is_one_sound(self):
        twin = self.candidate("twin", data=b"bytes of warm-sting")
        self.assertIn("same file contents as sound 'warm-sting'", self.joined(self.sound(), twin))

    def test_wrong_types_are_reported_not_raised(self):
        self.assertIn("needs a 'sounds' list", self.joined(sounds=5))
        self.assertIn("must be an object", self.joined("a bare word"))
        for f in ("id", "name", "role", "tone", "status", "file", "sha256", "made", "decided", "usedIn", "history", "instead"):
            for bad in (["x"], {"k": 1}, 7):
                self.assertTrue(self.problems(self.sound("s", **{"status": "retired", "instead": None,
                                                                 "insteadNote": "n", f: bad})), (f, bad))

    def test_a_pack_names_only_sounds_the_palette_holds(self):
        self.pack(sounds={"intro": "warm-sting"})
        self.assertEqual(self.problems(self.sound()), [])
        self.pack(sounds={"intro": "warm-sting", "error": "buzz"})
        got = self.problems(self.sound())
        self.assertEqual(len(got), 1)
        self.assertIn("reference/style/p: sounds.error names 'buzz', which is not in the universe's sound palette", got[0])
        self.file.unlink()
        self.assertEqual(len(CanonStore(self.dir).validate_canon()), 2)  # no palette holds nothing
        for bad in (["warm-sting"], {"intro": 3}, {"Big Intro": "warm-sting"}):
            self.pack(sounds=bad)
            self.assertIn("reference/style/p: sounds", self.joined(self.sound()))


class ListAndFindTest(SoundsBase):
    def find(self, *argv):
        code, out = self.run_cli("sound-find", *argv, "--json")
        return code, json.loads(out)

    def test_it_lists_with_the_works_that_used_each(self):
        self.put(self.sound(usedIn=["a-site:videos/launch"]), self.candidate("tick", role="check"))
        self.work("w1", sounds=["warm-sting"])
        code, out = self.run_cli("sounds")
        self.assertEqual(code, 0)
        self.assertRegex(out, r"golden\s+warm-sting\s+intro\s+warm\s+volume 0.25")
        self.assertIn("used in: a-site:videos/launch, w1", out)
        code, out = self.run_cli("sounds", "--status", "golden", "--json")
        got = json.loads(out)
        self.assertEqual([(s["id"], s["usedIn"]) for s in got], [("warm-sting", ["a-site:videos/launch", "w1"])])

    def test_a_universe_with_none_says_so(self):
        code, out = self.run_cli("sounds")
        self.assertEqual((code, "no sounds: this universe records no sounds" in out), (0, True))
        self.assertEqual(json.loads(self.run_cli("sounds", "--json")[1]), [])
        code, out = self.run_cli("sound-find", "intro")
        self.assertEqual(code, 1)
        self.assertIn("nothing saved for 'intro'", out)

    def test_find_by_role_id_or_name_returns_the_file(self):
        self.put(self.sound(), self.candidate("maybe-sting"), self.candidate("tick", role="check"))
        for q in ("intro", "warm-sting", "warm STING"):
            code, got = self.find(q)
            self.assertEqual((code, got["found"]["id"]), (0, "warm-sting"), q)
            self.assertEqual(Path(got["found"]["path"]).read_bytes(), b"bytes of warm-sting")
        code, got = self.find("check")  # reuse beats generating, and it says nobody approved it
        self.assertEqual((code, got["found"]["id"]), (0, "tick"))
        self.assertIn("nobody has approved", got["note"])
        self.assertIn(str((self.dir / "reference/sounds/warm-sting.mp3").resolve()), self.run_cli("sound-find", "intro")[1])

    def test_several_for_one_role_are_listed_never_guessed(self):
        self.put(self.sound(), self.sound("funny-sting", tone="comedic"))
        code, got = self.find("intro")
        self.assertEqual((code, got["found"], len(got["matches"])), (2, None, 2))
        self.assertEqual(self.find("intro", "--tone", "comedic")[1]["found"]["id"], "funny-sting")
        self.pack(sounds={"intro": "funny-sting"})
        self.assertEqual(self.find("intro", "--pack", "p")[1]["found"]["id"], "funny-sting")
        self.assertIn("no Style Pack", self.run_cli("sound-find", "intro", "--pack", "nope")[1])

    def test_a_retired_sound_leads_to_its_replacement(self):
        self.put(self.sound(), self.sound("old", status="retired", instead="warm-sting"),
                 self.sound("gone", status="retired", instead=None, insteadNote="no thud any more", role="thud"))
        code, got = self.find("old")
        self.assertEqual((code, got["found"]["id"]), (0, "warm-sting"))
        self.assertIn("'old' is retired", got["note"])
        code, got = self.find("gone")
        self.assertEqual((code, got["found"]), (1, None))
        self.assertIn("no thud any more", got["note"])
        self.assertEqual(self.find("thud")[0], 1)

    def test_a_missing_file_is_not_found(self):
        s = self.sound(); self.put(s); (self.dir / s["file"]).unlink()
        code, got = self.find("intro")
        self.assertEqual((code, got["found"]), (1, None))
        self.assertIn("not on disk", got["note"])


class WriterVerbTest(SoundsBase):
    def setUp(self):
        super().setUp()
        self.src = self.tmp / "gen.mp3"
        self.src.write_bytes(b"the roll the owner liked")

    def add(self, *extra, sid="warm-sting"):
        return self.run_cli("sound-add", "--id", sid, "--name", "Warm sting", "--role", "intro", "--tone", "warm",
                            "--volume", "0.25", "--file", str(self.src), "--prompt", "a warm sting",
                            "--setting", "seconds=2", "--setting", "model=some-model", *extra)

    def test_the_first_add_names_approvers_and_saves_the_bytes(self):
        code, out = self.add()
        self.assertEqual((code, "--approver" in out, self.file.exists()), (1, True, False))
        self.assertEqual(list((self.dir / "reference/sounds").iterdir()), [])
        code, out = self.add("--approver", "Ada Reyes")
        self.assertEqual(code, 0, out)
        s = self.saved()["warm-sting"]
        self.assertEqual((s["status"], s["file"], s["volume"]), ("candidate", "reference/sounds/warm-sting.mp3", 0.25))
        self.assertEqual(s["made"], {"prompt": "a warm sting", "settings": {"seconds": 2, "model": "some-model"}})
        self.assertEqual((self.dir / s["file"]).read_bytes(), self.src.read_bytes())
        self.assertTrue(self.src.exists())
        self.assertEqual(CanonStore(self.dir).validate_canon(), [])
        self.assertIn("never by a verb", self.add("--approver", "An Agent", sid="two")[1])

    def test_a_refused_add_leaves_no_file_behind(self):
        self.add("--approver", "Ada Reyes")
        before = self.file.read_bytes()
        for extra, sid in ((["--by", "An Agent", "--verbatim", "nice"], "two"), ([], "two"), ([], "../../evil"), ([], "warm-sting")):
            code, out = self.add(*extra, sid=sid)
            self.assertEqual((code, "REFUSED" in out), (1, True), sid)
            self.assertEqual([p.name for p in (self.dir / "reference/sounds").iterdir()], ["warm-sting.mp3"])
        self.src.write_bytes(b"another roll")
        with mock.patch("agenticstory.lines.os.replace", side_effect=OSError("disk said no")):
            self.assertEqual(self.add(sid="two")[0], 1)
        self.assertFalse((self.dir / "reference/sounds/two.mp3").exists())
        self.assertEqual(self.file.read_bytes(), before)

    def test_a_file_already_saved_there_is_never_overwritten(self):
        stray = self.dir / "reference/sounds/warm-sting.mp3"
        stray.write_bytes(b"somebody else's")
        code, out = self.add("--approver", "Ada Reyes")
        self.assertEqual((code, "already exists" in out, stray.read_bytes()), (1, True, b"somebody else's"))

    def test_how_it_was_made_is_asked_for(self):
        base = ["--id", "x", "--name", "X", "--role", "intro", "--tone", "warm", "--volume", "0.2",
                "--file", str(self.src), "--approver", "Ada Reyes"]
        for bad in ([], ["--prompt", "p"], ["--prompt", "p", "--setting", "novalue"], ["--prompt", "p", "--source", "s"]):
            self.assertEqual(self.run_cli("sound-add", *base, *bad)[0], 1, bad)
        self.assertEqual(self.run_cli("sound-add", *base, "--source", "recorded by the owner")[0], 0)
        self.assertEqual(self.saved()["x"]["made"], {"source": "recorded by the owner"})

    def test_bless_and_retire(self):
        self.add("--approver", "Ada Reyes")
        self.assertEqual(self.run_cli("sound-bless", "warm-sting", "--by", "An Agent", "--verbatim", "ok")[0], 1)
        self.assertEqual(self.run_cli("sound-bless", "warm-sting", *YES)[0], 0)
        self.assertEqual(self.saved()["warm-sting"]["decided"], DECIDED)
        self.src.write_bytes(b"a better roll")
        self.assertEqual(self.add(*YES, sid="new-sting")[0], 0)
        code, out = self.run_cli("sound-retire", "warm-sting", *YES)
        self.assertEqual((code, "--instead" in out), (1, True))
        self.assertEqual(self.run_cli("sound-retire", "warm-sting", *YES, "--instead", "new-sting")[0], 0)
        self.assertEqual(self.saved()["warm-sting"]["instead"], "new-sting")
        self.assertTrue((self.dir / "reference/sounds/warm-sting.mp3").exists())

    def test_adjust_keeps_what_an_approved_sound_was(self):
        self.add("--approver", "Ada Reyes")
        self.assertEqual(self.run_cli("sound-adjust", "warm-sting", "--volume", "0.3")[0], 0)
        self.assertNotIn("history", self.saved()["warm-sting"])
        self.assertEqual(self.run_cli("sound-adjust", "warm-sting", "--volume", "0.3", *YES)[0], 1)
        self.run_cli("sound-bless", "warm-sting", *YES)
        self.assertIn("needs --by and --verbatim", self.run_cli("sound-adjust", "warm-sting", "--volume", "0.2")[1])
        self.assertIn("nothing to change", self.run_cli("sound-adjust", "warm-sting", "--volume", "0.3", *YES)[1])
        self.assertEqual(self.run_cli("sound-adjust", "warm-sting", "--volume", "0.2", "--tone", "warm", *YES)[0], 0)
        s = self.saved()["warm-sting"]
        self.assertEqual((s["volume"], s["history"]),
                         (0.2, [{"was": {"volume": 0.3}, "replacedOn": "2026-12-20", "replacedBy": "Ada Reyes"}]))
        self.assertEqual(CanonStore(self.dir).validate_canon(), [])

    def test_use_is_recorded_once_where_the_work_lives(self):
        self.add("--approver", "Ada Reyes")
        wj = self.work("launch", title="Launch é")
        for _ in range(2):
            self.assertEqual(self.run_cli("sound-use", "warm-sting", "--work", "launch")[0], 0)
            self.assertEqual(self.run_cli("sound-use", "warm-sting", "--work", "a-site:videos/two")[0], 0)
        self.assertEqual(json.loads(wj.read_text(encoding="utf-8")), {"id": "launch", "title": "Launch é", "sounds": ["warm-sting"]})
        self.assertEqual(self.saved()["warm-sting"]["usedIn"], ["a-site:videos/two"])
        code, out = self.run_cli("sound-use", "warm-sting", "--work", "lanch")
        self.assertEqual((code, "no work 'lanch'" in out), (1, True))
        self.assertEqual(self.run_cli("sound-use", "nope", "--work", "launch")[0], 1)
        wj.write_text(json.dumps({"id": "launch", "sounds": "warm-sting"}))
        self.assertIn("not a list", self.run_cli("sound-use", "warm-sting", "--work", "launch")[1])


if __name__ == "__main__":
    unittest.main()
