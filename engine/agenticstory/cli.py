"""
Agentic Brand Universe CLI.

  abu validate <universe>            # structural validation of all canon + stories
  abu list <universe>                # entities + stories
  abu list-craft <universe>          # craft-canon records (spine/genre/register-rule/kit)
  abu kit <universe> [--json]        # the brand's pieces and no-gos (SPEC §13.1)
  abu check-entity <universe> <id>    # hold one character, place or object to its standard
  abu check-pack <pack>               # hold one Style Pack to its standard (no universe needed)
  abu check-kit <universe> <path>... # refuse a surface whose source uses a no-go
  abu check-share <site>            # refuse a page that would not unfurl as itself (no universe needed)
  abu lines <universe> [--json]      # the brand's golden lines (SPEC §13.2)
  abu line-add <universe> --id I --name N --for F --text T --audience a,b   # a candidate, or golden with --by/--verbatim
  abu line-bless <universe> <id> --by B --verbatim V                        # a person's yes makes a candidate golden
  abu line-reword <universe> <id> --text T --by B --verbatim V              # new words; the old wording is kept
  abu line-retire <universe> <id> --by B --verbatim V --instead ID          # or --note "why nothing replaces it"
  abu sounds <universe> [--json]     # the brand's saved sounds and the works that used them (SPEC §13.3)
  abu sound-find <universe> <role|id|name> [--tone T] [--pack P]            # reuse first: the saved file, or "nothing saved"
  abu sound-add <universe> --id I --name N --role R --for F --tone T --volume V --file F --recipe R
  abu sound-usage <universe> --text T --by B --verbatim V                   # approve guidance for the whole palette
  abu sound-bless <universe> <id> --by B --verbatim V                       # a person's yes makes a candidate golden
  abu sound-adjust <universe> <id> --volume V --by B --verbatim V           # or --tone, --role, --for, --not-for
  abu sound-retire <universe> <id> --by B --verbatim V --instead ID         # or --note; the file stays
  abu sound-use <universe> <id> --work W                                    # record that a work used it
  abu crossovers <universe> <entity> # crossover relations for an entity
  abu assert-story <universe> <id>   # THE pre-render gate for a whole story
  abu assert-spread <universe> --characters a,b [--location X]
  abu lock-level <universe> <entity>  # advisory reference-completeness report
  abu build-canon <universe> [--check|--adopt]  # regenerate CANON.md from per-record files
  abu build-docs [--root R] [--check]  # regenerate THIS repo's derived docs (README, REFERENCE)
  abu add-entity <universe> <kind> <eid> [--name N] [--origin S] [--photo path ...]
                 [--state NAME ...]        (visual-metaphor: one per argued state)
                                               # scaffold a schema-valid entity stub
  abu archive <universe> <eid> --reason R [--superseded-by ID]
                                               # retire an entity from NEW casting
  abu unarchive <universe> <eid>      # put a retired entity back in service
  abu archived <universe> [--story ID] # what is retired, and who still casts it
  abu publicize-recipes FILE... [--check] [--root PREFIX=LABEL]  # no home/temp path in a PUBLISHED recipe

Exit code is non-zero when validation/assertion finds problems, so gen scripts
and CI can gate on it.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .store import CanonStore
from . import canonfile, refs, scaffold, SPEC_VERSION, SPEC_WIKI


def _print_problems(title: str, problems: list[str]) -> int:
    if problems:
        print(f"{title}: {len(problems)} problem(s):")
        for p in problems:
            print(f"  - {p}")
        return 1
    print(f"{title}: OK")
    return 0


def _write_record(root: Path, path: Path, rec: dict, kept) -> bool:
    """Write a lines or sounds record, or print why it was refused. False means the file is as it was."""
    from .lines import LineError, write
    try:
        problems = write(root, path, rec, kept)
    except LineError as e:  # the bytes never landed; the file is as it was
        print(f"REFUSED: nothing was written: {e}"); return False
    except Exception as e:  # write() has already restored the previous bytes
        print(f"REFUSED: nothing was written, because the universe would not load: {type(e).__name__}: {e}")
        return False
    if problems:
        print("REFUSED: nothing was written, because the record would not validate:")
        for p in problems:
            print(f"  {p}")
        return False
    return True


def _sound_writer(args) -> int:
    """sound-add / sound-bless / sound-adjust / sound-retire / sound-use / sound-usage (SPEC §13.3)."""
    from . import lines as _lines, sounds as _sounds
    root = Path(args.universe).resolve()
    if not (root / "universe.json").is_file():
        print(f"REFUSED: no universe.json in {root}"); return 1
    created: list[Path] = []
    landed = False
    try:
        path, rec = _lines.select(root, args.record, getattr(args, "approver", None), _sounds.SOUNDS)
        if args.cmd == "sound-use":
            if rec is None:
                raise _lines.LineError("this universe has no sounds record; save the first sound with `abu sound-add`")
            changed, said = _sounds.use(root, rec, args.sound_id, args.work)
            if changed and not _write_record(root, path, rec, _sounds.SOUNDS):
                return 1
            print(said)
            return 0
        decided = _lines.yes(args.by, args.verbatim, args.on)
        if args.cmd == "sound-add":
            made = _sounds.made(args.prompt, args.setting, args.source, args.recipe)
            if rec is None:
                rec = _sounds.new_record(args.approver, id=path.stem)
            sound = _sounds.add(root, rec, id=args.id, name=args.name, role=args.role, tone=args.tone,
                                volume=args.volume, src=Path(args.file), made=made, decided=decided,
                                purpose=getattr(args, "for"), not_for=args.notFor, created=created)
            said = f"saved {sound['status']} sound '{sound['id']}' as {sound['file']}"
        elif rec is None:
            raise _lines.LineError("this universe has no sounds record; save the first sound with `abu sound-add`")
        elif args.cmd == "sound-usage":
            _sounds.set_usage(rec, args.text, decided)
            said = f"saved palette usage approved by {decided['by']}"
        elif args.cmd == "sound-bless":
            if not _lines._str(_lines.find(rec, args.sound_id, _sounds.SOUNDS).get("for")):
                raise _lines.LineError("say when to play this sound first with sound-adjust --for")
            sound = _lines.bless(rec, args.sound_id, decided, _sounds.SOUNDS)
            said = f"sound '{sound['id']}' is golden, by {decided['by']}"
        elif args.cmd == "sound-adjust":
            sound = _sounds.adjust(rec, args.sound_id, {k: getattr(args, k) for k in _sounds.ADJUSTABLE}, decided)
            said = f"adjusted sound {sound['id']!r}\n{_sound_row(sound)}"
        else:
            sound = _lines.retire(rec, args.sound_id, decided, instead=args.instead, note=args.note, k=_sounds.SOUNDS)
            said = f"sound '{sound['id']}' retired; instead: {sound.get('instead') or sound.get('insteadNote')}"
        landed = _write_record(root, path, rec, _sounds.SOUNDS)
        if not landed:
            return 1
        print(f"{said}  ({path.relative_to(root)})")
        return 0
    except (_lines.LineError, OSError) as e:
        print(f"REFUSED: {e}"); return 1
    finally:
        if not landed:
            for path in reversed(created):
                path.unlink(missing_ok=True)


def _sound_reader(args, store: CanonStore) -> int:
    """sounds / sound-find (SPEC §13.3)."""
    from .lines import LineError
    from .sounds import listing, lookup, usages
    root = store.dir
    if args.cmd == "sounds":
        got = [s for s in listing(root, store.craft) if not args.status or s.get("status") == args.status]
        if args.json:
            print(json.dumps(got, indent=2))
        elif not any(c.kind == "sounds" for c in store.craft.values()):
            print("no sounds: this universe records no sounds (SPEC §13.3)")
        else:
            for rule in usages(store.craft):
                print(f"usage: {rule.get('text')}")
            for s in got:
                print(_sound_row(s))
                if s["usedIn"]:
                    print(f"             used in: {', '.join(map(str, s['usedIn']))}")
        return 0
    try:
        got = lookup(root, store.craft, args.query, args.tone, args.pack)
    except LineError as e:
        print(f"REFUSED: {e}", file=sys.stdout if not args.json else sys.stderr); return 1
    code = 0 if got["found"] else 2 if len(got["matches"]) > 1 else 1
    if args.json:
        print(json.dumps(got, indent=2)); return code
    if got["found"]:
        print(got["found"]["path"])
    usage = got["usage"]
    if usage:
        for rule in usage if isinstance(usage, list) else [usage]:
            print(f"usage: {rule.get('text')}")
    if got["found"]:
        print(_sound_row(got["found"]))
    elif code == 2:
        print(f"{len(got['matches'])} sounds fit '{args.query}'; say which by id, --tone or --pack:")
        for s in got["matches"]:
            print(_sound_row(s))
    else:
        print(f"nothing saved for '{args.query}'. Check `abu kit <universe> --json` before making a sound.")
    if got["note"]:
        print(f"note: {got['note']}")
    return code


def _sound_row(s: dict) -> str:
    row = (f"  {str(s.get('status')):10} {str(s.get('id')):30} {str(s.get('role')):12} {str(s.get('tone')):14} "
           f"volume {s.get('volume')}  {s.get('file')}")
    for field in ("for", "notFor"):
        if field in s:
            row += f"\n             {field}: {s[field]}"
    return row


def build_parser() -> argparse.ArgumentParser:
    """The CLI surface, as data.

    Extracted from `main` so it can be introspected without being run. `docsfile`
    walks these subparsers to emit the CLI reference, which is why every verb
    carries a `help=`: a verb with no help renders as a blank row in the docs,
    and a blank row is how an undocumented verb hides in plain sight.
    """
    ap = argparse.ArgumentParser(prog="abu")
    sub = ap.add_subparsers(dest="cmd", required=True)
    va = sub.add_parser("validate", help="typecheck a universe against the spec schema")
    va.add_argument("universe")
    li = sub.add_parser("list", help="list every entity in a universe")
    li.add_argument("universe")
    lc = sub.add_parser("list-craft", help="list a universe's craft-canon records")
    lc.add_argument("universe")
    kt = sub.add_parser("kit", help="list the brand's pieces and no-gos (SPEC §13.1 kit records)")
    kt.add_argument("universe"); kt.add_argument("--json", action="store_true")
    ck = sub.add_parser("check-kit", help="refuse a surface whose source files use a no-go the kit can detect")
    ck.add_argument("universe"); ck.add_argument("paths", nargs="+", help="files or directories to scan")
    ck.add_argument("--json", action="store_true")
    ck.add_argument("--added", metavar="RANGE", help="judge only lines this git range adds (e.g. origin/main..HEAD)")
    ck.add_argument("--no-palette", action="store_true", help="skip the off-palette colour check")
    ck.add_argument("--surface", metavar="NAME", help="also allow the colours of the generated theme a kit's surfacePalettes names for this surface (e.g. a product's roles table)")
    ck.add_argument("--baseline", metavar="FILE", help="tolerate the findings recorded in FILE (paths relative to the cwd); refuse anything new")
    ck.add_argument("--write-baseline", metavar="FILE", help="record every current finding in FILE and exit 0")
    ck.add_argument("--report", action="store_true", help="when something is refused, print a pre-filled GitHub issue carrying the findings and the rules they broke")
    cs = sub.add_parser("check-share", help="refuse a page with no share card of its own, or wearing another page's card (any site, no universe)")
    cs.add_argument("site", help="the site's root (a git checkout)")
    cs.add_argument("--added", metavar="RANGE", help="judge only pages this git range adds (e.g. origin/main..HEAD)")
    cs.add_argument("--json", action="store_true")
    cp = sub.add_parser("check-pack", help="hold one Style Pack to the style pack standard (any folder, no universe)")
    cp.add_argument("pack", help="the pack's folder, or its pack.json")
    cp.add_argument("--json", action="store_true")
    ce = sub.add_parser("check-entity", help="hold one character, place or object to the canon entity standard")
    ce.add_argument("universe"); ce.add_argument("eid", metavar="id")
    ce.add_argument("--json", action="store_true")
    rp = sub.add_parser("report", help="file what ABU got wrong: prints (or --open opens) a pre-filled GitHub issue; nothing is sent until you press submit")
    rp.add_argument("what", help="what happened, in a sentence")
    rp.add_argument("--expected", default="", help="what it should have done, and why")
    rp.add_argument("--command", default="", help="the command you ran, or what you asked the agent")
    rp.add_argument("--skill", default="", help="the ABU skill involved, e.g. abu:shoot-references")
    rp.add_argument("--details", default="", help="anything else: output, the file it was about")
    rp.add_argument("--title", default="", help="issue title (default: the first line of WHAT)")
    rp.add_argument("--open", action="store_true", help="open the issue page in the browser")
    ln = sub.add_parser("lines", help="list the brand's golden lines (SPEC §13.2 lines records)")
    ln.add_argument("universe"); ln.add_argument("--json", action="store_true")
    ln.add_argument("--status", choices=["candidate", "golden", "retired"])
    def _line_parser(name, help_, with_id=True, yes_required=True, kind="lines", yes=True):
        p = sub.add_parser(name, help=help_)
        p.add_argument("universe")
        if with_id:
            p.add_argument(f"{kind[:-1]}_id", metavar="id")
        if yes:
            p.add_argument("--by", required=yes_required, help="the person whose yes this is (one of the record's approvers)")
            p.add_argument("--verbatim", required=yes_required, help="their words")
            p.add_argument("--on", help="the date of the yes, YYYY-MM-DD (default: today)")
        p.add_argument("--record", default=None, help=f"which EXISTING {kind} record to change, when the universe has more than one "
                            f"(a verb creates only the first, at canon/craft/brand-{kind}.json)")
        return p
    la = _line_parser("line-add", "add a golden line: a candidate, or golden when it arrives with --by and --verbatim",
                      with_id=False, yes_required=False)
    la.add_argument("--id", required=True); la.add_argument("--name", required=True)
    la.add_argument("--for", dest="purpose", required=True, help="what the line is for, in one sentence")
    la.add_argument("--text", required=True)
    la.add_argument("--audience", required=True, help="comma-separated: public, client, team, cofounder")
    la.add_argument("--approver", action="append", default=[],
                    help="only when the universe has no lines record yet: who can make a line golden (repeatable). "
                         "Refused once a record exists")
    _line_parser("line-bless", "a person's yes makes a candidate line golden")
    lw = _line_parser("line-reword", "give a line new words; a golden line keeps its old wording and goes up a version",
                      yes_required=False)
    lw.add_argument("--text", required=True)
    for _p in (lw,):
        _p.add_argument("--search-root", action="append", metavar="DIR",
                        help="where to look for an earlier wording (repeatable; default: the universe's parent folder)")
    lr = _line_parser("line-retire", "retire a line, naming the line to say instead")
    lr.add_argument("--instead", help="the id of the line to use instead (golden, or retired with an instead of its own)")
    lr.add_argument("--note", help="why nothing replaces it, when there is no --instead")
    lr.add_argument("--search-root", action="append", metavar="DIR",
                    help="where to look for an earlier wording (repeatable; default: the universe's parent folder)")
    sn = sub.add_parser("sounds", help="list palette guidance, saved sounds and the works that used them (SPEC §13.3)")
    sn.add_argument("universe"); sn.add_argument("--json", action="store_true")
    sn.add_argument("--status", choices=["candidate", "golden", "retired"])
    sf = sub.add_parser("sound-find", help="find a file and when to play it by role, id or name (exit 1 for none, 2 for several)")
    sf.add_argument("universe"); sf.add_argument("query", help="a role (intro, outro, transition, check, error, celebration, or the brand's own), a sound's id, or its name")
    sf.add_argument("--tone", help="only sounds with this tone tag")
    sf.add_argument("--pack", help="ask this Style Pack (id or universe-relative path) which sound it names for the role first")
    sf.add_argument("--json", action="store_true")
    sa = _line_parser("sound-add", "save a sound, when to play it and its recipe, prompt with settings or source",
                      with_id=False, yes_required=False, kind="sounds")
    sa.add_argument("--id", required=True); sa.add_argument("--name", required=True)
    sa.add_argument("--role", required=True, help="intro, outro, transition, check, error, celebration, or the brand's own")
    sa.add_argument("--tone", required=True, help="one tag: warm, professional, comedic, ...")
    sa.add_argument("--volume", required=True, type=float, help="default volume under narration, above 0 and up to 1 (1 is the file's own level)")
    sa.add_argument("--file", required=True, help="the audio file; its bytes are copied into reference/sounds/")
    sa.add_argument("--recipe", help="the recipe for these exact bytes, with inputs inside the universe")
    sa.add_argument("--prompt", help="the prompt that made it")
    sa.add_argument("--setting", action="append", default=[], metavar="KEY=VALUE", help="a setting that made it: model, seconds, ... (repeatable)")
    sa.add_argument("--source", help="where it came from, for a sound that was not generated")
    sa.add_argument("--approver", action="append", default=[],
                    help="only when the universe has no sounds record yet: who can make a sound golden (repeatable). "
                         "Refused once a record exists")
    _line_parser("sound-bless", "a person's yes makes a candidate sound golden", kind="sounds")
    sj = _line_parser("sound-adjust", "change when to use a sound, its volume, tone or role. A golden sound keeps what it was",
                      yes_required=False, kind="sounds")
    sj.add_argument("--volume", type=float); sj.add_argument("--tone"); sj.add_argument("--role")
    for parser in (sa, sj):
        parser.add_argument("--for", required=parser is sa, metavar="TEXT", help="when to play this sound")
        parser.add_argument("--not-for", dest="notFor", metavar="TEXT", help="when to leave this sound out; on sound-adjust, '' removes it")
    usage = _line_parser("sound-usage", "approve how to use the whole palette, including when to stay silent",
                         with_id=False, kind="sounds")
    usage.add_argument("--text", required=True, help="how to use sounds across the work")
    sr = _line_parser("sound-retire", "retire a sound, naming the sound to use instead; its file stays", kind="sounds")
    sr.add_argument("--instead", help="the id of the sound to use instead (golden, or retired with an instead of its own)")
    sr.add_argument("--note", help="why nothing replaces it, when there is no --instead")
    su = _line_parser("sound-use", "record that a work used a sound", kind="sounds", yes=False)
    su.add_argument("--work", required=True, help="a work in this universe by id (written to its work.json), or <repo>:<path> for one elsewhere")
    c = sub.add_parser("crossovers", help="list the crossovers an entity appears in")
    c.add_argument("universe"); c.add_argument("entity")
    rel = sub.add_parser("relations", help="list an entity's typed relations")
    rel.add_argument("universe"); rel.add_argument("entity")
    a = sub.add_parser("assert-story", help="the pre-render gate: refuse a story whose cast lacks real art on disk")
    a.add_argument("universe"); a.add_argument("story")
    sp = sub.add_parser("assert-spread", help="the pre-render gate for ONE spread's cast and location")
    sp.add_argument("universe")
    sp.add_argument("--characters", default=""); sp.add_argument("--location", default="")
    ll = sub.add_parser("lock-level", help="report how locked an entity is (which matrix slots are filled)")
    ll.add_argument("universe"); ll.add_argument("entity")
    wd = sub.add_parser("wardrobe",
                        help="resolve what named characters are WEARING: which lookbooks apply, "
                             "their aesthetic, variety rules, negatives and gate")
    wd.add_argument("universe")
    wd.add_argument("entities", nargs="*", help="entity ids appearing in the render")
    wd.add_argument("--context", default="",
                    help="comma-separated scene tags (children, elders, meal, feet-visible, "
                         "cold-weather, work, worship) that pull in context-triggered lookbooks")
    wd.add_argument("--lookbook", action="append", default=[],
                    help="name an extra lookbook explicitly; repeatable")
    wd.add_argument("--json", action="store_true")
    ar = sub.add_parser("archive", help="retire an entity from NEW casting (history keeps rendering)")
    ar.add_argument("universe"); ar.add_argument("eid")
    ar.add_argument("--reason", required=True,
                    help="why it is being retired; an archive with no recorded reason is unauditable")
    ar.add_argument("--superseded-by", default=None,
                    help="the entity an author should cast instead")
    ar.add_argument("--on", default=None, help="ISO date; defaults to today")
    ua = sub.add_parser("unarchive", help="put a retired entity back in service")
    ua.add_argument("universe"); ua.add_argument("eid")
    pr = sub.add_parser("publicize-recipes",
                        help="rewrite home/temp paths in PUBLISHED .recipe.json files (SPEC 3.2.1)")
    pr.add_argument("files", nargs="+", help=".recipe.json files a public site serves")
    pr.add_argument("--root", action="append", default=[], metavar="PREFIX=LABEL",
                    help="name the repo for a path prefix that no longer resolves (repeatable)")
    pr.add_argument("--check", action="store_true",
                    help="change nothing; exit 1 if any file still carries a private path")
    ad = sub.add_parser("archived", help="list retired entities, or who still casts them")
    ad.add_argument("universe"); ad.add_argument("--story", default=None)
    ls2 = sub.add_parser("lock-shot", help="lock a generated reference shot into an entity")
    ls2.add_argument("universe"); ls2.add_argument("eid"); ls2.add_argument("shot"); ls2.add_argument("path")
    ls2.add_argument("--look", default=None,
                     help="lock this shot into structured.altLooks[LOOK].sheets instead of the "
                          "default matrix, for an alt-look or declared-future era plate. Never "
                          "touches requiredForRender, which is the DEFAULT look's gate")
    ls2.add_argument("--recipe", default=None,
                     help="path to the recipe JSON that produced this shot; freezes provenance "
                          "at approval as <path>.recipe.json so a divergence check can run later")
    ms = sub.add_parser("massing", help="render a setting's blueprint as a code-built 3D massing sheet "
                                        "from a declarative spec (deterministic, no model, no cost)")
    ms.add_argument("spec", help="path to the massing spec JSON (solids + cameras + notes)")
    ms.add_argument("--out", required=True, help="output PNG path (the entity's contract.blueprint)")
    ms.add_argument("--universe", default=None, help="universe path, recorded in the provenance recipe")
    ms.add_argument("--entity", default=None, help="entity id, recorded in the provenance recipe")
    ms.add_argument("--no-recipe", action="store_true", help="skip writing <out>.recipe.json")

    msc = sub.add_parser("massing-scaffold",
                         help="write a STARTER massing spec for a rectangular room (shell + "
                              "opposed cameras + notes stub) to edit, so authoring a blueprint "
                              "does not start from a blank file")
    msc.add_argument("title", help="the room's name, e.g. \"Hagin's sickroom\"")
    msc.add_argument("--size", required=True, metavar="WxDxH",
                     help="room size as width x depth x height, e.g. 3.6x3.6x2.4. "
                          "Z is up and the origin is the near-left floor corner.")
    msc.add_argument("--out", required=True, help="output massing spec JSON path")
    msc.add_argument("--cameras", default="c1-master,c2-reverse",
                     help="comma-separated camera ids. A fragment of master/reverse/left/right "
                          "picks that preset placement (default: c1-master,c2-reverse). Two "
                          "OPPOSED cameras by default, because handedness is a property of the "
                          "camera and one camera cannot state it.")
    msc.add_argument("--eye-height", type=float, default=1.55)
    msc.add_argument("--force", action="store_true", help="overwrite an existing spec")

    el = sub.add_parser("elevation", help="render an OBJECT's blueprint as a code-built 2D elevation sheet "
                                         "from a declarative spec (deterministic, no model, no cost)")
    el.add_argument("spec", help="path to the elevation spec JSON (parts + scale + laws)")
    el.add_argument("--out", required=True, help="output PNG path (the entity's contract.blueprint)")
    el.add_argument("--universe", default=None, help="universe path, recorded in the provenance recipe")
    el.add_argument("--entity", default=None, help="entity id, recorded in the provenance recipe")
    el.add_argument("--no-recipe", action="store_true", help="skip writing <out>.recipe.json")

    ae = sub.add_parser("add-entity", help="scaffold a schema-valid entity stub with reference-matrix slots")
    ae.add_argument("universe"); ae.add_argument("kind"); ae.add_argument("eid")
    ae.add_argument("--name", default=""); ae.add_argument("--origin", default=None)
    ae.add_argument("--photo", action="append", default=None, help="a photo-stack path (repeatable)")
    ae.add_argument("--state", action="append", default=None, metavar="NAME",
                    help="visual-metaphor ONLY, repeatable: one state the object is argued "
                         "across (SPEC 12 = a locked master plus state plates). Emits "
                         "contract.states, the matching structured.sheets keys, and one "
                         "render pose per state so a spread can select it by name.")
    al = sub.add_parser("add-look", help="author an alt-look (an era, a wardrobe state) on an "
                                         "entity, with a face source it cannot render without")
    al.add_argument("universe"); al.add_argument("eid"); al.add_argument("key")
    al.add_argument("--era", default=None, metavar="FROM-TO",
                    help="validFor window, e.g. 1998-2001, 1998- or -2001")
    al.add_argument("--chain-from", dest="chain_from", default=None, metavar="LOOK",
                    help="build this look's face off a SIBLING look's face-neutral plate "
                         "(shoot that look first; the chain refuses until it exists)")
    al.add_argument("--anchor-photo", dest="anchor_photo", default=None)
    al.add_argument("--photo", action="append", default=None,
                    help="a photograph of this era (repeatable); REPLACES the base stack")
    al.add_argument("--keep-sheets", dest="keep_sheets", action="append", default=None)
    al.add_argument("--keep-photos", dest="keep_photos", action="store_true")
    al.add_argument("--supersedes", action="append", default=None,
                    help="a base invariant this look retires, by exact string (repeatable)")
    al.add_argument("--drop-sheets", dest="drop_sheets", action="append", default=None)
    bc = sub.add_parser("build-canon", help="regenerate CANON.md from canon/properties + canon/crossovers")
    bc.add_argument("universe")
    bc.add_argument("--check", action="store_true", help="fail if stale or if any crossover number is duplicated")
    bc.add_argument("--adopt", action="store_true", help="create records for hand-appended rows with no backing record")
    bp = sub.add_parser("backfill-provenance",
                        help="record provenance for art that predates the adapter, without "
                             "regenerating it (never invokes a model)")
    bp.add_argument("universe")
    bp.add_argument("--apply", action="store_true",
                    help="write the recipes; without this it reports the plan and changes nothing")
    bp.add_argument("--entity",
                    help="scope the sweep to one entity's reference/<id>/ subtree, so a "
                         "one-character backfill is a reviewable diff instead of a "
                         "whole-universe rewrite (backfill-prompts already had this)")
    ia = sub.add_parser("import-asset",
                        help="bring an asset made OUTSIDE this universe INTO it, writing its "
                             "provenance chain as a side effect of the copy")
    ia.add_argument("universe")
    ia.add_argument("dest", nargs="?", default=None,
                    help="universe-relative destination path for a single import")
    ia.add_argument("--from", dest="src", default=None, help="the source file to import")
    ia.add_argument("--manifest", default=None,
                    help="import a BATCH from an import manifest (see docs); refuses the "
                         "whole batch before copying anything")
    ia.add_argument("--dest-dir", default=None,
                    help="universe-relative directory every manifest item lands in")
    ia.add_argument("--prompts", default=None,
                    help="JSON map of source-path (or stem) -> the prompt that generated it, "
                         "folded into each item's recipe as sourcePrompt")
    ia.add_argument("--provenance", default="derived", choices=("derived", "source"),
                    help="derived = a stated transform of a known asset (default); "
                         "source = an original input such as a photograph")
    ia.add_argument("--from-repo", default=None, help="the repo the source lives in")
    ia.add_argument("--from-path", default=None, help="the source's path inside that repo")
    ia.add_argument("--from-sha", default=None, help="sha256 (or 16-char prefix) of the source")
    ia.add_argument("--crop", default=None, help="crop box applied to the source: x0,y0,x1,y1")
    ia.add_argument("--source-generator", default=None, help="what generated the SOURCE")
    ia.add_argument("--source-prompt", default=None, help="the prompt that generated the SOURCE")
    ia.add_argument("--source-prompt-file", default=None, help="read --source-prompt from a file")
    ia.add_argument("--blessed-by", default=None, help="who approved this asset, and when")
    ia.add_argument("--note", default=None, help="override the recipe's default note")
    ia.add_argument("--force", action="store_true", help="overwrite an existing destination")
    ia.add_argument("--dry-run", action="store_true", help="report the plan; copy nothing")
    bpr = sub.add_parser("backfill-prompts",
                         help="recover a scaffolded prompts.md from the recipes beside it, so "
                              "a matrix shot outside the framework still records its prompts")
    bpr.add_argument("universe")
    bpr.add_argument("--apply", action="store_true",
                     help="write the prompts.md files; without this it reports the plan and changes nothing")
    bpr.add_argument("--entity", action="append", default=None,
                     help="scope to one entity id (repeatable); default is the whole universe")
    bd = sub.add_parser("build-docs", help="regenerate the framework's own derived docs (README + docs/REFERENCE.md)")
    bd.add_argument("--root", default=None,
                    help="framework repo root (default: inferred from this module's location)")
    bd.add_argument("--check", action="store_true",
                    help="fail if any generated block is stale, instead of rewriting it")
    ld = sub.add_parser("land", help="merge a finished work branch home, or queue it if that is not safe yet")
    ld.add_argument("repo", help="any git repo (a universe, a platform repo, anything)")
    ld.add_argument("--branch", default=None, help="the work branch (default: the current branch of --repo)")
    ld.add_argument("--onto", default=None, help="target branch (default: main, else master)")
    ld.add_argument("--keep-branch", action="store_true", help="do not delete the work branch after landing")
    ld.add_argument("--keep-worktree", action="store_true", help="do not remove the work branch's worktree after landing")
    ld.add_argument("--drain-only", action="store_true", help="only retry previously queued merges, land nothing new")
    ld.add_argument("--no-drain", action="store_true", help="skip draining the queue first")
    ld.add_argument("--dry-run", action="store_true", help="report what would happen and change nothing")
    ld.add_argument("--prune-stale", action="store_true",
                    help="also remove worktrees whose branch is already fully merged into the target")
    ini = sub.add_parser("init", help="scaffold a new universe (conforms to spec v" + SPEC_VERSION + ")")
    ini.add_argument("universe", help="target directory for the new universe")
    ini.add_argument("--name", required=True, help="universe name (slug)")
    ini.add_argument("--asset-root", default=".", help="where entity asset paths resolve (default: the universe dir)")
    ini.add_argument("--example", action="store_true", help="also scaffold a worked example (character/setting/story/relation)")
    ini.add_argument("--force", action="store_true", help="overwrite an existing universe.json")
    sd = sub.add_parser("seed", help="write a brand direction into a scaffolded universe "
                                     "(palette, type, mark, brief, surfaces)")
    sd.add_argument("universe")
    sd.add_argument("--from", dest="direction", required=True, help="direction.json")
    sd.add_argument("--brief", required=True, help="brand brief markdown")
    sd.add_argument("--mark", required=True, help="the mark, as an SVG file")
    sd.add_argument("--board", default=None, help="brand board PNG, becomes the register anchor")
    return ap


def main(argv: list[str] | None = None) -> int:
    # Canon words are not ASCII (a café, a dash). Under a C locale printing one raised a
    # traceback after the work was done (#57), so the CLI writes UTF-8, replacing what cannot go.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass  # a test's StringIO, or a stream that cannot change
    ap = build_parser()
    args = ap.parse_args(argv)
    # check-pack needs no universe either: a pack is portable.
    if args.cmd == "check-pack":
        from .pack import describe as describe_pack, load as load_pack
        try:
            got = describe_pack(*load_pack(args.pack))
        except ValueError as e:
            print(json.dumps({"error": str(e)}, indent=2) if args.json else f"check-pack: {e}")
            return 2
        if args.json:
            print(json.dumps(got, indent=2))
            return 1 if got["problems"] else 0
        for p in got["problems"]:
            print(p)
        yes = sum(1 for s in got["refs"].values() if s == "blessed")
        print(f"{yes} of {len(got['refs'])} pictures approved by a named person.")
        for n in got["notes"]:
            print(f"note: {n}")
        print(f"check-pack: {len(got['problems'])} to fix" if got["problems"] else "check-pack: clean")
        return 1 if got["problems"] else 0
    # check-entity reads its one file, so a broken neighbour does not stop it.
    if args.cmd == "check-entity":
        from .entity_standard import describe as describe_entity
        try:
            got = describe_entity(args.universe, args.eid)
        except ValueError as e:
            print(json.dumps({"error": str(e)}, indent=2) if args.json else f"check-entity: {e}")
            return 2
        if args.json:
            print(json.dumps(got, indent=2))
            return 1 if got["problems"] else 0
        for p in got["problems"]:
            print(p)
        print(f"{got['pictures']} picture(s), {got['withRecipe']} with a recipe. Status: {got['status']}.")
        for n in got["notes"]:
            print(f"note: {n}")
        print(f"check-entity: {len(got['problems'])} to fix" if got["problems"] else "check-entity: clean")
        return 1 if got["problems"] else 0
    # check-share needs no universe: it is a check on any site.
    if args.cmd == "check-share":
        from .share import check_share, describe
        try:
            hits, why = check_share(args.site, added=args.added)
        except RuntimeError as e:
            print(f"check-share: {e}")
            return 2
        if args.json:
            print(json.dumps({"findings": hits, "waiver": why}, indent=2))
            return 1 if hits else 0
        for h in hits:
            print(describe(h))
        if why:
            print(f"check-share: waived in the commit: {why}")
        elif hits:
            print(f"check-share: {len(hits)} page(s) would not unfurl as themselves")
            print("  Give each its own share card (a card of its own, never another page's). Deliberate? Add `Share-Waiver: <why>` to a commit in the range.")
        else:
            print("check-share: every page judged has a card of its own. Whether the card SHOWS the page is still a look.")
        return 1 if hits else 0

    if args.cmd == "report":
        from .report import body, issue_url
        url = issue_url(args.title or args.what.strip().split("\n")[0],
                        body(args.what, args.expected, args.command, args.skill, args.details))
        print("Open this to file it. Nothing is sent until you press submit, so read it first:")
        print(url)
        if args.open:
            import webbrowser
            webbrowser.open(url)
        return 0

    if args.cmd == "massing-scaffold":
        from . import massing as _massing
        try:
            w, d, h = (float(x) for x in str(args.size).lower().split("x"))
        except ValueError:
            print(f"massing-scaffold: --size must be WxDxH, got {args.size!r}", file=sys.stderr)
            return 2
        outp = Path(args.out)
        if outp.exists() and not args.force:
            print(f"massing-scaffold: {args.out} exists (pass --force to overwrite). "
                  f"A scaffold that silently overwrote an authored spec would lose the "
                  f"furniture, which is the only part a human wrote.", file=sys.stderr)
            return 2
        spec = _massing.scaffold_room(
            args.title, w, d, h,
            cameras=[c.strip() for c in args.cameras.split(",") if c.strip()],
            eye_height=args.eye_height)
        outp.parent.mkdir(parents=True, exist_ok=True)
        outp.write_text(json.dumps(spec, indent=2) + "\n")
        print(f"wrote {args.out}: an empty {w} x {d} x {h} shell with "
              f"{len(spec['cameras'])} camera(s).")
        print("  Next: add the furniture as boxes (agenticstory.massing.box / quad), answer the")
        print("  TODO notes, then render it: abu massing " + args.out + " --out <blueprint>.png")
        return 0

    # massing does not load a store: it draws a blueprint from a standalone spec file
    # and never reads canon, so it stays usable before a universe exists.
    if args.cmd == "massing":
        from . import massing as _massing
        from . import SPEC_VERSION as _SV
        spec = json.load(open(args.spec))
        out = _massing.render_sheet(spec, args.out)
        print(f"wrote {out}")
        if not args.no_recipe:
            rec = _massing.write_recipe(out, args.spec, universe=args.universe,
                                        spec_version=_SV, entity=args.entity)
            print(f"wrote {rec}")
        return 0

    # elevation is massing's 2D sibling: an OBJECT is argued flat and head-on, not from a
    # camera, so it declares parts in the object's own units instead of solids and cameras.
    # Like massing it reads no canon and stays usable before a universe exists.
    if args.cmd == "elevation":
        from . import elevation as _elev
        from . import SPEC_VERSION as _SV
        spec = json.load(open(args.spec))
        out = _elev.render_sheet(spec, args.out)
        print(f"wrote {out}")
        if not args.no_recipe:
            rec = _elev.write_recipe(out, args.spec, universe=args.universe,
                                     spec_version=_SV, entity=args.entity)
            print(f"wrote {rec}")
        return 0

    # init does not load a store (the universe does not exist yet)
    if args.cmd == "seed":
        from . import direction as _dir, seed as _seed
        d = _dir.load_direction(args.direction)
        errs = _dir.validate_direction(d)
        if errs:
            print("seed: invalid direction:"); [print(f"  - {e}") for e in errs]; return 1
        try:
            written = _seed.seed_universe(
                args.universe, d, brief_md=Path(args.brief).read_text(),
                board_png=args.board, mark_svg=Path(args.mark).read_text())
        except (OSError, ValueError, FileNotFoundError) as e:
            print(f"seed: {e}"); return 1
        print(f"seed [{d['name']}]: wrote {len(written)} file(s)")
        for p in written:
            print(f"  + {p}")
        return 0
    if args.cmd == "init":
        try:
            written = scaffold.scaffold_universe(
                args.universe, name=args.name, asset_root=args.asset_root,
                example=args.example, force=args.force)
        except (FileExistsError, ValueError) as e:
            print(f"init: {e}"); return 1
        print(f"init [{args.name}]: scaffolded {len(written)} file(s), conforms to spec v{SPEC_VERSION} ({SPEC_WIKI})")
        for p in written:
            print(f"  + {p}")
        # confirm the scaffold is structurally valid out of the box
        problems = CanonStore(args.universe).validate_canon()
        print("next: `validate` →", "OK" if not problems else f"{len(problems)} problem(s): {problems}")
        print("      then `assert-story <id>` before rendering (it refuses until real assets exist).")
        return 0 if not problems else 1

    if args.cmd == "import-asset":
        from pathlib import Path as _P
        from . import importing
        u = _P(args.universe)
        try:
            if args.manifest:
                r = importing.import_manifest(
                    u, _P(args.manifest), spec_version=SPEC_VERSION,
                    dest=args.dest_dir, prompts=_P(args.prompts) if args.prompts else None,
                    force=args.force, dry_run=args.dry_run)
                if args.dry_run:
                    print(f"import-asset [{u.name}]: would import {r['planned']} asset(s)")
                    for it in r["items"]:
                        print(f"  {it['to']}  <- {it['from']}  [{it['provenance']}"
                              f"{', +sourcePrompt' if it['hasPrompt'] else ''}]")
                    print("  (dry run; nothing copied)")
                    return 0
                print(f"import-asset [{u.name}]: imported {r['written']}/{r['planned']} asset(s), "
                      f"{r['withSourcePrompt']} carrying the source prompt")
                for a in r["items"]:
                    print(f"  {a}")
                return 0
            if not (args.src and args.dest):
                print("import-asset: need `--from <src> <dest>` or `--manifest <file>`")
                return 2
            crop = None
            if args.crop:
                crop = [int(x) for x in args.crop.replace(" ", "").split(",")]
            prompt = args.source_prompt
            if args.source_prompt_file:
                prompt = _P(args.source_prompt_file).read_text().strip()
            df = {k: v for k, v in (("repo", args.from_repo), ("path", args.from_path),
                                    ("sha256", args.from_sha),
                                    ("generator", args.source_generator)) if v}
            if args.dry_run:
                print(f"import-asset [{u.name}]: would import {args.src} -> {args.dest} "
                      f"[{args.provenance}] (dry run; nothing copied)")
                return 0
            rec = importing.import_one(
                u, _P(args.src), args.dest, spec_version=SPEC_VERSION, force=args.force,
                provenance=args.provenance, derived_from=df or None,
                transform={"crop": crop} if crop else None, prompt=prompt,
                blessed_by=args.blessed_by, note=args.note, default_repo=args.from_repo)
            print(f"import-asset [{u.name}]: {args.dest}")
            print(f"  provenance -> {_P(rec['asset']).name}.recipe.json [{rec['provenance']}]")
            return 0
        except importing.ImportRefusal as e:
            print(f"import-asset REFUSED: {e}")
            return 1

    if args.cmd == "backfill-provenance":
        from pathlib import Path as _P
        from . import provenance
        u = _P(args.universe)
        ent = getattr(args, "entity", None)
        r = (provenance.apply if args.apply else provenance.plan)(u, SPEC_VERSION, ent)
        scope = f" [{ent} only]" if ent else ""
        print(f"backfill-provenance [{u.name}]{scope}: "
              f"{r['already_have_recipe']}/{r['total_images']} "
              f"already had a recipe; {r['to_backfill']} to backfill")
        for kind, n in sorted(r["by_kind"].items(), key=lambda kv: -kv[1]):
            print(f"  {n:5} {kind}")
        if r["rerunnable_for_true_recipe"]:
            print(f"  note: {r['rerunnable_for_true_recipe']} are code-built; re-run "
                  f"`abu massing`/`elevation` from their specs for a TRUE recipe, free.")
        if args.apply:
            print(f"  wrote {r['written']} recipe file(s)")
        else:
            print("  (plan only; pass --apply to write)")
        print("  NOTE: no image was regenerated. Locked goldens are never re-rendered "
              "to repair metadata.")
        return 0

    if args.cmd == "backfill-prompts":
        from pathlib import Path as _P
        from . import promptsfile
        u = _P(args.universe)
        r = promptsfile.run(u, apply=args.apply, only=args.entity)
        verb = "filled" if args.apply else "would fill"
        print(f"backfill-prompts [{u.name}]: {verb} {r['filled']} shot prompt(s) from recipes, "
              f"{r['appended']} of them into slots the scaffold never had; "
              f"{r['still_todo']} shot(s) have no recipe and stay TODO (never shot).")
        if r["scaffolded"]:
            sv = "scaffolded" if args.apply else "would scaffold"
            print(f"  {sv} a prompts.md for {len(r['scaffolded'])} entity(ies) that had none "
                  f"(pre-scaffolder canon; shoot-references had nothing to read): "
                  f"{', '.join(r['scaffolded'][:12])}"
                  + (f" (+{len(r['scaffolded']) - 12} more)" if len(r["scaffolded"]) > 12 else ""))
        for f in r["files"]:
            if not (f["filled"] or f["appended"]):
                continue
            rel = _P(f["path"]).parent.name
            got = ", ".join(s for s, _ in f["filled"]) or "-"
            line = f"  {rel}: {len(f['filled'])} from recipe ({got})"
            if f["appended"]:
                line += f"; APPENDED {', '.join(s for s, _ in f['appended'])} (slot missing)"
            if f["still_todo"]:
                line += f"; {len(f['still_todo'])} unshot"
            print(line)
        if not args.apply:
            print("  (plan only; pass --apply to write)")
        print("  An authored body is never overwritten, so a re-run is a no-op.")
        return 0

    if args.cmd == "build-docs":
        from pathlib import Path as _P
        from . import docsfile
        droot = _P(args.root) if args.root else docsfile.repo_root()
        if args.check:
            return _print_problems("build-docs --check", docsfile.check(droot))
        changed = docsfile.build(droot)
        if not changed:
            print("build-docs: already current")
        else:
            print(f"build-docs: regenerated {len(changed)} file(s)")
            for c in changed:
                print(f"  ~ {c}")
        return _print_problems("build-docs", [p for p in docsfile.check(droot)
                                              if "stale" not in p and "missing" not in p])

    if args.cmd == "build-canon":
        from pathlib import Path as _P
        uroot = _P(args.universe)
        if args.adopt:
            made = canonfile.adopt(uroot)
            print(f"build-canon: adopted {len(made)} orphan row(s)")
            for m in made:
                print(f"  + {m}")
        problems = canonfile.check(uroot)
        if args.check:
            return _print_problems("build-canon --check", problems)
        dupes = [p for p in problems if p.startswith("duplicate")]
        if dupes:
            return _print_problems("build-canon", dupes)
        (uroot / "CANON.md").write_text(canonfile.build(uroot))
        props = len(canonfile.load_properties(uroot))
        xs = len(canonfile.load_crossovers(uroot))
        print(f"build-canon: CANON.md regenerated from {props} property + {xs} crossover record(s)")
        return 0

    if args.cmd == "land":
        from . import land as landing
        repo = Path(args.repo)
        results: list[landing.Result] = []
        if not args.no_drain:
            results += landing.drain(repo, dry_run=args.dry_run)
        if not args.drain_only:
            branch = args.branch or landing.current_branch(repo)
            if not branch:
                print("land: --repo is on a detached HEAD and no --branch was given")
                return 2
            onto = args.onto or landing.default_target(repo)
            already = any(r.branch == branch and r.onto == onto for r in results)
            if not already:
                results.append(landing.land(
                    repo, branch, args.onto,
                    delete_branch=not args.keep_branch,
                    remove_worktree=not args.keep_worktree,
                    dry_run=args.dry_run,
                ))
        if not results:
            print("land: nothing to do (queue empty)")
        for r in results:
            print(f"[{r.outcome}] {r.branch} -> {r.onto}: {r.detail}")
            for c in r.cleaned:
                print(f"         {c}")
        if args.prune_stale:
            pruned = landing.prune_stale(repo, dry_run=args.dry_run)
            if pruned:
                print(f"\npruned {len(pruned)} finished worktree(s):")
                for line in pruned:
                    print(f"  {line}")
        else:
            stale = landing.stale_worktrees(repo)
            if stale:
                print(f"\n{len(stale)} worktree(s) hold branches already merged into the target "
                      f"and can be removed (--prune-stale):")
                for w in stale:
                    print(f"  - {w.path}  [{w.branch}]")
        # Only a conflict or a hard error is a failure. A QUEUED merge is a
        # success: the work is safe and a later run finishes it, which is the
        # entire point of the queue.
        return 1 if any(r.outcome in ("conflict", "error") for r in results) else 0

    if args.cmd in ("line-add", "line-bless", "line-reword", "line-retire"):
        from . import lines as _lines
        # Built here, before the shared CanonStore load below, so a broken record file is a
        # REFUSED from the writer rather than a traceback from the store; other verbs are unchanged.
        root = Path(args.universe).resolve()
        if not (root / "universe.json").is_file():
            print(f"REFUSED: no universe.json in {root}"); return 1
        old_wordings: list[str] = []
        try:
            decided = _lines.yes(args.by, args.verbatim, args.on)
            # ONE place decides which record a verb changes: the universe's own, never a second.
            path, rec = _lines.select(root, args.record, getattr(args, "approver", None))
            if args.cmd == "line-add":
                if rec is None:
                    rec = _lines.new_record(args.approver, id=path.stem)
                line = _lines.add(rec, id=args.id, name=args.name, purpose=args.purpose, text=args.text,
                                  audiences=[a.strip() for a in args.audience.split(",") if a.strip()], decided=decided)
                said = f"added {line['status']} line '{line['id']}'"
            else:
                if rec is None:
                    raise _lines.LineError("this universe has no lines record; add the first line with `abu line-add`")
                if args.cmd == "line-bless":
                    line = _lines.bless(rec, args.line_id, decided)
                    said = f"line '{line['id']}' is golden, by {decided['by']}"
                elif args.cmd == "line-reword":
                    was = _lines.find(rec, args.line_id).get("version")
                    line = _lines.reword(rec, args.line_id, args.text, decided)
                    old_wordings = [h["text"] for h in line.get("history", []) if isinstance(h, dict) and h.get("text")]
                    said = (f"line '{line['id']}' reworded, v{was} -> v{line['version']}" if line["version"] != was
                            else f"candidate line '{line['id']}' reworded")
                else:
                    old_wordings = [_lines.find(rec, args.line_id).get("text")]
                    line = _lines.retire(rec, args.line_id, decided, instead=args.instead, note=args.note)
                    old_wordings += [h["text"] for h in line.get("history", []) if isinstance(h, dict) and h.get("text")]
                    said = f"line '{line['id']}' retired; instead: {line.get('instead') or line.get('insteadNote')}"
        except _lines.LineError as e:
            print(f"REFUSED: {e}"); return 1
        if not _write_record(root, path, rec, _lines.LINES):
            return 1
        print(f"{said}  ({path.relative_to(root)})")
        if args.cmd in ("line-reword", "line-retire"):
            old = [w for w in dict.fromkeys(old_wordings) if w]
            if not old:
                print(f"line '{line['id']}' had no earlier approved wording, so there is nothing to search for")
            else:
                roots = [Path(r) for r in (args.search_root or [root.parent])]
                print(f"searching {', '.join(str(r) for r in roots)} for {len(old)} earlier wording(s)", flush=True)
                # The record itself holds every earlier wording in its history: not a stale copy.
                hits = [h for h in _lines.find_wordings(roots, old) if Path(h[0]).resolve() != path.resolve()]
                for hp, hn, hw in hits:
                    shown = " ".join(hw.split())[:60]
                    print(f'still says an earlier wording: {hp}:{hn}  "{shown}"')
                if not hits:
                    print("nothing else carries an earlier wording")
        return 0
    if args.cmd in ("sound-add", "sound-bless", "sound-adjust", "sound-retire", "sound-use", "sound-usage"):
        return _sound_writer(args)
    if args.cmd == "publicize-recipes":
        from .public_paths import publicize_file
        roots = dict(r.split("=", 1) for r in args.root)
        dirty = 0
        for f in args.files:
            n = publicize_file(Path(f), roots, write=not args.check)
            if n:
                dirty += 1
                print(f"{'would rewrite' if args.check else 'rewrote'} {n:>4} string(s)  {f}")
        print(f"{dirty} of {len(args.files)} recipe(s) {'carry' if args.check else 'had'} private paths")
        return 1 if (args.check and dirty) else 0
    if args.cmd == "validate" and (Path(args.universe) / "universe.json").is_file():
        from .universe_standard import read_manifest
        try:
            read_manifest(Path(args.universe) / "universe.json")
        except ValueError as e:
            return _print_problems(f"validate [{Path(args.universe).name}]", [str(e)])
    store = CanonStore(args.universe)

    if args.cmd == "validate":
        return _print_problems(f"validate [{store.manifest.get('name', store.dir.name)}]",
                               store.validate_canon())
    if args.cmd == "list":
        print(f"universe: {store.manifest.get('name')}  (assetRoot={store.asset_root})")
        print("entities:")
        for e in store.entities.values():
            tags = [e.kind]
            if e.real_person:
                tags.append("REAL:" + (e.real_person.get("approval", {}).get("state", "?")))
            if e.kind in ("setting", "visual-metaphor"):
                tags.append("locked" if e.is_locked_setting() else "UNLOCKED")
            # Lifecycle is the FIRST thing a reader needs and was the one thing this
            # listing hid: an archived entity printed identically to an active one, so
            # `list` invited a casting decision it had already been retired from.
            if e.is_archived:
                sup = e.superseded_by
                tags.append("ARCHIVED" + (f" -> {sup}" if sup else ""))
            print(f"  {e.id:24s} [{', '.join(tags)}]")
        print("stories:")
        for s in store.stories.values():
            print(f"  {s.id:24s} spine={s.raw.get('spine')} features={len(s.features)} beats={len(s.beats)}")
        return 0
    if args.cmd == "lines":
        # A reader of a record a person may have edited by hand: it prints what is there and
        # never raises on a wrong type. `validate` is what says the record is wrong.
        from .lines import lines_of, names, records
        recs = records(store.craft)
        keep = lambda l: isinstance(l, dict) and (not args.status or l.get("status") == args.status)
        # Two files with one id: this can only list the one the store kept, so it says which.
        # On stderr for --json, whose stdout is the lines and nothing else.
        shown = {r.get("id") for r in recs}
        kept = {cid: again for cid, _, again in store.craft_collisions}  # the last file wins
        for cid, first, again in store.craft_collisions:
            if cid in shown:
                print(f"NOTE: craft id '{cid}' is declared by both {first} and {again}; this listing shows "
                      f"{kept[cid]}, and `abu validate` refuses the universe until one is removed",
                      file=sys.stderr if args.json else sys.stdout)
        if args.json:
            print(json.dumps([l for r in recs for l in lines_of(r) if keep(l)], indent=2))
            return 0
        if not recs:
            print("no lines: this universe records no golden lines (SPEC §13.2)"); return 0
        for r in recs:
            print(f"lines {r.get('id')}: {r.get('name', '')}  approvers: {', '.join(names(r.get('approvers')))}")
            for l in (x for x in lines_of(r) if keep(x)):
                text = " ".join(str(l.get("text", "")).split())
                text = text if len(text) <= 96 else text[:93] + "..."
                print(f"  {str(l.get('status')):10} {str(l.get('id')):30} v{l.get('version')}  "
                      f"[{', '.join(names(l.get('audiences')))}]  {text}")
        return 0
    if args.cmd in ("sounds", "sound-find"):
        return _sound_reader(args, store)
    if args.cmd == "kit":
        from .kit import _items, archive_tag, kits
        ks = kits(store.craft)
        every = {x["id"]: x for k in ks for x in _items(k) if isinstance(x.get("id"), str)}
        if args.json:
            print(json.dumps(ks, indent=2)); return 0
        if not ks:
            print("no kit: this universe records no pieces or no-gos (SPEC §13.1)"); return 0
        for k in ks:
            print(f"kit {k.get('id')}: {k.get('name', '')}")
            for p in k.get("pieces") or []:
                where = p.get("definedAt") or "recipe"
                print(f"  piece  {p.get('id'):34} {p.get('name', '')}  [{where if isinstance(where, str) else ', '.join(where)}]{archive_tag(every, p)}")
            for n in k.get("noGos") or []:
                print(f"  no-go  {n.get('id'):34} instead: {n.get('instead') or '-'}{archive_tag(every, n)}")
        return 0
    if args.cmd == "check-kit":
        from .kit import nogos, pieces_by_id, replacement, scan, palette, off_palette, added_lines, only_added, write_baseline, beyond_baseline, apply_waivers, surfaces, UnknownSurface
        try:
            allowed = None if args.no_palette else palette(Path(args.universe), store.craft, args.surface)
        except UnknownSurface:
            known = sorted(surfaces(store.craft))
            print(f"check-kit: no kit names a palette for the surface '{args.surface}'"
                  + (f"; the kits name: {', '.join(known)}" if known else "; no kit names any (add surfacePalettes to a kit)"))
            return 2
        if not any(n.get("detect") for n in nogos(store.craft)) and allowed is None:
            print("check-kit: no no-go in this universe declares a detect pattern and no kit names a tokensFrom, so nothing can be checked")
            return 2
        hits = scan(store.craft, args.paths)
        if allowed is not None:
            hits += off_palette(allowed, args.paths)
        hits, waived = apply_waivers(hits)
        if args.added:
            try:
                hits = only_added(hits, added_lines(args.paths, args.added), store.craft)
            except RuntimeError as e:
                print(f"check-kit: {e}")
                return 2
        if args.write_baseline:
            n = write_baseline(hits, args.write_baseline, Path.cwd())
            print(f"check-kit: recorded {n} finding(s) in {args.write_baseline}")
            return 0
        if args.baseline:
            try:
                hits = beyond_baseline(hits, args.baseline, Path.cwd())
            except (OSError, ValueError) as e:
                print(f"check-kit: cannot read the baseline {args.baseline}: {e}")
                return 2
        if args.json:
            print(json.dumps(hits, indent=2))
            return 1 if hits else 0
        pieces = pieces_by_id(store.craft)
        for h in hits:
            if h["nogo"] == "off-palette":
                print(f"{h['file']}:{h['line']}  OFF-PALETTE {h['value']}  -> use a token from the kit's tokensFrom, or add the colour to canon first\n    {h['excerpt']}")
            else:
                use = replacement(pieces, h["instead"])
                inst = pieces[use].get("name") or use if use else "(nothing current replaces it; see the no-go)"
                print(f"{h['file']}:{h['line']}  NO-GO {h['nogo']}  -> use {inst}\n    {h['excerpt']}")
            if h.get("bareWaiver"):
                print("    abu-allow needs a reason after the colon; a skip nobody can explain waives nothing")
        tail = f", {len(waived)} waived" if waived else ""
        print(f"check-kit: {len(hits)} no-go use(s){tail}" if hits else f"check-kit: clean{tail}")
        if hits:
            print("  Intentional (a mockup of another product's UI, say)? Add `abu-allow: <why>` on the line or the line above.")
            print("  Check wrong? `abu check-kit ... --report` files it with the findings attached, or `abu report \"<what>\"`.")
            if args.report:
                from .report import body, check_kit_details, issue_url
                by_id = {n.get("id"): n for n in nogos(store.craft)}
                first = hits[0]
                title = f"check-kit: {first['nogo']} {first.get('value') or ''} refused in {Path(first['file']).name}".strip()
                text = body(f"`abu check-kit` refused {len(hits)} finding(s) I believe are wrong.",
                            command="abu " + " ".join(argv if argv is not None else sys.argv[1:]),
                            skill="check-kit",
                            details=check_kit_details(hits, by_id, pieces))
                print("\nOpen this to file it (nothing is sent until you press submit):")
                print(issue_url(title, text))
        return 1 if hits else 0
    if args.cmd == "list-craft":
        for c in sorted(store.craft.values(), key=lambda c: (c.kind, c.id)):
            print(f"{c.kind:14} {c.id:32} {c.raw.get('name', '')}")
        return 0
    if args.cmd == "crossovers":
        rels = store.crossovers(args.entity)
        if not rels:
            print(f"no crossovers for '{args.entity}'"); return 0
        for r in rels:
            other = r.to if r.from_ == args.entity else r.from_
            print(f"  {args.entity} × {other}  ({r.raw.get('story', '?')}): {r.raw.get('note', '')}")
        return 0
    if args.cmd == "relations":
        rels = store.relations_of(args.entity)
        if not rels:
            print(f"no relations for '{args.entity}'"); return 0
        for r in rels:
            arrow = "→" if r.from_ == args.entity else "←"
            other = r.to if r.from_ == args.entity else r.from_
            print(f"  {r.rel:16s} {arrow} {other:22s} {r.raw.get('note', '')}")
        return 0
    if args.cmd == "assert-story":
        return _print_problems(f"assert-story [{args.story}]",
                               refs.assert_story(store, args.story))
    if args.cmd == "assert-spread":
        chars = [c.strip() for c in args.characters.split(",") if c.strip()]
        return _print_problems(f"assert-spread [{', '.join(chars)}{' @ ' + args.location if args.location else ''}]",
                               refs.assert_spread(store, chars, args.location or None))
    if args.cmd == "lock-level":
        print(refs.lock_level(store, args.entity))
        return 0
    if args.cmd == "wardrobe":
        from . import wardrobe as wr
        ctx = [t.strip() for t in (args.context or "").split(",") if t.strip()]
        res = wr.resolve_wardrobe(store, args.entities, context=ctx, extra=args.lookbook)
        if args.json:
            print(json.dumps(res, indent=2))
            return 0
        if not res["lookbooks"]:
            print("wardrobe: NO lookbook applies. Nothing in this universe says what "
                  "these figures wear, so the model will invent it.")
        for lid in res["lookbooks"]:
            print(f"  {lid}  <- {res['why'][lid]}")
        block = wr.wardrobe_prompt_block(res)
        if block:
            print("\n" + block)
        if res["gate"]:
            print("\nREAD-BACK GATE:")
            for g in res["gate"]:
                print(f"  - {g}")
        # Two advisories. Neither fails the command: an unbound lookbook may be
        # deliberately dormant, and a wardrobe-less entity may be a prop or a setting.
        if res["entitiesWithNoWardrobe"]:
            print(f"\nNO WARDROBE BINDING: {', '.join(res['entitiesWithNoWardrobe'])} "
                  f"(their clothes come from the baseline only; bind lookbooks in "
                  f"structured.wardrobe to give them their own)")
        if res["available"]:
            print("\nCANON VOCABULARIES THAT DID NOT FIRE:")
            for a in res["available"]:
                print(f"  {a['id']}: {a['how']}")
        return 0
    if args.cmd in ("archive", "unarchive"):
        uni = Path(args.universe)
        e = store.entity(args.eid)
        if e is None:
            print(f"unknown entity '{args.eid}'")
            return 1
        path = uni / "canon" / "entities" / f"{args.eid}.json"
        raw = json.loads(path.read_text())
        if args.cmd == "archive":
            import datetime
            raw["lifecycle"] = "archived"
            raw["archived"] = {
                "on": args.on or datetime.date.today().isoformat(),
                "reason": args.reason,
                "supersededBy": args.superseded_by,
            }
            path.write_text(json.dumps(raw, indent=2, ensure_ascii=False) + "\n")
            print(f"archived {args.eid}")
            if args.superseded_by:
                print(f"  cast '{args.superseded_by}' instead")
            # Tell the author what this just made stale, without breaking any of it.
            still = []
            for sid in store.stories:
                if any(args.eid in n for n in refs.archived_casts(store, sid)):
                    still.append(sid)
            if still:
                print(f"  {len(still)} existing stor{'y' if len(still) == 1 else 'ies'} still cast it "
                      f"and REMAIN RENDERABLE (archiving never breaks history):")
                for sid in still:
                    print(f"    - {sid}")
            return 0
        raw.pop("archived", None)
        raw["lifecycle"] = "active"
        path.write_text(json.dumps(raw, indent=2, ensure_ascii=False) + "\n")
        print(f"unarchived {args.eid}")
        return 0
    if args.cmd == "archived":
        if args.story:
            notes = refs.archived_casts(store, args.story)
            if not notes:
                print(f"{args.story}: casts no archived entity")
                return 0
            print(f"{args.story} casts {len(notes)} archived entit(ies):")
            for n in notes:
                print(f"  - {n}")
            return 0
        notes = refs.archived_entities(store)
        if not notes:
            print("no archived entities")
            return 0
        for n in notes:
            print(f"  - {n}")
        return 0
    if args.cmd == "add-entity":
        from .authoring import scaffold_entity
        uni = Path(args.universe)
        # `--state` is meaningless on any other kind, and accepting it silently would
        # let an author believe a character's states were declared when nothing read
        # them. Refuse instead: this whole verb exists so the shape is not guesswork.
        if args.state and args.kind != "visual-metaphor":
            print(f"REFUSE: --state applies to visual-metaphor only, not '{args.kind}'. "
                  f"A character's variants are `altLooks`; a setting's are `emptyPlates`.",
                  file=sys.stderr)
            return 2
        ent = scaffold_entity(args.kind, args.eid, args.name or args.eid,
                              origin_story=args.origin, photo_stack=args.photo,
                              states=args.state)
        dest = uni / "canon" / "entities" / f"{args.eid}.json"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(ent, indent=2) + "\n")
        refdir = uni / "reference" / args.eid
        refdir.mkdir(parents=True, exist_ok=True)
        # Emit the prompts.md skeleton shoot-references reads. Never clobber an
        # existing one: re-scaffolding must not destroy authored prompts.
        promptsp = refdir / "prompts.md"
        if not promptsp.exists():
            from .authoring import prompts_skeleton
            try:
                ident = json.loads((uni / "universe.json").read_text()).get("identity", {})
            except Exception:
                ident = {}
            promptsp.write_text(prompts_skeleton(ent, ident.get("register")))
        if args.photo:
            (uni / "reference" / args.eid / "photos").mkdir(parents=True, exist_ok=True)
        store = CanonStore(uni)
        print(f"wrote {dest.relative_to(uni)}  (lock_level: {refs.lock_level(store, args.eid)})")
        if args.kind == "visual-metaphor" and not args.state:
            print("  NOTE: no --state given. SPEC 12 defines a visual-metaphor as a locked "
                  "master plus STATE plates, so this entity has an anchor and nothing to "
                  "argue with. Re-run with --state <name> (repeatable) once the states are "
                  "known, or add the keys to contract.states + structured.sheets by hand.")
        return 0
    if args.cmd == "add-look":
        from .authoring import add_look
        uni = Path(args.universe)
        entp = uni / "canon" / "entities" / f"{args.eid}.json"
        if not entp.exists():
            print(f"REFUSE: no entity {entp}", file=sys.stderr)
            return 2
        era = None
        if args.era:
            lo, sep, hi = args.era.partition("-")
            try:
                era = (int(lo) if lo else None, int(hi) if hi else None)
            except ValueError:
                sep = ""
            if not sep or era == (None, None):
                print(f"REFUSE: --era must be FROM-TO, FROM- or -TO, got {args.era!r}",
                      file=sys.stderr)
                return 2
        ent = json.loads(entp.read_text())
        try:
            ent, md = add_look(ent, args.key, era=era, chain_from=args.chain_from,
                               anchor_photo=args.anchor_photo, photo_stack=args.photo,
                               keep_sheets=args.keep_sheets, keep_photos=args.keep_photos,
                               supersedes=args.supersedes, drop_sheets=args.drop_sheets)
        except ValueError as e:
            print(f"REFUSE: {e}", file=sys.stderr)
            return 2
        entp.write_text(json.dumps(ent, indent=2) + "\n")
        from .refs import entity_ref_dir
        promptsp = uni / "reference" / entity_ref_dir(ent, args.eid) / args.key / "prompts.md"
        promptsp.parent.mkdir(parents=True, exist_ok=True)
        if not promptsp.exists():
            promptsp.write_text(md + "\n")
        print(f"added altLook {args.eid}@{args.key}; prompts -> {promptsp.relative_to(uni)}")
        return 0
    if args.cmd == "lock-shot":
        from .authoring import lock_shot, recipe_sidecar_path
        uni = Path(args.universe)
        entp = uni / "canon" / "entities" / f"{args.eid}.json"
        ent = json.loads(entp.read_text())
        recipe = None
        if args.recipe:
            # `path` is universe-relative (line below, and in every doc example), so a
            # universe-relative --recipe beside it has to work too. It used to resolve
            # ONLY against the CWD, which made the invocation lock-references documents
            # (run from the engine dir, both paths universe-relative) die on
            # FileNotFoundError, pushing callers toward locking with no recipe at all.
            # CWD first keeps every absolute and cwd-relative caller working.
            rp = Path(args.recipe)
            if not rp.is_absolute() and not rp.exists():
                rp = uni / args.recipe
            recipe = json.loads(rp.read_text())
        # Every path in canon is relative to assetRoot (§4.1), which is not always the universe's own folder.
        before = CanonStore(uni)
        lock_shot(ent, args.shot, args.path, recipe=recipe, root=str(before.asset_root), look=args.look,
                  subject_approval=before.subject_approval)
        entp.write_text(json.dumps(ent, indent=2) + "\n")
        prov = (f"  provenance -> {recipe_sidecar_path(before.asset_root / args.path).name}" if recipe is not None
                else "  (no --recipe: un-auditable, no divergence check can run against it)")
        print(f"locked {args.eid}.{args.shot} -> {args.path}  (lock_level: {refs.lock_level(CanonStore(uni), args.eid)}){prov}")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
