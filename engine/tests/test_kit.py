"""The kit (SPEC §13.1, v0.60): pieces and no-gos, validated by `validate` and enforced by
`check-kit`. Earned 2026-10-06 on continental-works, where Gary rejected the six stripes run
down one edge of a selected card and asked that ABU catalog "all these different Lego pieces of
the brand and no-goes".
"""
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from agenticstory.cli import main
from agenticstory.kit import scan
from agenticstory.store import CanonStore

ASCENT = {
    "id": "the-ascent", "kind": "register-rule", "name": "A", "summary": "s",
    "rules": ["ONE CONTINUOUS RIBBON, NEVER DISCONNECTED PIECES. Gary: 'I don't love the rainbow disconnected'."],
    "tokens": {"teal": {"hex": "#105971"}, "mustard": {"hex": "#E9A23B"}, "tomato": {"hex": "#DB371F"}},
    "icon": {"rules": ["six stripes at 64px and up; three (teal, mustard, tomato) at 36 to 48px"]},
    "surfaces": {"frapp": {"roles": {"chosenOption": "the selection ring (brand-kit selection-ring)"}}},
}

# The two shapes the no-go was written against, as they shipped.
READER_CSS = """.pick button[aria-checked="true"]{background-color:var(--card);border-color:var(--teal);color:var(--ink);background-image:var(--ribbon-across);background-repeat:no-repeat;background-size:12px 100%;padding-left:18px}
"""
FRAPP_STYLE = """const css = `
.opts label:has(input:checked)::before{content:"";position:absolute;inset:0 auto 0 0;width:.55rem;background:var(--ribbon-edge)}
`;
"""
RING_CSS = """.pick button[aria-checked="true"]{background-color:var(--card);border-color:var(--teal);box-shadow:var(--ring)}
.ribbon i:nth-child(1){background:var(--stripe-1)}
"""
DETECT = [
    {"pattern": r"""(?:checked|selected|chosen)[^{}]*\{(?=[^}]*(?:ribbon|stripe))(?=[^}]*background-size:\s*[\d.]+(?:px|rem|em)\s+100%)""",
     "note": "a striped background sized to a narrow strip inside the chosen element"},
    {"pattern": r"""(?:checked|selected|chosen)[^{}]*::?(?:before|after)\s*\{(?=[^}]*(?:ribbon|stripe))(?=[^}]*(?:inset:\s*0\s+auto\s+0\s+0|left:\s*0))""",
     "note": "a striped pseudo-element bar pinned to the chosen element's edge"},
]


def kit(**over):
    k = {
        "id": "brand-kit", "kind": "kit", "name": "Kit", "summary": "pieces and no-gos",
        "tokensFrom": "canon/craft/the-ascent.json#tokens",
        "pieces": [{
            "id": "selection-ring", "name": "The selection ring", "for": "marking the chosen option",
            "recipe": {"tokens": ["teal", "mustard", "tomato"],
                       "css": "border:2px solid teal; box-shadow: inset 0 0 0 2px mustard, inset 0 0 0 4px tomato"},
            "definedAt": "canon/craft/the-ascent.json#icon.rules.0",
            "decided": {"by": "Gary Sheng", "on": "2026-10-06", "verbatim": "make it like a full multi-border"},
        }],
        "noGos": [{
            "id": "edge-stripe-on-selection", "refuses": "stripes down one edge of a selected element",
            "why": "it reads as a tab, not a choice", "instead": "selection-ring",
            "decided": {"by": "Gary Sheng", "on": "2026-10-06", "verbatim": "I really don't like it"},
            "supersedes": [{"at": "canon/craft/the-ascent.json#surfaces.frapp.roles.chosenOption",
                            "said": "the six-stripe ribbon down its leading edge"}],
            "detect": DETECT,
        }, {
            "id": "disconnected-ribbon-pieces", "refuses": "a stripe flourish not connected to the ribbon",
            "why": "there is one ribbon", "instead": None, "insteadNote": "extend the one ribbon",
            "decided": {"by": "Gary Sheng", "on": "2026-09-28"},
            "source": [{"at": "canon/craft/the-ascent.json#rules.0", "quote": "ONE CONTINUOUS RIBBON, NEVER DISCONNECTED PIECES"}],
        }],
    }
    k.update(over)
    return k


class KitTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="abu-kit-"))
        (self.dir / "canon" / "entities").mkdir(parents=True)
        (self.dir / "canon" / "craft").mkdir(parents=True)
        (self.dir / "universe.json").write_text(json.dumps({"id": "t", "name": "T", "assetRoot": ".", "identity": {}}))
        self.write_ascent(ASCENT)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def write_ascent(self, rec):
        (self.dir / "canon" / "craft" / "the-ascent.json").write_text(json.dumps(rec))

    def problems(self, k):
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(k))
        return [p for p in CanonStore(self.dir).validate_canon() if "kit" in p]

    def test_a_sound_kit_validates(self):
        self.assertEqual(self.problems(kit()), [])

    def test_no_kit_is_fine(self):
        self.assertEqual([p for p in CanonStore(self.dir).validate_canon() if "kit" in p], [])

    def test_instead_must_name_a_piece(self):
        k = kit(); k["noGos"][0]["instead"] = "selection-halo"
        self.assertTrue(any("not a piece in any kit" in p for p in self.problems(k)))

    def test_null_instead_needs_a_note(self):
        k = kit(); k["noGos"][1].pop("insteadNote")
        self.assertTrue(any("insteadNote" in p for p in self.problems(k)))

    def test_a_no_go_that_names_a_file_needs_a_detector(self):
        # 2026-10-25: the CW ribbon mark was a no-go naming its file, with only a detectNote,
        # and shipped again the same week in a new lockup that nothing flagged.
        k = kit(); k["noGos"][1]["refuses"] = "the retired mark, public/brand/cw-mark.svg"
        self.assertTrue(any("names a file" in p for p in self.problems(k)))
        k["noGos"][1]["detect"] = [{"pattern": "cw-mark\\.svg", "note": "the retired file"}]
        self.assertFalse(any("names a file" in p for p in self.problems(k)))

    def test_a_ruling_with_no_provenance_is_refused(self):
        k = kit(); k["pieces"][0].pop("decided")
        self.assertTrue(any("'decided' is missing" in p for p in self.problems(k)))
        k = kit(); k["noGos"][0]["decided"] = {"by": "Gary Sheng", "on": "Oct 6"}
        got = "\n".join(self.problems(k))
        self.assertIn("YYYY-MM-DD", got)
        self.assertIn("verbatim is missing", got)

    def test_a_harvested_quote_must_still_be_in_canon(self):
        rec = json.loads(json.dumps(ASCENT)); rec["rules"] = ["One ribbon."]
        self.write_ascent(rec)
        self.assertTrue(any("no longer says" in p for p in self.problems(kit())))

    def test_a_superseded_line_that_still_says_the_old_thing_is_refused(self):
        rec = json.loads(json.dumps(ASCENT))
        rec["surfaces"]["frapp"]["roles"]["chosenOption"] = "teal border plus the six-stripe ribbon down its leading edge"
        self.write_ascent(rec)
        self.assertTrue(any("STILL says" in p for p in self.problems(kit())))

    def test_a_piece_needs_a_recipe_or_a_pointer_that_resolves(self):
        k = kit(); k["pieces"][0].pop("recipe"); k["pieces"][0]["definedAt"] = "canon/craft/the-ascent.json#icon.rules.9"
        got = "\n".join(self.problems(k))
        self.assertIn("does not resolve", got)
        k = kit(); k["pieces"][0].pop("recipe"); k["pieces"][0].pop("definedAt")
        self.assertTrue(any("'recipe' or a 'definedAt'" in p for p in self.problems(k)))

    def test_recipe_tokens_are_checked(self):
        k = kit(); k["pieces"][0]["recipe"]["tokens"].append("gold")
        self.assertTrue(any("recipe token 'gold'" in p for p in self.problems(k)))

    def test_duplicate_ids_and_bad_patterns_are_refused(self):
        k = kit(); k["noGos"][1]["id"] = "selection-ring"; k["noGos"][0]["detect"] = [{"pattern": "(unclosed"}]
        got = "\n".join(self.problems(k))
        self.assertIn("already used", got)
        self.assertIn("does not compile", got)

    def test_a_sibling_repo_source_is_recorded_not_checked(self):
        k = kit(); k["noGos"][1]["source"].append({"at": "other-repo:STATE.md@abc123", "quote": "no italics"})
        self.assertEqual(self.problems(k), [])

    def test_definedat_may_point_into_a_consuming_repo(self):
        # #72: a piece whose definition lives in a consuming repo's code (supersuit-wiki's
        # clip-kit.tsx) is recorded, not checked, as a sibling source already is.
        k = kit(); k["pieces"][0].pop("recipe")
        k["pieces"][0]["definedAt"] = ["supersuit-wiki:src/video/clip-kit.tsx@bf0bbf47"]
        self.assertEqual(self.problems(k), [])
        # An in-universe pointer is still checked.
        k["pieces"][0]["definedAt"].append("canon/craft/the-ascent.json#icon.rules.9")
        self.assertTrue(any("does not resolve" in p for p in self.problems(k)))

    def test_draws_from_names_pieces_that_exist(self):
        # #73: renaming a piece must not silently orphan the pieces composed of it.
        k = kit()
        k["pieces"].append({"id": "chosen-card", "name": "Chosen card", "for": "a chosen card",
                            "recipe": {"css": "x"}, "drawsFrom": ["selection-ring"],
                            "decided": {"by": "Gary Sheng", "on": "2026-12-14", "verbatim": "yes"}})
        self.assertEqual(self.problems(k), [])
        k["pieces"][0]["id"] = "selection-halo"; k["noGos"][0]["instead"] = "selection-halo"
        self.assertTrue(any("drawsFrom names 'selection-ring', which is not a piece" in p for p in self.problems(k)))
        k["pieces"][1]["drawsFrom"] = "selection-halo"
        self.assertTrue(any("drawsFrom must be a list" in p for p in self.problems(k)))
        k["pieces"][1]["drawsFrom"] = ["chosen-card"]
        self.assertTrue(any("names the piece itself" in p for p in self.problems(k)))

    def _generator(self, gid, approved):
        g = self.dir / "generators" / gid
        (g / "out").mkdir(parents=True, exist_ok=True)
        (g / "draw.py").write_text("print('x')\n")
        (g / "out" / "a.svg").write_text("<svg/>")
        rec = {"id": gid, "kind": "generator", "entrypoint": "draw.py", "determinism": "pure",
               "outputs": [{"path": "out/a.svg"}]}
        if approved is not None:
            rec["approved"] = approved
        (g / "generator.json").write_text(json.dumps(rec))

    def test_an_approved_generator_output_needs_a_kit_piece(self):
        # #74: pluma-quill-animation's trailer was golden in generator.json#approved and absent
        # from the kit for four days.
        self._generator("quill-film", {"film": "out/a.svg", "by": "Gary Sheng", "on": "2026-12-10", "verbatim": "Gary approves it"})
        self._generator("drafts", None)
        got = [p for p in self.problems(kit()) if p.startswith("generator ")]
        self.assertEqual(len(got), 1)
        self.assertIn("generator 'quill-film'", got[0])
        k = kit(); k["pieces"][0]["definedAt"] = ["canon/craft/the-ascent.json#icon.rules.0",
                                                  "generators/quill-film/generator.json#approved"]
        self.assertEqual([p for p in self.problems(k) if p.startswith("generator ")], [])
        self._generator("quill-film", {"by": "Gary Sheng", "notAKitPiece": "a one-off for one deck"})
        self.assertEqual([p for p in self.problems(kit()) if p.startswith("generator ")], [])

    def test_no_kit_means_no_generator_check(self):
        self._generator("quill-film", {"by": "Gary Sheng", "on": "2026-12-10", "verbatim": "yes"})
        self.assertEqual([p for p in CanonStore(self.dir).validate_canon() if "kit piece" in p], [])

    def _surface(self):
        site = self.dir / "site"
        (site / "node_modules" / "x").mkdir(parents=True)
        (site / "reader.css").write_text(READER_CSS)
        (site / "frapp-style.mjs").write_text(FRAPP_STYLE)
        (site / "ring.css").write_text(RING_CSS)
        (site / "node_modules" / "x" / "skip.css").write_text(READER_CSS)
        return site

    def test_scan_finds_both_shipped_shapes_and_passes_the_ring(self):
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(kit()))
        hits = scan(CanonStore(self.dir).craft, [str(self._surface())])
        files = sorted(Path(h["file"]).name for h in hits)
        self.assertEqual(files, ["frapp-style.mjs", "reader.css"])
        self.assertTrue(all(h["nogo"] == "edge-stripe-on-selection" and h["instead"] == "selection-ring" for h in hits))
        self.assertEqual([h["line"] for h in hits if h["file"].endswith(".mjs")], [2])

    def test_check_kit_exit_codes(self):
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(kit()))
        site = self._surface()
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["check-kit", str(self.dir), str(site)]), 1)
        self.assertIn("NO-GO edge-stripe-on-selection", out.getvalue())
        self.assertIn("The selection ring", out.getvalue())
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["check-kit", str(self.dir), str(site / "ring.css")]), 0)
        k = kit(); k["noGos"][0].pop("detect"); k.pop("tokensFrom")
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(k))
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["check-kit", str(self.dir), str(site)]), 2)

    # ---- the palette (v0.61): a colour the token file does not hold is refused ----
    def test_off_palette_colours_are_refused_and_tokens_pass(self):
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(kit()))
        site = self.dir / "pal"; site.mkdir()
        (site / "ok.css").write_text(".a{color:#105971;background:#fff;border-color:rgba(233,162,59,.4)}\n.b{color:#e9a23b80}\n")
        (site / "bad.tsx").write_text('const a = "x";\nconst s = { boxShadow: "0 1px 2px rgba(30,25,20,0.5)", color: "#123456" };\n<a href="#top">up</a>\n<div className="ring-1 ring-black/5 shadow-[0_2px_8px_rgba(10,11,12,0.5)] bg-(--r-teal)" />\n')
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["check-kit", str(self.dir), str(site)]), 1)
        got = out.getvalue()
        self.assertIn("OFF-PALETTE #1E1914", got)
        self.assertIn("OFF-PALETTE #123456", got)
        self.assertIn("OFF-PALETTE ring-black/5", got, "a Tailwind palette class is a colour the universe never chose")
        self.assertIn("OFF-PALETTE #0A0B0C", got, "an rgba inside a Tailwind arbitrary value still counts")
        self.assertNotIn("ok.css", got, "tokens, white and a token with alpha are on the palette")
        self.assertNotIn("#TOP", got.upper().replace("#TOP\">", ""), "an anchor is not a colour")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["check-kit", str(self.dir), str(site), "--no-palette"]), 0)

    def test_an_off_palette_svg_is_refused(self):
        """#63: DEFAULT_FILES left out *.svg, so a cover drawn in an off-canon fill passed."""
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(kit()))
        site = self.dir / "svg"; site.mkdir()
        (site / "cover.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"><rect fill="#123456"/>'
                                        '<path stroke="#105971"/><stop stop-color="#ABCDEF"/></svg>\n')
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["check-kit", str(self.dir), str(site)]), 1)
        got = out.getvalue()
        self.assertIn("OFF-PALETTE #123456", got)
        self.assertIn("OFF-PALETTE #ABCDEF", got)
        self.assertNotIn("OFF-PALETTE #105971", got, "a token is on the palette in an SVG too")

    def test_css_built_in_python_is_read_and_a_number_in_prose_is_not_a_colour(self):
        """#68: check-kit skipped `.py`, so CSS a Python renderer writes was never checked, and a
        claim number in running text (`Claim #164208`) was refused as an off-palette colour."""
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(kit()))
        site = self.dir / "py"; site.mkdir()
        (site / "render.py").write_text('STYLE = "<style>.h{color:#13365c}</style>"\n'
                                        'OK = \'<p style="color:#105971">\'\n'
                                        'print(f"Claim #164208 was approved")\n')
        (site / "page.html").write_text("<p>Claim #164208 was approved. See ticket #abcdef too.</p>\n"
                                        '<p style="color: #123456">x</p>\n<td>#654321</td>\n')
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["check-kit", str(self.dir), str(site)]), 1)
        got = out.getvalue()
        self.assertIn("OFF-PALETTE #13365C", got, "CSS inside a Python string is checked")
        self.assertIn("OFF-PALETTE #123456", got, "an inline style in HTML is still checked")
        self.assertNotIn("#164208", got, "a number in prose is not a colour")
        self.assertNotIn("#ABCDEF", got.upper().replace("OFF-PALETTE", ""), "a ticket id in prose is not a colour")
        self.assertNotIn("#654321", got, "text inside an element is prose, not CSS")
        self.assertNotIn("#105971", got)

    def test_an_issue_number_in_a_code_comment_is_not_a_colour(self):
        """#71: `(#6519)` in a code comment was read as the colour #665511 and refused on a push. A
        colour in a comment is never rendered, so `//`, `/* */`, `<!-- -->` and a block comment's
        `*` lines are not scanned. The code before a comment on the same line still is."""
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(kit()))
        site = self.dir / "cm"; site.mkdir()
        (site / "a.ts").write_text("const x = 1; // fixed in (#6519)\n"
                                   "// issues #6519, #6520\n"
                                   "/* see (#6521) */ const y = 2;\n"
                                   "/**\n * Refs (#6522), #6523\n */\n"
                                   "const z = { color: '#123456' }; // (#6524)\n"
                                   "const u = 'https://example.com/#abc';\n")
        (site / "b.css").write_text("/* was (#6525) */ .a{color:#13365c}\n* { color: #654321 }\n")
        (site / "c.html").write_text("<!-- (#6526) --><p style=\"color:#246802\">x</p>\n")
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["check-kit", str(self.dir), str(site)]), 1)
        got = out.getvalue()
        for n in ("6519", "6520", "6521", "6522", "6523", "6524", "6525", "6526"):
            self.assertNotIn(f"#{n[0]*2}{n[1]*2}{n[2]*2}", got, f"#{n} in a comment is not a colour")
        self.assertIn("OFF-PALETTE #123456", got, "code before a comment is still checked")
        self.assertIn("OFF-PALETTE #13365C", got, "CSS after a closed block comment is still checked")
        self.assertIn("OFF-PALETTE #654321", got, "a universal selector line is CSS, not a comment")
        self.assertIn("OFF-PALETTE #246802", got, "HTML after a closed comment is still checked")

    def test_a_colour_named_in_prose_is_not_on_the_palette(self):
        """Regression, 2026-10-14: the Continental Works record's prose names #007AFF as a colour
        it REFUSES, and the palette used to take every hex written anywhere in the file, so the
        refused colour passed. Only colour VALUES count: a token's `hex`, a derived `hex`, or a
        string that is nothing but a hex."""
        rec = dict(ASCENT)
        rec["rules"] = ASCENT["rules"] + ["Never the system blue #007AFF, the derived greys, or the old cream #F0ECE5."]
        rec["tokens"] = dict(ASCENT["tokens"], teal={"hex": "#105971", "role": "stripe 1; was #0F5A70 until a week ago"})
        rec["surfaces"] = dict(ASCENT["surfaces"], frapp=dict(ASCENT["surfaces"]["frapp"],
                               derived={"paper": {"hex": "#FBF5E7", "mix": ["cream", "white", 0.42]}}))
        rec["accent"] = "#AABBCC"
        self.write_ascent(rec)
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(kit()))
        site = self.dir / "pal"; site.mkdir()
        (site / "bad.css").write_text(".btn{background:#007AFF}\n.c{color:#F0ECE5}\n.d{color:#0F5A70}\n")
        (site / "ok.css").write_text(".a{color:#105971;background:#fff}\n.b{color:#FBF5E7}\n.e{color:#aabbcc}\n.f{color:#E9A23B}\n")
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["check-kit", str(self.dir), str(site)]), 1)
        got = out.getvalue()
        self.assertIn("OFF-PALETTE #007AFF", got, "a colour the record names in prose to refuse it is refused")
        self.assertIn("OFF-PALETTE #F0ECE5", got)
        self.assertIn("OFF-PALETTE #0F5A70", got, "a superseded value quoted in a token's role is not a token")
        self.assertNotIn("ok.css", got, "token hexes, a derived hex, a bare hex value and white still pass")

    # ---- a surface's own palette (v0.6x): a product surface wears a generated theme, not the house tokens ----
    def _roles_surface(self):
        """A product theme a generator computes (here a roles table), named by the kit as one surface's palette."""
        gen = self.dir / "generators" / "roles" / "out"; gen.mkdir(parents=True)
        (gen / "roles.json").write_text(json.dumps({
            "tokens": {"lantern": "#FFB661"},
            "day": {"pluma": {"css": "#8A4B10", "hex": "#8A4B10", "recipe": {"approved": "#8A4B10"}},
                    "plumaGlow": {"css": "color-mix(in srgb, #8A4B10 40%, #FFB661)", "hex": "#CA8946"},
                    "note": {"hex": "the old rose was #EE0000 until 2026-12-01"}}}))
        site = self.dir / "tools"; site.mkdir()
        (site / "styles.css").write_text(":root{--pluma:#8a4b10;--glow:color-mix(in srgb, #8a4b10 40%, #ffb661)}\n"
                                         ".x{color:#105971}\n.y{border-color:#ee0000}\n")
        return site

    def test_a_surface_palette_is_the_house_tokens_plus_the_theme_the_kit_names_for_it(self):
        """supertools-template#285, 2026-12-08: the Pluma glow's hues moved out of Supertools' hand-written CSS into
        the product roles table its generator computes, and check-kit still called them off-palette, because the only
        palette it knew was the house tokens (`tokensFrom`). A kit now names, per surface, the generated theme that
        surface wears; `--surface` adds it to the palette for that run only."""
        site = self._roles_surface()
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(kit(surfacePalettes={
            "tools": {"from": ["generators/roles/out/roles.json"], "note": "the product theme"}})))
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["check-kit", str(self.dir), str(site)]), 1)
        self.assertIn("OFF-PALETTE #8A4B10", out.getvalue(), "without --surface the palette is the house tokens only")
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["check-kit", str(self.dir), str(site), "--surface", "tools"]), 1)
        got = out.getvalue()
        self.assertNotIn("#8A4B10", got, "a role's hex in the surface's theme is on its palette")
        self.assertNotIn("#FFB661", got, "a token of the surface's theme is on its palette")
        self.assertNotIn("#105971", got, "the house tokens still pass on a surface")
        self.assertIn("OFF-PALETTE #EE0000", got, "a hex inside a sentence of the theme is still not a colour of it")

    def test_an_unknown_surface_is_refused_and_names_the_known_ones(self):
        site = self._roles_surface()
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(kit(surfacePalettes={
            "tools": {"from": ["generators/roles/out/roles.json"]}})))
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["check-kit", str(self.dir), str(site), "--surface", "nope"]), 2)
        self.assertIn("tools", out.getvalue())

    def test_a_surface_palette_must_name_files_that_exist(self):
        self.assertTrue(any("surfacePalettes" in p and "missing.json" in p for p in self.problems(
            kit(surfacePalettes={"tools": {"from": ["generators/missing.json"]}}))))
        self.assertTrue(any("surfacePalettes" in p for p in self.problems(kit(surfacePalettes={"tools": {"from": []}}))))
        self._roles_surface()
        self.assertEqual(self.problems(kit(surfacePalettes={"tools": {"from": ["generators/roles/out/roles.json"]}})), [])

    def _git(self, repo, *a):
        import subprocess
        subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True)

    def test_added_judges_only_what_the_range_adds(self):
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(kit()))
        repo = self.dir / "surface"; repo.mkdir()
        self._git(repo, "init", "-q"); self._git(repo, "config", "user.email", "t@t"); self._git(repo, "config", "user.name", "t")
        (repo / "old.css").write_text(".old{color:#abcdef}\n")
        self._git(repo, "add", "."); self._git(repo, "commit", "-qm", "old debt")
        (repo / "old.css").write_text(".old{color:#abcdef}\n.new{color:#105971}\n")
        (repo / "new.css").write_text(".n{color:#00ff00}\n")
        self._git(repo, "add", "."); self._git(repo, "commit", "-qm", "the push")
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["check-kit", str(self.dir), str(repo), "--added", "HEAD~1..HEAD"]), 1)
        self.assertIn("#00FF00", out.getvalue())
        self.assertNotIn("#ABCDEF", out.getvalue(), "old debt on an untouched line is not this push's")
        (repo / "new.css").write_text(".n{color:#105971}\n")
        self._git(repo, "commit", "-qam", "fixed")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["check-kit", str(self.dir), str(repo), "--added", "HEAD~1..HEAD"]), 0)

    def test_baseline_tolerates_old_findings_and_refuses_new_ones(self):
        import os
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(kit()))
        site = self.dir / "b"; site.mkdir()
        (site / "a.css").write_text(".x{color:#abcdef}\n.y{color:#abcdef}\n")
        here = os.getcwd(); os.chdir(site)
        try:
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(["check-kit", str(self.dir), "a.css", "--write-baseline", "base.json"]), 0)
                self.assertEqual(main(["check-kit", str(self.dir), "a.css", "--baseline", "base.json"]), 0)
            # Lines move: still tolerated. A new colour, or a third copy of an old one: refused.
            (site / "a.css").write_text("/* moved */\n.x{color:#abcdef}\n.y{color:#abcdef}\n.z{color:#00ff00}\n.y{color:#abcdef}\n")
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(["check-kit", str(self.dir), "a.css", "--baseline", "base.json"]), 1)
            self.assertIn("#00FF00", out.getvalue())
            self.assertEqual(out.getvalue().count("#ABCDEF"), 1, "two recorded copies excuse two, not three")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(["check-kit", str(self.dir), "a.css", "--baseline", "missing.json"]), 2)
        finally:
            os.chdir(here)

    def test_added_sees_a_line_added_inside_an_older_rule(self):
        """A detector's match starts on the rule's old first line, so a violation added under it used to pass."""
        k = kit(); k["noGos"][0]["detect"] = [{"pattern": r"\.chosen[^}]*border-left"}]
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(k))
        repo = self.dir / "surface"; repo.mkdir()
        self._git(repo, "init", "-q"); self._git(repo, "config", "user.email", "t@t"); self._git(repo, "config", "user.name", "t")
        (repo / "a.css").write_text(".chosen {\n  margin: 0;\n}\n")
        self._git(repo, "add", "."); self._git(repo, "commit", "-qm", "old")
        (repo / "a.css").write_text(".chosen {\n  margin: 0;\n  border-left: 2px solid;\n}\n")
        self._git(repo, "commit", "-qam", "the push")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["check-kit", str(self.dir), str(repo), "--added", "HEAD~1..HEAD"]), 1)

    # The brand-kit standard (SPEC 13.1, v0.68) and what it says about archived items.
    URL = "https://hypercontext.wiki/standards/brand-kit/v1"

    def archived(self, by="ring-two", **over):
        """A stamped kit whose ring was replaced by ring-two."""
        k = kit(standard=self.URL)
        two = dict(k["pieces"][0], id="ring-two", name="Ring two")
        k["pieces"][0].update(lifecycle="archived", archived={"on": "2026-12-28", "reason": "a new look", "supersededBy": by})
        k["pieces"].append(two)
        k["noGos"][0]["instead"] = "ring-two"
        k.update(over)
        return k

    def test_a_kit_names_the_standard_or_nothing(self):
        self.assertEqual(self.problems(kit(standard=self.URL)), [])
        for bad in ("https://hypercontext.wiki/standards/brand-kit/v2", "", None):
            self.assertTrue(any("standard must be" in p for p in self.problems(kit(standard=bad))), bad)

    def test_an_archived_piece_names_what_replaced_it(self):
        self.assertEqual(self.problems(self.archived()), [])
        self.assertTrue(any("supersededBy" in p for p in self.problems(self.archived(by="the new look"))))
        self.assertTrue(any("supersededBy" in p for p in self.problems(self.archived(by=["ring-two"]))))
        self.assertTrue(any("supersededBy" in p for p in self.problems(self.archived(by="selection-ring"))), "itself")

    def test_a_kit_with_no_standard_may_name_a_replacement_in_prose(self):
        k = self.archived(by="the new look (canon/craft/new.json)"); del k["standard"]
        self.assertEqual(self.problems(k), [])

    def test_a_replacement_may_be_archived_later_but_never_in_a_circle(self):
        k = self.archived()
        k["pieces"].append(dict(k["pieces"][1], id="ring-three"))
        k["pieces"][1].update(lifecycle="archived", archived={"on": "2026-12-29", "reason": "again", "supersededBy": "ring-three"})
        k["noGos"][0]["instead"] = "ring-three"
        self.assertEqual(self.problems(k), [])
        k["pieces"][1]["archived"]["supersededBy"] = "selection-ring"
        self.assertTrue(any("circle" in p for p in self.problems(k)))

    def test_an_archived_block_is_whole(self):
        k = self.archived(); del k["pieces"][0]["archived"]
        self.assertTrue(any("archived" in p for p in self.problems(k)))
        for gone in ("on", "reason"):
            k = self.archived(); del k["pieces"][0]["archived"][gone]
            self.assertTrue(any(f"archived.{gone}" in p for p in self.problems(k)), gone)
        k = self.archived(); del k["pieces"][0]["lifecycle"]
        self.assertTrue(any("lifecycle" in p for p in self.problems(k)), "a block on a live item")
        k = self.archived(); k["pieces"][0]["lifecycle"] = "retired"
        self.assertTrue(any("lifecycle" in p for p in self.problems(k)), "an unknown word silently reads as live")

    def test_a_live_item_never_points_at_an_archived_piece(self):
        k = self.archived(); k["noGos"][0]["instead"] = "selection-ring"
        self.assertTrue(any("archived" in p and "ring-two" in p for p in self.problems(k)))
        k = self.archived(); k["pieces"][1]["drawsFrom"] = ["selection-ring"]
        self.assertTrue(any("archived" in p and "ring-two" in p for p in self.problems(k)))

    def test_an_instead_that_is_not_an_id_is_refused_not_a_crash(self):
        k = kit(); k["noGos"][0]["instead"] = ["selection-ring"]
        self.assertTrue(any("instead" in p for p in self.problems(k)))

    def test_the_list_marks_an_archived_piece_and_its_replacement(self):
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(self.archived()))
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["kit", str(self.dir)]), 0)
        old = next(l for l in out.getvalue().splitlines() if "selection-ring " in l and "piece" in l)
        self.assertIn("ARCHIVED 2026-12-28, use ring-two", old)
        self.assertNotIn("ARCHIVED", next(l for l in out.getvalue().splitlines() if " ring-two " in l and "piece" in l))

    def test_a_wholly_archived_kit_lends_its_colours_to_nobody(self):
        old = {"id": "old-look", "kind": "register-rule", "name": "O", "summary": "s", "tokens": {"plum": {"hex": "#4B1248"}}}
        (self.dir / "canon" / "craft" / "old-look.json").write_text(json.dumps(old))
        gone = {"id": "old-kit", "kind": "kit", "name": "Old", "summary": "s", "tokensFrom": "canon/craft/old-look.json#tokens", "noGos": [],
                "pieces": [{"id": "old-button", "name": "b", "for": "f", "recipe": {"css": "x"}, "lifecycle": "archived",
                            "archived": {"on": "2026-12-28", "reason": "new look"}, "decided": {"by": "A", "on": "2026-10-06", "verbatim": "ok"}}]}
        put = lambda k: (self.dir / "canon" / "craft" / "old-kit.json").write_text(json.dumps(k))
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(kit(surfacePalettes={"old-site": {"from": ["canon/craft/old-look.json"]}})))
        site = self.dir / "s"; site.mkdir(); (site / "a.css").write_text(".x{color:#4b1248}\n")
        run = lambda *a: main(["check-kit", str(self.dir), str(site), *a])
        with redirect_stdout(io.StringIO()):
            put(gone); self.assertEqual(run(), 1)
            self.assertEqual(run("--surface", "old-site"), 0, "a site still on the old look says so")
            gone["pieces"].append(dict(gone["pieces"][0], id="kept")); del gone["pieces"][1]["lifecycle"], gone["pieces"][1]["archived"]
            put(gone); self.assertEqual(run(), 0, "one live piece keeps the kit's colours")
            gone["pieces"] = []; put(gone); self.assertEqual(run(), 0, "a kit that only holds a palette is not archived")

    def test_a_colour_inside_a_css_shorthand_is_a_colour(self):
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(kit()))
        f = self.dir / "s.css"
        def run(css):
            f.write_text(css)
            with redirect_stdout(io.StringIO()): return main(["check-kit", str(self.dir), str(f)])
        self.assertEqual(run(".a{border:1px solid #f00}\n"), 1)
        self.assertEqual(run(".a{\n  box-shadow: 0 2px 4px #ff0000;\n}\n"), 1)
        self.assertEqual(run(".a{border:1px solid #105971}\n"), 0)
        self.assertEqual(run("a:hover #fade{margin:0}\n"), 0, "an id in a selector is not a colour")

    def _added(self, before, after, pattern=r"\.chosen[^}]*border-left"):
        k = kit(); k["noGos"][0]["detect"] = [{"pattern": pattern}]
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(k))
        repo = Path(tempfile.mkdtemp(dir=self.dir))
        self._git(repo, "init", "-q"); self._git(repo, "config", "user.email", "t@t"); self._git(repo, "config", "user.name", "t")
        for text in (before, after):
            (repo / "a.css").write_text(text)
            self._git(repo, "add", "."); self._git(repo, "commit", "-qm", "x")
        with redirect_stdout(io.StringIO()):
            return main(["check-kit", str(self.dir), str(repo), "--added", "HEAD~1..HEAD"])

    def test_added_ignores_a_harmless_line_inside_an_old_violation(self):
        old = ".chosen {\n  border-left: 2px solid;\n}\n"
        self.assertEqual(self._added(old, old.replace("{\n", "{\n  margin: 0;\n")), 0)

    def test_added_sees_a_violation_a_lookahead_finds_past_the_match(self):
        self.assertEqual(self._added(".chosen {\n  margin: 0;\n}\n", ".chosen {\n  margin: 0;\n  border-left: 2px;\n}\n",
                                     r"\.chosen\s*\{(?=[^}]*border-left)"), 1)

    def test_a_waiver_on_the_offending_line_of_a_longer_match_counts(self):
        k = kit(); k["noGos"][0]["detect"] = [{"pattern": r"\.chosen[^}]*border-left"}]
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(k))
        f = self.dir / "a.css"
        f.write_text(".chosen {\n  margin: 0;\n  border-left: 2px solid; /* abu-allow: a table from 2019 */\n}\n")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["check-kit", str(self.dir), str(f)]), 0)

    def test_archiving_the_only_palette_does_not_switch_the_colour_check_off(self):
        k = kit(standard=self.URL)
        for it in k["pieces"] + k["noGos"]:
            it.update(lifecycle="archived", archived={"on": "2026-12-28", "reason": "gone"})
        self.assertEqual(self.problems(k), [])
        f = self.dir / "a.css"; f.write_text(".x{color:#105971}\n")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["check-kit", str(self.dir), str(f)]), 1)

    def test_a_reversed_refusal_of_a_file_may_drop_its_detector(self):
        k = kit(standard=self.URL)
        n = k["noGos"][0]; n["refuses"] = "the old mark.svg"; del n["detect"]
        self.assertTrue(any("detect" in p for p in self.problems(k)))
        n.update(lifecycle="archived", archived={"on": "2026-12-28", "reason": "allowed again"})
        self.assertEqual(self.problems(k), [])

    def test_a_chain_that_ends_archived_recommends_nothing(self):
        k = self.archived()
        k["pieces"][1].update(lifecycle="archived", archived={"on": "2026-12-29", "reason": "again"})
        k["noGos"][0].update(lifecycle="archived", archived={"on": "2026-12-29", "reason": "again"})
        self.assertEqual(self.problems(k), [])
        f = self.dir / "a.css"; f.write_text(READER_CSS)
        with redirect_stdout(io.StringIO()) as out:
            main(["kit", str(self.dir)]); main(["check-kit", str(self.dir), str(f)])
        self.assertNotIn("use ring-two", out.getvalue())
        self.assertNotIn("use Ring two", out.getvalue())
        self.assertIn("nothing replaces it", out.getvalue())

    def test_a_malformed_kit_is_reported_not_a_crash(self):
        self.assertTrue(any("noGos" in p for p in self.problems(kit(noGos=1))))
        k = kit(); k["pieces"][0].update(lifecycle="archived", archived="2026-12-28")
        self.assertTrue(any("archived" in p for p in self.problems(k)))
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["kit", str(self.dir)]), 0)

    def test_a_selector_or_a_string_is_not_a_colour(self):
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(kit()))
        for name, css, want in (("a.css", "a:hover #fade,\n.b { margin: 0; }\n", 0),
                                ("b.css", '.a { content: "Order #1234"; }\n', 0),
                                ("c.sass", "a:hover #fade\n  margin: 0\n", 0),
                                ("d.css", ".a {\n  box-shadow:\n    0 0 1px #ff0000,\n    0 0 2px #105971;\n}\n", 1)):
            f = self.dir / name; f.write_text(css)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(["check-kit", str(self.dir), str(f)]), want, name)

    def test_added_outside_git_cannot_judge(self):
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(kit()))
        loose = Path(tempfile.mkdtemp(prefix="abu-loose-"))
        (loose / "a.css").write_text(".a{color:#00ff00}\n")
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["check-kit", str(self.dir), str(loose), "--added", "HEAD~1..HEAD"]), 2)
        self.assertIn("not inside a git repository", out.getvalue())
        shutil.rmtree(loose, ignore_errors=True)

    def test_kit_verb_lists(self):
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(kit()))
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["kit", str(self.dir)]), 0)
        self.assertIn("piece  selection-ring", out.getvalue())
        self.assertIn("no-go  edge-stripe-on-selection", out.getvalue())

    # ---- waivers (v1.45): a reasoned `abu-allow:` lets one line through, and is counted ----
    # Earned 2026-10-14: an iMessage simulator on continentalworks.ai must keep the real iOS blue,
    # which the brand refuses as a BRAND colour. Gary: "people should be able to skip the
    # warnings ... and then be able to quickly file a bug".
    def _check(self, *extra, files):
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(kit()))
        site = self.dir / "w"; site.mkdir(exist_ok=True)
        for name, text in files.items():
            (site / name).write_text(text)
        with redirect_stdout(io.StringIO()) as out:
            code = main(["check-kit", str(self.dir), str(site), *extra])
        return code, out.getvalue()

    def test_a_reasoned_waiver_on_the_line_lets_it_through_and_is_counted(self):
        code, got = self._check(files={"sim.css": ".bubble{background:#007AFF} /* abu-allow: iOS Messages mockup */\n"})
        self.assertEqual(code, 0, got)
        self.assertIn("clean, 1 waived", got, "a skip is never silent")

    def test_a_waiver_on_the_line_above_covers_the_next_line_only(self):
        code, got = self._check(files={"sim.tsx": "// abu-allow: iOS Messages mockup\nconst blue = '#007AFF';\nconst also = '#123456';\n"})
        self.assertEqual(code, 1)
        self.assertIn("OFF-PALETTE #123456", got)
        self.assertNotIn("#007AFF", got)
        self.assertIn("1 waived", got)

    def test_a_waiver_with_no_reason_waives_nothing_and_says_why(self):
        code, got = self._check(files={"sim.css": ".bubble{background:#007AFF} /* abu-allow: */\n"})
        self.assertEqual(code, 1)
        self.assertIn("OFF-PALETTE #007AFF", got)
        self.assertIn("abu-allow needs a reason", got)

    def test_every_refusal_says_how_to_skip_it_or_report_it(self):
        code, got = self._check(files={"bad.css": ".x{color:#123456}\n"})
        self.assertEqual(code, 1)
        self.assertIn("abu-allow: <why>", got)
        self.assertIn("abu report", got)

    def test_a_waived_line_never_enters_a_baseline(self):
        import os
        (self.dir / "canon" / "craft" / "brand-kit.json").write_text(json.dumps(kit()))
        site = self.dir / "wb"; site.mkdir()
        (site / "a.css").write_text(".x{color:#007AFF} /* abu-allow: mockup */\n.y{color:#abcdef}\n")
        here = os.getcwd(); os.chdir(site)
        try:
            with redirect_stdout(io.StringIO()):
                main(["check-kit", str(self.dir), "a.css", "--write-baseline", "base.json"])
            rows = json.loads((site / "base.json").read_text())["findings"]
        finally:
            os.chdir(here)
        self.assertEqual([r["value"] for r in rows], ["#ABCDEF"])

    def test_check_kit_report_carries_the_findings_and_the_rule(self):
        from urllib.parse import urlparse, parse_qs
        code, got = self._check("--report", files={"reader.css": READER_CSS, "bad.css": ".x{color:#123456}\n"})
        self.assertEqual(code, 1)
        url = [l for l in got.split("\n") if l.startswith("https://github.com/")][0]
        q = parse_qs(urlparse(url).query)
        body = q["body"][0]
        self.assertTrue(urlparse(url).path.endswith("/issues/new"))
        self.assertIn("check-kit", q["title"][0])
        for want in ("edge-stripe-on-selection", "it reads as a tab, not a choice", "I really don't like it",
                     "The selection ring", "reader.css:1", "OFF-PALETTE #123456", "bad.css:1",
                     "What I expected", "ABU version", "Python", "check-kit"):
            self.assertIn(want, body, f"the issue must carry {want!r}")


if __name__ == "__main__":
    unittest.main()
