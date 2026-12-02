#!/usr/bin/env python3
"""Render a comparison set that isolates ONE variable, and stage every roll.

The whole point is that the ONLY thing differing between outputs is the axis under
study, so the operator's eye has nothing else to explain a difference by.

  python3 explore.py --subject-file subject.txt --variants variants.txt \
      --out-dir ~/scratch/explore-material --style-pack <path> \
      [--ref <path> ...] [--ref-first] [--size 1024x1024] [--quality high] [--concurrency 3]

variants.txt: one variant per line, "id: text". Blank lines and # comments ignored.
Each render = subject + variant text. Nothing else changes between rolls.
"""
import argparse, concurrent.futures as cf, json, os, pathlib, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parents[2].parent
GEN = pathlib.Path(__file__).resolve().parents[2] / "on-brand-image" / "scripts" / "generate.py"


def find_universe(explicit=None, entities=(), cwd=None):
    """The universe this fan-out renders in, or None. Issue #69.

    Until 2026-12-02 explore knew a universe only through `--entity`, so a set with no entity
    rendered outside every universe's register: a universe whose register was not yet blessed
    got four renders anyway, and its register sentence had to be pasted into the subject file.

    Order: `--universe` (refuses if it holds no universe.json), then the first `--entity`'s
    universe, then the nearest universe.json at or above the working directory. An entity or
    working directory that is not a universe on disk is not an error; it simply names none.
    """
    if explicit:
        u = pathlib.Path(os.path.expanduser(explicit)).resolve()
        if not (u / "universe.json").exists():
            sys.exit(f"[explore] --universe {explicit}: no universe.json there")
        return u
    for e in entities or ():
        u = pathlib.Path(os.path.expanduser(e.split(":", 1)[0]))
        if (u / "universe.json").exists():
            return u.resolve()
    here = pathlib.Path(cwd or os.getcwd()).resolve()
    for c in [here, *here.parents]:
        if (c / "universe.json").exists():
            return c
    return None


def universe_register(uroot):
    """`identity.register` as a render passes it, through the engine's ONE reader.

    Returns `(register, None)` or `(None, why)`. The register-not-locked refusal is the same
    one compose-spread and cover give, because they all read `agenticstory.register`.
    """
    eng = str(ROOT / "engine")
    if eng not in sys.path:
        sys.path.insert(0, eng)
    from agenticstory.register import render_register, RegisterError, pack_dir
    try:
        uni = json.loads((uroot / "universe.json").read_text())
    except (OSError, ValueError) as e:
        return None, f"{uroot / 'universe.json'} is not readable JSON ({e})"
    try:
        reg = render_register(uroot, uni)
    except RegisterError as e:
        return None, str(e)
    if reg.get("pack"):
        reg["packDir"] = str((uroot / pack_dir(reg["pack"])).resolve())
    return reg, None


def register_args(uroot, reg, has_style_pack):
    """`(extra generate.py args, extra prompt text)` that put the register on a roll.

    A register sourced from a Style Pack is passed AS that pack, so the adapter applies its
    style line, its rejected poles and its anchor first, exactly as on-brand-image does. An
    inline register passes its anchor as the first ref and its name and rejected poles as
    words. A caller's own `--style-pack` is the look for this set and wins: the register is
    then not added on top of it.
    """
    if has_style_pack:
        return [], ""
    if reg.get("packDir"):
        return ["--style-pack", reg["packDir"]], ""
    args = ["--ref", str((uroot / reg["anchor"]).resolve())]
    words = []
    if reg.get("name"):
        words.append(str(reg["name"]).strip())
    poles = [str(x) for x in (reg.get("rejectedPoles") or []) if x]
    if poles:
        words.append("Do NOT render it in any of these styles: " + ", ".join(poles) + ".")
    return args, " ".join(w for w in words if w)


def key_problem(model):
    """None when the provider's key can be found, else the message saying where to put it.

    Checked ONCE before the fan-out (issue #69): the first run started four renders that all
    failed, each only saying the key was missing. Reads through the providers' shared reader,
    so the credentials file counts, and never prints the value.
    """
    shared = str(ROOT / "providers" / "_shared")
    if shared not in sys.path:
        sys.path.insert(0, shared)
    from credentials import missing_message, resolve_key
    name = "GEMINI_API_KEY" if (model or "").startswith("nano") else "OPENAI_API_KEY"
    value, _source = resolve_key(name)
    return None if value else missing_message(name)

def parse_variants(path):
    out = []
    for raw in pathlib.Path(path).read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            sys.exit(f"variant line missing 'id: text' -> {raw!r}")
        vid, text = line.split(":", 1)
        vid = vid.strip()
        if not vid or not text.strip():
            sys.exit(f"variant line missing id or text -> {raw!r}")
        out.append((vid, text.strip()))
    if not out:
        sys.exit("no variants found")
    ids = [v for v, _ in out]
    if len(set(ids)) != len(ids):
        sys.exit("duplicate variant ids")
    return out

def failure_reason(log):
    """The line of a failed roll's log that says WHY, or None.

    A roll's output goes to `<id>.log`, so a failure used to print `FAIL <id>` and nothing
    else. On 2026-10-15 (issue #61) the reason was a missing OPENAI_API_KEY, stated plainly
    in the log and invisible at the point anyone was looking. Prefer a line that reads as an
    error; otherwise the last non-empty line, which is where a provider says it gave up.
    """
    try:
        lines = [l.strip() for l in pathlib.Path(log).read_text(errors="replace").splitlines()
                 if l.strip()]
    except OSError:
        return None
    for l in lines:
        if l.lower().startswith("error"):
            return l[:300]
    return lines[-1][:300] if lines else None

def sheet_commands(cs, out, made, at_size=(), background=None):
    """`[(sheet path, argv)]` for the sheets a fan-out gets.

    The ordinary labelled CONTACT-SHEET.png whenever there is more than one roll to compare,
    and AT-SIZE-SHEET.png whenever `--at-size` was asked for (one roll at its real size is
    already worth looking at). `--background` reaches both.
    """
    out = pathlib.Path(out)
    rolls = [str(out / f"{v}.png") for v in made]
    bg = ["--background", background] if background else []
    cmds = []
    if len(made) > 1:
        cmds.append((out / "CONTACT-SHEET.png",
                     ["python3", str(cs), *rolls, "--out", str(out / "CONTACT-SHEET.png"),
                      "--cols", str(min(len(made), 3)), "--label", *bg]))
    if at_size and made:
        sizes = []
        for x in at_size:
            sizes += ["--at-size", x]
        cmds.append((out / "AT-SIZE-SHEET.png",
                     ["python3", str(cs), *rolls, "--out", str(out / "AT-SIZE-SHEET.png"),
                      *sizes, "--label", *bg]))
    return cmds

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--subject-file", required=True, help="the INVARIANT half of the prompt")
    p.add_argument("--variants", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--style-pack")
    p.add_argument("--ref", action="append", default=[])
    p.add_argument("--ref-first", action="store_true")
    # A comparison set of a CANON entity (what should she wear at the gym, which chair
    # suits him) needs the entity's locked identity plates on every roll, or the six
    # variants come back as six different people and the axis under study is lost in
    # the noise. Until 2026-09-06 the only way to do that here was to hand-pick plates
    # and pass them as --ref, which every caller did differently. Forward the entity to
    # the adapter, which already resolves sheets, alt-looks and invariants from canon.
    p.add_argument("--entity", action="append", default=[],
                   help="UNIVERSE:ID[@LOOK], repeatable. Passes the entity's locked identity "
                        "plates and canon on every roll, resolved by the provider adapter.")
    p.add_argument("--entity-required-only", action="store_true",
                   help="pass only each entity's requiredForRender sheets (fewer references)")
    p.add_argument("--no-wardrobe", action="store_true",
                   help="skip the adapter's automatic wardrobe resolution from --entity; use "
                        "when the axis under study IS the wardrobe")
    p.add_argument("--use", default=None, metavar="ID",
                   help="the use these rolls are for; required by a style pack with a typed "
                        "scope (SPEC v0.62) and passed to every roll")
    p.add_argument("--size", default="1024x1024")
    # NO DEFAULT. Omitted, the model is resolved by the provider adapter, which owns it.
    # This flag did not exist until 2026-09-12, and its absence is how a day of exploration
    # silently ran on a superseded model: on-brand-image's wrapper carried a stale default and
    # there was no way for a caller to say otherwise.
    p.add_argument("--model", default=None,
                   help="Override the model. Omit to use the provider adapter's own default.")
    p.add_argument("--quality", default="high")
    p.add_argument("--concurrency", type=int, default=3)
    # AT THE SIZE THE SURFACE SHOWS IT (issue #59). An avatar used at 64 px on paper cannot
    # be judged from a 690 px cell on white; this adds AT-SIZE-SHEET.png beside the ordinary
    # sheet, drawn by contact_sheet.py --at-size, so nobody hand-rolls the comparison again.
    p.add_argument("--at-size", action="append", default=[], metavar="PX[,PX]",
                   help="also build AT-SIZE-SHEET.png with every roll at these sizes "
                        "(longest edge, e.g. 64,240), the way the surface will show them")
    p.add_argument("--background", default=None, metavar="#RRGGBB",
                   help="the surface's ground colour for both sheets, e.g. '#FBF5E7'")
    # THE UNIVERSE'S REGISTER (issue #69). A set made inside a universe carries its register,
    # and a universe whose register is not locked refuses, the same as every other render.
    p.add_argument("--universe", default=None, metavar="PATH",
                   help="the universe to render in; its identity.register is applied to every "
                        "roll. Default: the --entity's universe, else the nearest universe.json "
                        "at or above the working directory")
    p.add_argument("--no-register", action="store_true",
                   help="render without the universe's register, e.g. when the set is FOR "
                        "deciding the register.")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args()

    if not GEN.exists():
        sys.exit(f"provider adapter not found at {GEN}")
    subject = pathlib.Path(a.subject_file).read_text().strip()
    variants = parse_variants(a.variants)

    uroot = find_universe(a.universe, a.entity)
    reg_args, reg_words = [], ""
    if uroot and not a.no_register:
        reg, why = universe_register(uroot)
        if why:
            sys.exit(f"[explore] refused before any render: {uroot.name}'s register is not "
                     f"locked.\n  {why}\n  Lock the register first, or pass --no-register if "
                     f"this set is for deciding it.")
        reg_args, reg_words = register_args(uroot, reg, bool(a.style_pack))
        print(f"[explore] universe {uroot.name}: register applied to every roll"
              + (" (your --style-pack is the look)" if a.style_pack else ""))
    elif uroot:
        print(f"[explore] universe {uroot.name}: --no-register, rendering outside its register")

    if not a.dry_run:
        problem = key_problem(a.model)
        if problem:
            sys.exit(f"[explore] refused before any render.\n{problem}")

    out = pathlib.Path(os.path.expanduser(a.out_dir)); out.mkdir(parents=True, exist_ok=True)

    jobs = []
    for vid, text in variants:
        ptxt = out / f"{vid}.prompt.txt"
        ptxt.write_text(" ".join(x for x in (subject, text, reg_words) if x) + "\n")
        cmd = ["python3", str(GEN), "--out", str(out / f"{vid}.png"),
               "--prompt-file", str(ptxt), "--size", a.size, "--quality", a.quality, "--no-open"]
        if a.model: cmd += ["--model", a.model]
        cmd += reg_args
        if a.style_pack: cmd += ["--style-pack", os.path.expanduser(a.style_pack)]
        if a.use: cmd += ["--use", a.use]
        for r in a.ref: cmd += ["--ref", os.path.expanduser(r)]
        if a.ref_first: cmd.append("--ref-first")
        for e in a.entity: cmd += ["--entity", os.path.expanduser(e)]
        if a.entity_required_only: cmd.append("--entity-required-only")
        if a.no_wardrobe: cmd.append("--no-wardrobe")
        jobs.append((vid, cmd))

    print(f"[explore] {len(jobs)} variants -> {out}")
    if a.dry_run:
        for vid, cmd in jobs: print(f"  {vid}: {' '.join(cmd)}")
        print("[explore] dry run, nothing generated")
        return

    def run(job):
        vid, cmd = job
        log = out / f"{vid}.log"
        with open(log, "w") as fh:
            rc = subprocess.call(cmd, stdout=fh, stderr=subprocess.STDOUT)
        return vid, rc

    failed = []
    with cf.ThreadPoolExecutor(max_workers=max(1, a.concurrency)) as ex:
        for vid, rc in ex.map(run, jobs):
            ok = rc == 0 and (out / f"{vid}.png").exists()
            print(f"  {'ok  ' if ok else 'FAIL'} {vid}")
            if not ok:
                failed.append(vid)
                why = failure_reason(out / f"{vid}.log")
                if why:
                    print(f"       {why}")

    print(f"\n[explore] staged in {out}")
    print("[explore] every roll is KEPT. A render is not reproducible; never delete a candidate.")

    # A CONTACT SHEET, ALWAYS, WHENEVER THERE IS MORE THAN ONE ROLL TO COMPARE.
    #
    # A fan-out exists to be chosen between, and comparing it means seeing the variants TOGETHER
    # with their ids attached. Handing them over one at a time makes the operator hold the
    # differences in their head and gives them no way to name a pick except by describing it.
    #
    # It is emitted here rather than left to the caller because a step that depends on an agent
    # remembering is a step that happens most of the time, and the whole point of a fan-out is
    # the comparison. Gary, 2026-09-12: "Moving forward show me contact sheets when there are
    # multiple images to review so I have images ids".
    #
    # Labelled on purpose: the cells carry the variant ids, so a pick is one word rather than a
    # description of a picture.
    made = [vid for vid, _ in jobs if (out / f"{vid}.png").exists()]
    cs = pathlib.Path(__file__).resolve().parents[2] / "render-readback" / "scripts" / "contact_sheet.py"
    cmds = sheet_commands(cs, out, made, a.at_size, a.background)
    if cmds and not cs.exists():
        print(f"[explore] no contact sheet: {cs} not found")
    elif cmds:
        for sheet, cmd in cmds:
            rc = subprocess.call(cmd)
            # A failed sheet never fails the run: the rolls are the deliverable and they exist.
            print(f"[explore] contact sheet: {sheet}" if rc == 0 and sheet.exists()
                  else f"[explore] {sheet.name} FAILED to build; the rolls are unaffected")

    # THE NEXT MOVES, PRINTED WHERE THE WORK ENDS.
    #
    # A fan-out finishes and the operator is holding four possible verbs and no way to see them.
    # Gary, 2026-09-12, after a twelve-hour session: "I keep wondering what the next possible
    # actions are / This should feel more like a game idk". The framework already knew the answer
    # via grade.py's issues; it had no moment at which to say it. This is that moment.
    #
    # It is best-effort and never fails the run: the rolls are the deliverable, cost money and are
    # not reproducible, and a board is a courtesy on top of them.
    na = pathlib.Path(__file__).resolve().parents[2] / "abu" / "scripts" / "next_actions.py"
    uni = str(uroot) if uroot else None
    if na.exists() and uni:
        subprocess.call(["python3", str(na), os.path.expanduser(uni), "--after", "explore"])

    if failed:
        print(f"[explore] {len(failed)} failed, see <id>.log: {', '.join(failed)}")
        sys.exit(1)

if __name__ == "__main__":
    main()
