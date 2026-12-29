"""A canon entity as a checked record (SPEC §4.1, v0.70): `abu check-entity`, and `validate` for the records that name the
standard. Of 602 real records read on 2026-12-29, 113 that were not drafts named an agent, a placeholder or nobody as approver."""
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from agenticstory.authoring import lock_shot, scaffold_entity
from agenticstory.cli import main
from agenticstory.entity_standard import STANDARD, is_person
from agenticstory.store import CanonStore


class EntityStandardTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="abu-entity-"))
        (self.root / "canon" / "entities").mkdir(parents=True)
        (self.root / "reference" / "mira").mkdir(parents=True)
        for n in ("face", "body", "room", "empty", "plan"):
            (self.root / "reference" / "mira" / f"{n}.png").write_bytes(n.encode())
        self.universe({})

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def universe(self, identity):
        (self.root / "universe.json").write_text(json.dumps({"id": "t", "name": "T", "assetRoot": ".", "identity": identity}))

    def rec(self, **over):
        d = {"standard": STANDARD, "id": "mira", "kind": "character", "status": "locked",
             "authority": {"lockedBy": "Ada Reyes", "lockedOn": "2026-12-20"},
             "structured": {"sheets": {"face-neutral": "reference/mira/face.png", "forward-fullbody": "reference/mira/body.png", "back": None},
                            "requiredForRender": ["forward-fullbody", "face-neutral"], "invariants": ["a green coat with one pocket"]}}
        d.update(over)
        return {k: v for k, v in d.items() if v is not ...}

    def s(self, **over):
        return {**self.rec()["structured"], **over}

    def place(self, **over):
        c = {"turnaround": "reference/mira/room.png", "emptyPlates": ["reference/mira/empty.png"], "blueprint": "reference/mira/plan.png",
             "map": "door left", "blocking": "one chair", "dressing": "a lamp"}
        c.update(over)
        return self.rec(kind="setting", structured={"invariants": ["one round window"]}, contract=c)

    def write(self, d, name="mira"):
        (self.root / "canon" / "entities" / f"{name}.json").write_text(json.dumps(d))

    def run_check(self, *extra, eid="mira"):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(["check-entity", str(self.root), eid, *extra])
        return code, out.getvalue()

    def refused(self, word, d):
        self.write(d)
        code, out = self.run_check()
        self.assertEqual(code, 1, (word, out)); self.assertIn(word, out)
        self.assertTrue(any(word in p for p in CanonStore(self.root).validate_canon()), f"validate missed {word}")

    def clean(self, d):
        self.write(d); code, out = self.run_check(); self.assertEqual(code, 0, out)
        self.assertEqual(CanonStore(self.root).validate_canon(), [])

    def test_a_sound_record_of_each_shape_passes(self):
        self.clean(self.rec()); self.clean(self.place())

    def test_a_draft_may_be_unfinished_but_never_broken(self):
        self.clean(self.rec(status="unlocked", authority={"lockedBy": "TODO-you", "lockedOn": None},
                            structured=self.s(sheets={"face-neutral": None}, requiredForRender=[], invariants=[])))
        self.refused("not in the universe", self.rec(status="unlocked", structured=self.s(sheets={"face-neutral": "reference/mira/gone.png"}, requiredForRender=[])))

    def test_locked_needs_a_person_and_a_day(self):
        for by in ("nobody", "N/A", "???", "Claude Code", "Claude Opus", "Gemini Neon", "Gemini 4", "gpt4o", "OpenAI", "pending", "TODO-you", "", None, "claude", "claude-autonomous", "agent-readback", "gary (autonomous standing-go)", "gpt-6", "codex", "gemini-4-neon"):
            self.refused("lockedBy", self.rec(authority={"lockedBy": by, "lockedOn": "2026-12-20"}))
        for on in (None, "soon", "2026-02-30", "2026-12-20 garbage", "2026-12-20T99:99"):
            self.refused("lockedOn", self.rec(authority={"lockedBy": "Ada Reyes", "lockedOn": on}))
        self.refused("lockedBy", self.rec(authority=...))
        for name in ("Ai Weiwei", "Kenji Todo", "Claude-Marie Dubois", "Claude Dubois", "Ada Reyes", "gary", "Agenta Moss", "Gemini Ortiz"):
            self.assertTrue(is_person(name), name)

    def test_locked_needs_the_details_and_the_pictures(self):
        self.refused("invariants", self.rec(structured=self.s(invariants=[])))
        self.refused("requiredForRender", self.rec(structured=self.s(requiredForRender=[])))
        self.refused("'back'", self.rec(structured=self.s(requiredForRender=["forward-fullbody", "face-neutral", "back"])))
        self.refused("face-neutral", self.rec(structured=self.s(requiredForRender=["forward-fullbody"], sheets={"forward-fullbody": "reference/mira/body.png"})))
        self.refused("hero", self.rec(kind="prop"))
        self.refused("'back'", self.rec(status="unlocked", structured=self.s(requiredForRender=["back"])))
        self.refused("blueprint", self.place(blueprint=None))
        impl = {"kind": "component", "path": "components/Ribbon.tsx", "compareAgainst": "reference/mira/face.png"}
        self.clean(self.rec(kind="motif", structured=self.s(sheets={}, requiredForRender=[], implementation=impl)))
        self.refused("requiredForRender", self.rec(kind="motif", structured=self.s(sheets={}, requiredForRender=[], implementation={"kind": "none", "reason": "not built"})))
        self.refused("dressing", self.place(dressing=""))

    def test_pictures_are_plain_paths_to_pictures(self):
        for bad, word in (("/tmp/a.png", "plain path"), ("../a.png", "plain path"), ("~/a.png", "plain path"), ("universe.json", "not a picture")):
            self.refused(word, self.rec(structured=self.s(sheets={"face-neutral": bad}, requiredForRender=[])))
            self.refused(word, self.place(emptyPlates=[bad]))
        self.refused("plain path", self.rec(structured=self.s(altLooks={"winter": {"sheets": {"face-neutral": "/tmp/a.png"}}})))
        self.clean(self.rec(structured=self.s(sheets={"forward-fullbody": "reference/mira/body.png", "face-neutral": {"path": "reference/mira/face.png", "role": "identity"}})))

    def test_the_record_names_itself(self):
        self.refused("standard", self.rec(standard="canon-entity"))
        self.refused("status", self.rec(status=...)); self.refused("status", self.rec(status="done"))
        self.refused("kind", self.rec(kind="doctrine"))
        self.write(self.rec(id="other")); (self.root / "canon/entities/mira.json").rename(self.root / "canon/entities/third.json")
        self.assertTrue(any("third.json" in p for p in CanonStore(self.root).validate_canon()))

    def test_two_files_with_one_id(self):
        self.write(self.rec()); self.write(self.rec(), name="mira-2")
        self.assertTrue(any("mira-2.json" in p for p in CanonStore(self.root).validate_canon()))
        (self.root / "canon/entities/mira-2.json").unlink()
        self.write({"id": "mira", "kind": "doctrine"}, name="z")  # an older file that would replace the approved one
        self.assertTrue(any("z.json" in p for p in CanonStore(self.root).validate_canon()))
        self.assertIn("z.json", self.run_check()[1])

    def test_a_real_person_says_yes_before_the_lock(self):
        (self.root / "reference/mira/photos").mkdir(); (self.root / "reference/mira/photos/1.jpg").write_bytes(b"p")
        rp = {"photoStack": ["reference/mira/photos"], "approval": {"state": "gated", "by": "Mira", "on": None}}
        for a in (rp["approval"], {"state": "none-required"}, {"state": "approved"}, {"state": "approved", "by": "claude", "on": "2026-12-19"}, {"state": "approved", "by": "Mira", "on": "soon"}):
            self.refused("approval", self.rec(realPerson={**rp, "approval": a}))
        self.universe({"subjectApproval": {"realLivingPerson": "none-required"}}); self.clean(self.rec(realPerson=rp))
        self.universe({}); self.clean(self.rec(realPerson={**rp, "approval": {"state": "approved", "by": "Mira", "on": "2026-12-19"}}))
        self.refused("not in the universe", self.rec(realPerson={**rp, "photoStack": ["reference/mira/gone"]}))
        self.refused("plain path", self.rec(status="unlocked", realPerson={**rp, "photoStack": ["/Users/x/photos"]}))
        self.refused("not a picture", self.rec(status="unlocked", realPerson={**rp, "photoStack": ["universe.json"]}))
        (self.root / "reference/mira/none").mkdir()
        self.refused("no pictures", self.rec(status="unlocked", realPerson={**rp, "photoStack": ["reference/mira/none"]}))
        self.refused("none-required", self.rec(status="unlocked", realPerson={**rp, "approval": {"state": "none-required"}}))
        e = self.rec(status="unlocked", realPerson=rp)
        with redirect_stderr(io.StringIO()):
            lock_shot(e, "back", "reference/mira/body.png"); self.assertEqual(e["status"], "unlocked")
            lock_shot(e, "back", "reference/mira/body.png", subject_approval="none-required"); self.assertEqual(e["status"], "locked")

    def test_an_archive_points_somewhere_real(self):
        a = {"on": "2026-12-28", "reason": "a new design"}
        self.clean(self.rec(lifecycle="archived", archived=a))
        self.refused("supersededBy", self.rec(lifecycle="archived", archived={**a, "supersededBy": "nobody"}))
        self.refused("supersededBy", self.rec(lifecycle="archived", archived={**a, "supersededBy": "mira"}))
        self.refused("supersededBy", self.rec(lifecycle="archived", archived={**a, "supersededBy": ":"}))
        self.refused("reason", self.rec(lifecycle="archived", archived={**a, "reason": "  "}))
        self.clean(self.rec(lifecycle="archived", archived={**a, "supersededBy": "elsewhere:mira"}))
        self.write({"id": "mira-2", "kind": "doctrine"}, name="legacy"); self.clean(self.rec(lifecycle="archived", archived={**a, "supersededBy": "mira-2"}))
        self.refused("archived.on", self.rec(lifecycle="archived", archived={**a, "on": "2026-13-01"}))

    def test_an_older_record_is_left_alone(self):
        self.write(self.rec(standard=..., authority={"lockedBy": "claude"}))
        self.assertEqual(CanonStore(self.root).validate_canon(), [])
        self.assertEqual(self.run_check()[0], 1)

    def test_an_older_record_with_a_text_approval_is_reported_not_a_crash(self):
        self.write(self.rec(standard=..., realPerson={"photoStack": ["reference/mira/face.png"], "approval": "approved"}))
        self.assertTrue(any("approval" in p for p in CanonStore(self.root).validate_canon()))

    def test_malformed_is_reported_not_a_crash(self):
        for d in (self.rec(structured=[]), self.rec(structured=self.s(sheets=[])), self.rec(structured=self.s(requiredForRender=[{}])),
                  self.place(emptyPlates="x.png"), self.rec(authority="gary"), self.rec(structured=self.s(altLooks=[])), self.rec(realPerson=[1]),
                  self.rec(structured=[1]), self.rec(structured="x"), self.rec(structured=self.s(requiredForRender=None)), self.rec(kind=["prop"]),
                  self.rec(status=[]), self.rec(id=[]), self.rec(standard=[STANDARD]), self.place(emptyPlatesExpected="3"), self.place(emptyPlatesExpected=0), self.place(emptyPlatesExpected=True),
                  self.rec(status="unlocked", authority={"lockedBy": ["Ada Reyes"], "lockedOn": 20261220}), self.rec(status="unlocked", realPerson={"photoStack": ["reference/mira/face.png"], "approval": {"state": "gated", "by": 3}}), self.rec(lifecycle=["active"]), self.place(emptyPlates=[None]), self.place(map=3), self.rec(structured=self.s(altLooks={"w": {"sheets": []}})),
                  self.rec(structured=self.s(sheets={"a": {"path": "reference/mira/face.png", "role": []}})), self.rec(structured=self.s(implementation={"kind": []})),
                  self.rec(lifecycle="archived", archived={"on": "2026-12-28", "reason": "x", "supersededBy": ["a"]})):
            self.write(d); self.assertEqual(self.run_check()[0], 1, d)
            self.assertTrue(CanonStore(self.root).validate_canon(), d)
        code, out = self.run_check("--json", eid="nobody")
        self.assertEqual(code, 2); self.assertIn("error", json.loads(out))

    def test_another_look_keeps_the_face(self):
        body = {"sheets": {"forward-fullbody": "reference/mira/room.png"}}
        self.refused("altLooks.winter", self.rec(structured=self.s(altLooks={"winter": body})))
        self.clean(self.rec(structured=self.s(altLooks={"winter": {**body, "keepSheets": ["face-neutral"]}})))
        self.refused("keepSheets", self.rec(structured=self.s(altLooks={"winter": {**body, "keepSheets": ["face"]}})))
        self.refused("not in the universe", self.rec(structured=self.s(altLooks={"winter": {**body, "anchorPhoto": "reference/mira/gone.png"}})))

    def test_pictures_live_under_the_asset_root(self):
        (self.root / "art").mkdir(); (self.root / "reference").rename(self.root / "art" / "reference")
        (self.root / "universe.json").write_text(json.dumps({"id": "t", "name": "T", "assetRoot": "art"}))
        self.clean(self.rec())
        self.write(scaffold_entity("prop", "mira", "Mira"))
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            # found under assetRoot, and stopped only because no person has been shown it yet
            with self.assertRaisesRegex(ValueError, "nobody has been shown"):
                main(["lock-shot", str(self.root), "mira", "hero", "reference/mira/face.png"])

    def test_every_render_is_given_the_face(self):
        self.refused("requiredForRender", self.rec(structured=self.s(requiredForRender=["forward-fullbody"])))
        self.refused("altLooks.winter", self.rec(structured=self.s(altLooks={"winter": {"anchorPhoto": "reference/mira/face.png"}})))
        self.clean(self.rec(structured=self.s(requiredForRender=[], requiredForRenderOnLock=["forward-fullbody", "face-neutral"])))

    def test_the_original_is_checked_wherever_its_code_lives(self):
        impl = {"kind": "component", "repo": "site", "path": "Ribbon.tsx", "compareAgainst": "reference/mira/face.png"}
        m = lambda **o: self.rec(kind="motif", structured=self.s(sheets={}, requiredForRender=[], implementation={**impl, **o}))
        self.clean(m()); self.refused("not a picture", m(compareAgainst="universe.json"))
        e = m(compareAgainst=None); e["status"] = "unlocked"; e["structured"]["sheets"] = {"detail": None}
        with redirect_stderr(io.StringIO()):
            lock_shot(e, "detail", "reference/mira/face.png")
        self.assertEqual(e["status"], "unlocked", "nothing to compare a copy with")

    def test_the_locker_rechecks_after_a_look_and_on_disk(self):
        with redirect_stderr(io.StringIO()):
            e = self.rec(realPerson={"photoStack": ["reference/mira/face.png"], "approval": {"state": "gated"}}, structured=self.s(altLooks={"winter": {}}))
            lock_shot(e, "face-neutral", "reference/mira/face.png", look="winter"); self.assertEqual(e["status"], "unlocked")
            e.pop("realPerson"); lock_shot(e, "face-neutral", "reference/mira/face.png", look="winter"); self.assertEqual(e["status"], "locked")
            g = self.rec(status="unlocked", structured=self.s(sheets={"face-neutral": "reference/mira/gone.png", "forward-fullbody": None}))
            with patch("agenticstory.seen.seen_problem", return_value=None):
                lock_shot(g, "forward-fullbody", "reference/mira/body.png", root=str(self.root))
            self.assertEqual(g["status"], "unlocked", "the face is not on disk")

    def test_json(self):
        self.write(self.rec()); code, out = self.run_check("--json")
        got = json.loads(out); self.assertEqual((code, got["problems"], got["pictures"], got["withRecipe"]), (0, [], 2, 0))

    def test_a_new_record_names_the_standard_and_passes_as_a_draft(self):
        for kind in ("character", "prop", "motif", "setting", "visual-metaphor", "group"):
            e = scaffold_entity(kind, "mira", "Mira"); self.assertEqual((e["standard"], e["status"]), (STANDARD, "unlocked"))
            self.write(e); self.assertEqual(self.run_check()[0], 0, (kind, self.run_check()[1]))
        self.assertNotIn("standard", scaffold_entity("doctrine", "d", "D"))

    def test_the_locker_only_says_locked_when_it_is(self):
        e = scaffold_entity("prop", "mira", "Mira")
        lock_shot(e, "hero", "reference/mira/face.png"); self.assertEqual(e["status"], "unlocked", "no approver, no details")
        e["authority"]["lockedBy"] = "Ada Reyes"; e["structured"]["invariants"] = ["one red handle"]
        lock_shot(e, "hero", "reference/mira/face.png"); self.assertEqual(e["status"], "locked")
        self.clean(e)
        e["structured"]["invariants"] = []; lock_shot(e, "detail", "reference/mira/body.png"); self.assertEqual(e["status"], "unlocked", "a claim that lost its proof")
        e["structured"]["invariants"] = ["one red handle"]; e["status"] = "candidate"
        lock_shot(e, "detail", "reference/mira/body.png"); self.assertEqual(e["status"], "candidate", "a decision is a person's to end")
        h = scaffold_entity("character", "mira", "Mira"); h["authority"]["lockedBy"] = "Ada Reyes"; h["structured"]["invariants"] = ["a green coat"]
        lock_shot(h, "forward-fullbody", "reference/mira/body.png"); self.assertEqual(h["status"], "unlocked", "no face yet")
        lock_shot(h, "face-neutral", "reference/mira/face.png"); self.assertEqual(h["status"], "locked")
        c = scaffold_entity("setting", "mira", "Mira"); c["contract"].update(self.place()["contract"], turnaround=None)
        lock_shot(c, "turnaround", "reference/mira/room.png"); self.assertEqual(c["status"], "unlocked")
