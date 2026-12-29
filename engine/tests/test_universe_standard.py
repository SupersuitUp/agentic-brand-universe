"""A brand universe's `universe.json` as a checked record (SPEC §11, v0.71): `validate` for a universe that names the standard."""
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from agenticstory import SPEC_VERSION
from agenticstory.cli import main
from agenticstory.store import CanonStore
from agenticstory.universe_standard import STANDARD

PACK = "reference/style/ink"


class UniverseStandardTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="abu-universe-"))
        for p in (f"{PACK}/refs/a.png", "reference/other.png", "marks/mark.svg"):
            (self.root / p).parent.mkdir(parents=True, exist_ok=True)
            (self.root / p).write_bytes(p.encode())
        (self.root / PACK / "pack.json").write_text(json.dumps({"id": "ink", "anchor": "refs/a.png", "refs": ["refs/a.png"]}))

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def uni(self, **identity):
        i = {"mark": "By Lantern Tea", "voice": {"capitalize": ["Lantern"]}, "subjectApproval": {"realLivingPerson": "requires-blessing"},
             "register": {"name": "ink on paper", "stylePack": PACK, "rejectedPoles": ["photoreal"]}}
        i.update(identity)
        return {"standard": STANDARD, "name": "lantern-tea", "spec": {"version": "0.71"}, "identity": {k: v for k, v in i.items() if v is not ...}}

    def reg(self, **over):
        return self.uni(register={"name": "ink", **over})

    def check(self, u):
        (self.root / "universe.json").write_text(u if isinstance(u, str) else json.dumps(u))
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = main(["validate", str(self.root)])
        return code, out.getvalue()

    def clean(self, u):
        code, out = self.check(u); self.assertEqual(code, 0, out)

    def refused(self, word, u):
        code, out = self.check(u); self.assertEqual(code, 1, (word, out)); self.assertIn(word, out)

    def test_a_sound_one_passes(self):
        self.clean(self.uni()); self.clean({**self.uni(), "assetRoot": "."}); self.clean({**self.uni(), "note": "anything else"})

    def test_an_older_one_works_as_before(self):
        self.clean({"name": "T", "identity": {"register": {"anchor": "gone.png"}}})

    def test_who_it_is(self):
        for name in (None, "", "Lantern Tea", 3):
            self.refused("name", {**self.uni(), "name": name})
        for std in (None, "https://hypercontext.wiki/standards/brand-universe/v2", [STANDARD]):
            self.refused("standard", {**self.uni(), "standard": std})
        for spec in ({}, {"version": "0.71.0"}, ...):  # the framework's own number, never the standard's business
            self.clean({k: v for k, v in {**self.uni(), "spec": spec}.items() if v is not ...})
        for spec in ({"version": 0.71}, "0.71"):
            self.refused("spec", {**self.uni(), "spec": spec})

    def test_it_holds_everything_it_names(self):
        for root in ("..", "/tmp", "~/art", "gone"):
            self.refused("assetRoot", {**self.uni(), "assetRoot": root})
        self.clean(self.uni(mark="marks/mark.svg", favicon="marks/mark.svg"))
        self.refused("identity.mark", self.uni(mark="marks/gone.svg"))
        (self.root / "art").mkdir(); self.clean({**self.uni(), "assetRoot": "art"})
        (self.root / "canon/craft").mkdir(parents=True)
        t = {"paper": {"hex": "#f6efe2"}, "ink": "#111"}
        (self.root / "canon/craft/palette.json").write_text(json.dumps({"id": "palette", "kind": "register-rule", "summary": "s", "tokens": t}))
        out = self.root.parent / f"{self.root.name}-out.json"; out.write_text(json.dumps({"tokens": t})); self.addCleanup(out.unlink)
        roles = {"ground": "paper", "text": "ink", "accent": "ink"}
        s = lambda ref, r=roles: self.uni(surfaces={"_comment": "ok", "default": {"tokens": ref, "roles": r}})
        self.clean(s("canon/craft/palette.json#tokens"))
        self.refused("default", self.uni(surfaces={"deck": s("canon/craft/palette.json#tokens")["identity"]["surfaces"]["default"]}))
        self.refused("inside the universe", s(f"../{out.name}#tokens")); self.refused("inside the universe", s(f"{out}#tokens"))
        self.refused("accent", s("canon/craft/palette.json#tokens", {**roles, "accent": "red"}))
        self.refused("must be", s("canon/craft/palette.json#tokens", {**roles, "accent": ["ink"]}))
        self.refused("identity.favicon", self.uni(favicon="../mark.svg"))
        self.clean(self.uni(mark="LANTERN TEA / AUSTIN"))

    def test_the_look_is_one_look(self):
        self.clean(self.uni(register=...)); self.clean(self.reg())  # not chosen yet
        self.clean(self.reg(stylePack="ink")); self.clean(self.reg(anchor="reference/other.png"))
        self.refused("two looks", self.reg(stylePack=PACK, anchor=f"{PACK}/refs/a.png"))
        self.refused("two looks", self.reg(stylePack=PACK, anchor="reference/other.png"))
        self.refused("stylePack", self.reg(stylePack="gone")); self.refused("stylePack", self.reg(stylePack="../ink"))
        self.refused("anchor", self.reg(anchor="reference/gone.png")); self.refused("not a picture", self.reg(anchor="universe.json"))
        self.refused("name", self.uni(register={"stylePack": PACK}))
        self.refused("name", self.uni(register={}))
        (self.root / "a/b").mkdir(parents=True); (self.root / "a/b/x.png").write_bytes(b"x"); (self.root / "a/b/pack.json").write_text('{"standard": "wrong", "anchor": "x.png"}')
        self.refused("reference/style", self.reg(stylePack="a/b"))  # where no other check would look at it
        for pack in ({"anchor": "."}, {"anchor": "../../../../../out.png"}, {"anchor": "/etc/passwd"}, {"anchor": "\0"}, {"anchor": 1}, {"anchor": "pack.json"}, {}, [1], "x"):
            (self.root / PACK / "pack.json").write_text(json.dumps(pack))
            self.refused("stylePack", self.uni())
        (self.root / PACK / "pack.json").write_text(json.dumps({"id": "ink", "anchor": "refs/a.png", "refs": ["refs/a.png"]}))
        (self.root / PACK / "refs" / "a.png").unlink()
        self.refused("stylePack", self.uni())

    def test_real_people_are_asked_unless_a_person_turns_it_off(self):
        self.refused("subjectApproval", self.uni(subjectApproval=...)); self.refused("subjectApproval", self.uni(subjectApproval={"realLivingPerson": "none_required"}))
        off = lambda **d: self.uni(subjectApproval={"realLivingPerson": "none-required", **d})
        who = {"by": "Ada Reyes", "on": "2026-12-20", "verbatim": "Do not ask each time."}
        self.clean(off(decided=who))
        for d in ({}, {"decided": {**who, "by": "claude"}}, {"decided": {**who, "by": "AI bot"}}, {"decided": {**who, "on": "soon"}}, {"decided": {**who, "on": "2026-02-30"}}, {"decided": {**who, "verbatim": ""}}, {"decided": "yes"}):
            self.refused("decided", off(**d))

    def test_words_the_checker_can_use(self):
        v = lambda **o: self.uni(voice=o)
        self.clean(v(preferTerms=[{"prefer": "Lantern Tea", "avoid": ["the shop"], "except": [], "severity": "block"}]))
        self.clean(v(preferTerms=[{"prefer": "Lantern Tea", "avoid": "the shop"}]))
        for bad in ([{"prefer": "X", "avoid": ["x"], "except": ""}], [{"prefer": "X", "avoid": ["(?i)x"]}], [{"prefer": "X", "avoid": [")("]}], [{"prefer": "X", "avoid": ["x{4294967295}"]}], [{"avoid": ["x"]}], [{"prefer": "X"}], [{"prefer": "X", "avoid": ["("]}], [{"prefer": "X", "avoid": ["x"], "except": ["["]}], [{"prefer": "X", "avoid": ["x"], "severity": "loud"}], ["X"]):
            self.refused("preferTerms", v(preferTerms=bad))

    def test_wrong_shape_is_reported_not_a_crash(self):
        for u in ("[]", "{", "3", '"x"'):
            self.refused("universe.json", u)
        for u in ({**self.uni(), "identity": []}, {**self.uni(), "assetRoot": 3}, self.uni(surfaces={"default": []}), self.uni(surfaces={"default": {"tokens": 3}}), self.uni(register=[]), self.uni(voice=[]), self.uni(voice={"capitalize": "Lantern"}),
                  self.uni(voice={"preferTerms": {}}), self.uni(subjectApproval="none-required"), self.uni(mark=["x"]), self.reg(stylePack=["ink"]), self.reg(anchor=3), self.reg(rejectedPoles="x"), self.uni(surfaces=[])):
            self.refused("must be", u)
        self.refused("identity", {k: v for k, v in self.uni().items() if k != "identity"})

    def test_a_broken_part_breaks_the_whole(self):
        (self.root / "canon/entities").mkdir(parents=True)
        (self.root / "canon/entities/mira.json").write_text(json.dumps({"standard": "https://hypercontext.wiki/standards/canon-entity/v1", "id": "mira", "kind": "character", "status": "locked"}))
        self.refused("mira", self.uni())

    def test_init_names_it_and_refuses_a_bad_name_before_it_writes(self):
        t = self.root / "new"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["init", str(t), "--name", "lantern-tea"]), 0)
            u = json.loads((t / "universe.json").read_text()); self.assertEqual((u["standard"], u["spec"]["version"]), (STANDARD, SPEC_VERSION))
            self.assertEqual(CanonStore(t).validate_canon(), [])
            a = self.root / "art-root"; self.assertEqual(main(["init", str(a), "--name", "x", "--asset-root", "art"]), 0)
            self.assertEqual(CanonStore(a).validate_canon(), [])
            out = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, out); (self.root / "linked").mkdir(); (self.root / "linked/art").symlink_to(out)
            self.assertEqual(main(["init", str(self.root / "linked"), "--name", "x", "--asset-root", "art"]), 1); self.assertEqual(list(out.iterdir()), [])
            for args in (["--name", "Lantern Tea"], ["--name", "x", "--asset-root", ".."], *(["--name", "x", "--asset-root", r] for r in ("universe.json", "canon/README.md", ".gitignore/x"))):
                bad = self.root / "bad"; self.assertEqual(main(["init", str(bad), *args]), 1); self.assertFalse(bad.exists(), args)


if __name__ == "__main__":
    unittest.main()
