"""The kit (SPEC §13.1, v0.60): a universe's catalog of brand PIECES and NO-GOS.

A piece is a reusable part of the brand with an exact recipe (the selection ring, the six-stripe
thread, the primary button). A no-go is a thing the brand refuses, with the piece to use instead.
Both carry who decided them, when, and in what words, because a refusal with no provenance is an
opinion and gets re-litigated by the next agent that finds it inconvenient.

Before v0.60 a universe had nowhere typed to put either. Pieces lived as sentences inside
register-rule records (or only in site code), and no-gos were scattered across rule prose,
icon notes and project STATE files, so nothing could READ them: no gate refused a surface that
used a refused shape, and a ruling stayed true only for as long as somebody remembered it.

What this module enforces, in `validate` (every defect at once, like `identity.surfaces`):

  - every piece has an id, a name, what it is FOR, and either a `recipe` or a `definedAt`
    pointer into existing canon (a pointer, so a piece already defined is never duplicated);
  - every no-go has an id, what it `refuses`, `why`, and `instead` (a piece id in a kit, or
    null with an `insteadNote` saying why there is no replacement);
  - every item carries `decided` {by, on, verbatim} and, where it was HARVESTED from canon, a
    `source` whose `quote` must still be present at the pointer it cites, so a no-go cannot
    outlive the canon line it was lifted from without the gate saying so;
  - a `supersedes` entry names a live canon line and the words it used to `said`; those words
    must be GONE from that line, because a ruling recorded here while canon still says the old
    thing is two sources of truth disagreeing;
  - a recipe naming tokens is checked against the kit's `tokensFrom` map;
  - every `detect` pattern compiles, because the gate skips what it cannot read.

And `scan`: run every no-go's `detect` patterns over a surface's SOURCE files, which is how a
no-go becomes a refusal rather than a remembered preference (`abu check-kit`).

And `off_palette` (2026-10-14): every colour literal in a surface's source that the
universe's token file does not hold. The palette is every colour VALUE in the file a kit's
`tokensFrom` names (the tokens and whatever the record derives from them, never a hex quoted in
prose, which is usually a colour the record refuses) plus white, and, for `--surface`, the generated
theme a kit's `surfacePalettes` names for that surface (2026-12-08), so a new
colour is a decision made in canon first, never typed into a surface. And `added_lines`, which lets
a gate judge only what a change ADDS, so a surface carrying old debt can still ship clean work:
Gary, 2026-10-14, "The cw plugin should have a guard for pushing any cw surface without consulting
Abu", after a session restyled a page in hand-picked shadows and a black ring.

Earned 2026-10-06 on continental-works: Gary rejected the six stripes run down one edge of a
selected card ("I really don't like it when you ... use the stripes like the way you did it for
Diane") and asked that the replacement "be part of the ABU, as like, I think the ABU should be
cataloging all these different Lego pieces of the brand and no-goes".
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
from .lifecycle import is_archived
from pathlib import Path
from typing import Any, Iterable

KIND = "kit"
STANDARD = "https://hypercontext.wiki/standards/brand-kit/v1"
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# A source in a SIBLING repo is written "<repo>:<path>" (optionally "@<commit>"). It is recorded,
# not checked: the sibling may be on any branch, and a gate that fails on someone else's checkout
# is a gate people learn to skip.
SIBLING = re.compile(r"^[A-Za-z0-9_.-]+:(?!//)")
SKIP_DIRS = {"node_modules", ".git", ".next", "dist", "build", "out", ".docusaurus",
             ".turbo", ".vercel", ".cache", "__pycache__", "coverage"}
DEFAULT_FILES = ["*.css", "*.scss", "*.sass", "*.less", "*.html", "*.htm", "*.js", "*.mjs",
                 "*.cjs", "*.ts", "*.tsx", "*.jsx", "*.vue", "*.svelte", "*.astro", "*.svg",  # svg: #63
                 "*.py"]  # py: #68, a renderer that writes its CSS from Python strings
MAX_BYTES = 2_000_000


def _ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _text(v: Any) -> str:
    """Everything a pointer resolves to, flattened to one searchable string."""
    if isinstance(v, str):
        return v
    if isinstance(v, (list, tuple)):
        return " ".join(_text(x) for x in v)
    if isinstance(v, dict):
        return " ".join(_text(x) for x in v.values())
    return "" if v is None else str(v)


def resolve(root: Path, pointer: str) -> tuple[bool, Any, str]:
    """`<file>#<dot.path>` inside the universe -> (found, value, why-not).

    A numeric segment indexes a list (`rules.4`). No `#` means the whole file. A `.json` file
    is parsed; any other file resolves to its text and takes no path."""
    if not isinstance(pointer, str) or not pointer:
        return False, None, f"pointer must be '<file>#<path>', got {pointer!r}"
    file, _, path = pointer.partition("#")
    f = Path(root) / file
    if not f.is_file():
        return False, None, f"{file} does not exist in the universe"
    if f.suffix != ".json":
        if path:
            return False, None, f"{file} is not JSON, so it takes no '#{path}'"
        return True, f.read_text(errors="replace"), ""
    try:
        obj: Any = json.loads(f.read_text())
    except ValueError:
        return False, None, f"{file} is not valid JSON"
    for seg in [s for s in path.split(".") if s]:
        if isinstance(obj, list) and seg.isdigit() and int(seg) < len(obj):
            obj = obj[int(seg)]
        elif isinstance(obj, dict) and seg in obj:
            obj = obj[seg]
        else:
            return False, None, f"{pointer} does not resolve (no '{seg}')"
    return True, obj, ""


def _as_list(v) -> list:
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def _check_decided(where: str, item: dict) -> list[str]:
    d = item.get("decided")
    if not isinstance(d, dict):
        return [f"{where}: 'decided' is missing (who ruled, on what date, in what words)"]
    out = []
    if not isinstance(d.get("by"), str) or not d.get("by").strip():
        out.append(f"{where}: decided.by is missing")
    if not isinstance(d.get("on"), str) or not DATE.match(d.get("on", "")):
        out.append(f"{where}: decided.on must be a YYYY-MM-DD date, got {d.get('on')!r}")
    verb = d.get("verbatim")
    has_verbatim = (isinstance(verb, str) and verb.strip()) or (
        isinstance(verb, list) and verb and all(isinstance(x, str) and x.strip() for x in verb))
    if not has_verbatim and not item.get("source"):
        out.append(f"{where}: decided.verbatim is missing and there is no 'source' to cite instead; "
                   "a ruling with neither is an opinion")
    return out


def _check_sources(root: Path, where: str, item: dict) -> list[str]:
    out = []
    for s in _as_list(item.get("source")):
        if not isinstance(s, dict) or not isinstance(s.get("at"), str):
            out.append(f"{where}: each source is {{at, quote}}, got {s!r}")
            continue
        at, quote = s["at"], s.get("quote")
        if not isinstance(quote, str) or not quote.strip():
            out.append(f"{where}: source {at} has no quote; quote the line the no-go was lifted from")
            continue
        if SIBLING.match(at) and not (Path(root) / at.split("#")[0]).exists():
            continue  # a sibling repo's file: recorded, not checked
        ok, val, why = resolve(root, at)
        if not ok:
            out.append(f"{where}: source {why}")
        elif _ws(quote) not in _ws(_text(val)):
            out.append(f"{where}: source {at} no longer says {quote!r}; the canon line moved or "
                       "changed, so re-cite it or retire this item")
    return out


def _check_supersedes(root: Path, where: str, item: dict) -> list[str]:
    out = []
    for s in _as_list(item.get("supersedes")):
        if not isinstance(s, dict) or not isinstance(s.get("at"), str) or not isinstance(s.get("said"), str):
            out.append(f"{where}: each supersedes entry is {{at, said}}, got {s!r}")
            continue
        ok, val, why = resolve(root, s["at"])
        if not ok:
            out.append(f"{where}: supersedes {why}")
        elif _ws(s["said"]) in _ws(_text(val)):
            out.append(f"{where}: supersedes {s['at']}, which STILL says {s['said']!r}; update the "
                       "live line (keep the old words in its own supersession note)")
    return out


def _check_detect(where: str, item: dict) -> list[str]:
    out = []
    for d in _as_list(item.get("detect")):
        if not isinstance(d, dict) or not isinstance(d.get("pattern"), str):
            out.append(f"{where}: each detect entry is {{pattern, files?, note?}}, got {d!r}")
            continue
        try:
            re.compile(d["pattern"], re.I)
        except re.error as e:
            out.append(f"{where}: detect pattern does not compile ({e}): {d['pattern']!r}")
        files = d.get("files")
        if files is not None and not (isinstance(files, list) and all(isinstance(x, str) for x in files)):
            out.append(f"{where}: detect.files must be a list of globs")
    return out


def kits(craft: dict) -> list[dict]:
    """The raw kit records among a store's craft canon, in id order."""
    return [c.raw for c in sorted(craft.values(), key=lambda c: c.id) if c.kind == KIND]


def _items(k: dict, *keys: str) -> list[dict]:
    """The well-formed items of a kit's lists. A list that is not one is `validate`'s to report, never a crash here."""
    return [x for key in keys or ("pieces", "noGos") if isinstance(k.get(key), list) for x in k[key] if isinstance(x, dict)]


def _superseded_by(it: dict):
    a = it.get("archived")
    return a.get("supersededBy") if isinstance(a, dict) else None


def _wholly_archived(k: dict) -> bool:
    """A kit whose every piece and no-go is archived. An empty kit that only holds a palette is not one."""
    items = _items(k)
    return bool(items) and all(is_archived(x) for x in items)


def replacement(items: dict[str, dict], iid: str) -> str | None:
    """The live item that stands in for `iid`, following each `supersededBy`. None when there is none, when the chain
    leaves the kits (an older record may name its replacement in prose) or when it runs in a circle."""
    seen: set[str] = set()
    while isinstance(iid, str) and iid in items and iid not in seen:
        if not is_archived(items[iid]):
            return iid
        seen.add(iid)
        iid = _superseded_by(items[iid])
    return None


def archive_tag(items: dict[str, dict], it: dict) -> str:
    """What `abu kit` prints beside an archived item, so a list never shows it like a live one."""
    if not is_archived(it):
        return ""
    a = it.get("archived") if isinstance(it.get("archived"), dict) else {}
    by = a.get("supersededBy")
    # Prose from before the standard is shown as it is. An id whose chain ends archived is never recommended.
    use = replacement(items, it.get("id")) or (by if isinstance(by, str) and by not in items else None)
    return f"  ARCHIVED {a.get('on') or ''}".rstrip() + (f", use {use}" if use else ", nothing replaces it")


def _use(iid: str | None) -> str:
    return f"; use '{iid}'" if iid else ", and nothing replaces it"


def _check_archived(where: str, it: dict, stamped: bool, items: dict[str, dict], pieces: dict) -> list[str]:
    out = []
    life, a = it.get("lifecycle"), it.get("archived")
    if "lifecycle" in it and life not in ("active", "archived"):
        out.append(f"{where}: lifecycle must be 'active' or 'archived', not {life!r}")
    if life != "archived":
        if "archived" in it:
            out.append(f"{where}: carries an 'archived' block, but its lifecycle is not 'archived'")
        return out
    if not isinstance(a, dict):
        return out + [f"{where}: is archived but has no 'archived' block (on, reason, supersededBy)"]
    if not isinstance(a.get("on"), str) or not DATE.match(a["on"]):
        out.append(f"{where}: archived.on must be a YYYY-MM-DD date, got {a.get('on')!r}")
    if not isinstance(a.get("reason"), str) or not a["reason"].strip():
        out.append(f"{where}: archived.reason is missing")
    if stamped and "supersededBy" in a:
        # A record written before the standard may say it in prose ("the new look"). One that names it uses an id.
        by = a["supersededBy"]
        if not isinstance(by, str) or by not in items or (it.get("id") in pieces and by not in pieces):
            out.append(f"{where}: archived.supersededBy must be the id of what replaced it, or be left out, got {by!r}")
        else:
            seen, at = {it.get("id")}, by
            while isinstance(at, str) and at in items:
                if at in seen:
                    out.append(f"{where}: archived.supersededBy runs in a circle through '{at}'")
                    break
                seen.add(at)
                at = _superseded_by(items[at]) if is_archived(items[at]) else None
    return out


def _points_at_generator(it: dict, gid: str) -> bool:
    prefix = f"generators/{gid}/"
    ptrs = [p for p in _as_list(it.get("definedAt")) if isinstance(p, str)]
    ptrs += [s.get("at") for s in _as_list(it.get("source")) if isinstance(s, dict) and isinstance(s.get("at"), str)]
    return any(p.startswith(prefix) for p in ptrs)


def unkitted_generators(records: list[dict], generators: dict | None) -> list[str]:
    """#74: a generator whose output a person approved (`approved` in its generator.json) that no
    kit piece points at (definedAt or a source under generators/<id>/). The approval made it
    golden; until a piece points at it, every later surface redraws it instead of reusing it
    (pluma-quill-animation's trailer, golden on 2026-12-10, reached the kit on 2026-12-14).
    Only a universe that keeps a kit is held to this. `approved.notAKitPiece` (a reason) opts out."""
    if not records or not generators:
        return []
    pieces = [p for k in records for p in (k.get("pieces") or []) if isinstance(p, dict)]
    out = []
    for gid, g in sorted(generators.items()):
        raw = getattr(g, "raw", g) if not isinstance(g, dict) else g
        approved = raw.get("approved") if isinstance(raw, dict) else None
        if not approved:
            continue
        if isinstance(approved, dict) and isinstance(approved.get("notAKitPiece"), str) and approved["notAKitPiece"].strip():
            continue
        if not any(_points_at_generator(p, gid) for p in pieces):
            out.append(f"generator '{gid}': its output is approved (generator.json#approved) but no kit piece "
                       f"points at it; add one with definedAt 'generators/{gid}/generator.json#approved' "
                       "(add-piece-or-no-go), or say why it is not a piece in approved.notAKitPiece")
    return out


def validate_kits(root: Path, craft: dict, generators: dict | None = None) -> list[str]:
    """Every defect across every kit record; empty when there are none (a kit is optional)."""
    root = Path(root)
    records = kits(craft)
    out: list[str] = unkitted_generators(records, generators)
    piece_ids: dict[str, dict] = {}
    all_items: dict[str, dict] = {}
    seen: dict[str, str] = {}
    for k in records:
        for p in k.get("pieces") or []:
            if isinstance(p, dict) and isinstance(p.get("id"), str):
                piece_ids[p["id"]] = p
        for it in _items(k):
            if isinstance(it.get("id"), str):
                all_items[it["id"]] = it
    for k in records:
        kid = k.get("id", "?")
        if "standard" in k and k["standard"] != STANDARD:
            out.append(f"kit {kid}: standard must be {STANDARD}, not {k['standard']!r}")
        pieces, nogos = k.get("pieces"), k.get("noGos")
        if not isinstance(pieces, list) or not isinstance(nogos, list):
            out.append(f"kit {kid}: needs 'pieces' and 'noGos' lists (either may be empty)")
            continue
        token_map = None
        if k.get("tokensFrom") is not None:
            ok, val, why = resolve(root, k["tokensFrom"])
            if not ok or not isinstance(val, dict):
                out.append(f"kit {kid}: tokensFrom {why or 'does not name a map of tokens'}")
            else:
                token_map = val
        out += _check_surface_palettes(root, kid, k.get("surfacePalettes"))
        for kind, items in (("piece", pieces), ("no-go", nogos)):
            for i, it in enumerate(items):
                if not isinstance(it, dict):
                    out.append(f"kit {kid}: {kind} #{i} must be an object")
                    continue
                iid = it.get("id")
                where = f"kit {kid} {kind} '{iid}'" if iid else f"kit {kid} {kind} #{i}"
                if not isinstance(iid, str) or not re.match(r"^[a-z0-9][a-z0-9-]*$", iid):
                    out.append(f"{where}: id must be kebab-case")
                elif iid in seen:
                    out.append(f"{where}: id is already used by {seen[iid]}")
                else:
                    seen[iid] = f"{kind} in kit {kid}"
                out += _check_decided(where, it)
                out += _check_sources(root, where, it)
                out += _check_supersedes(root, where, it)
                out += _check_archived(where, it, "standard" in k, all_items, piece_ids)
                live = not is_archived(it)
                if kind == "piece":
                    for f in ("name", "for"):
                        if not isinstance(it.get(f), str) or not it[f].strip():
                            out.append(f"{where}: '{f}' is missing")
                    if not it.get("recipe") and not it.get("definedAt"):
                        out.append(f"{where}: needs a 'recipe' or a 'definedAt' pointer to the canon "
                                   "that already defines it")
                    for ptr in _as_list(it.get("definedAt")):
                        # A definition in a CONSUMING repo ("<repo>:<path>@<commit>", #72) is
                        # recorded, not checked, exactly as a sibling source is.
                        if isinstance(ptr, str) and SIBLING.match(ptr) and not (root / ptr.split("#")[0]).exists():
                            continue
                        ok, _, why = resolve(root, ptr)
                        if not ok:
                            out.append(f"{where}: definedAt {why}")
                    # drawsFrom (#73): the pieces this one is composed of, by id. Typed so a renamed
                    # or retired piece cannot silently orphan the composites built from it.
                    if "drawsFrom" in it:
                        df = it["drawsFrom"]
                        if not (isinstance(df, list) and all(isinstance(x, str) for x in df)):
                            out.append(f"{where}: drawsFrom must be a list of piece ids")
                        else:
                            for x in df:
                                if x == iid:
                                    out.append(f"{where}: drawsFrom names the piece itself")
                                elif x not in piece_ids:
                                    out.append(f"{where}: drawsFrom names '{x}', which is not a piece in any kit "
                                               "(renamed or retired? point at its current id)")
                                elif live and is_archived(piece_ids[x]):
                                    out.append(f"{where}: drawsFrom names '{x}', which is archived"
                                               + _use(replacement(all_items, x)))
                    rec = it.get("recipe")
                    if rec is not None and not isinstance(rec, dict):
                        out.append(f"{where}: recipe must be an object")
                    elif isinstance(rec, dict) and rec.get("tokens"):
                        if token_map is None:
                            out.append(f"{where}: recipe names tokens but the kit has no 'tokensFrom'")
                        else:
                            for t in _as_list(rec["tokens"]):
                                if t not in token_map:
                                    out.append(f"{where}: recipe token '{t}' is not in {k['tokensFrom']}")
                else:
                    for f in ("refuses", "why"):
                        if not isinstance(it.get(f), str) or not it[f].strip():
                            out.append(f"{where}: '{f}' is missing")
                    if "instead" not in it:
                        out.append(f"{where}: 'instead' is missing (a piece id, or null with an insteadNote)")
                    elif it["instead"] is None:
                        if not isinstance(it.get("insteadNote"), str) or not it["insteadNote"].strip():
                            out.append(f"{where}: instead is null, so 'insteadNote' must say why there is no piece")
                    elif not isinstance(it["instead"], str) or it["instead"] not in piece_ids:
                        out.append(f"{where}: instead names {it['instead']!r}, which is not a piece in any kit")
                    elif live and is_archived(piece_ids[it["instead"]]):
                        out.append(f"{where}: instead names '{it['instead']}', which is archived"
                                   + _use(replacement(all_items, it["instead"])))
                    # A no-go that names a FILE has a mechanical shape (the file's name), so it gets a
                    # detector. The CW ribbon mark was retired with only a detectNote calling it "a file
                    # rather than a source pattern" and shipped again in a new lockup (2026-10-25).
                    if live and not it.get("detect") and re.search(r"[\w./-]+\.(svg|png|jpe?g|webp|gif|ico|py|mjs|js|ts|tsx|css)\b", it.get("refuses") or ""):
                        out.append(f"{where}: refuses names a file, so it needs a 'detect' pattern on that file's name")
                    out += _check_detect(where, it)
    return out


def pieces_by_id(craft: dict) -> dict[str, dict]:
    return {p["id"]: p for k in kits(craft) for p in (k.get("pieces") or [])
            if isinstance(p, dict) and isinstance(p.get("id"), str)}


def nogos(craft: dict) -> list[dict]:
    return [n for k in kits(craft) for n in (k.get("noGos") or []) if isinstance(n, dict)]


def _files(paths: Iterable[str]) -> Iterable[Path]:
    for p in paths:
        p = Path(p)
        if p.is_file():
            yield p
        elif p.is_dir():
            for dirpath, dirnames, filenames in os.walk(p):
                dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
                for fn in sorted(filenames):
                    yield Path(dirpath) / fn


def _detectors(craft: dict, name: str) -> list[tuple[dict, re.Pattern]]:
    """Every (no-go, compiled pattern) that reads a file called `name`."""
    out = []
    for n in nogos(craft):
        for d in _as_list(n.get("detect")):
            if isinstance(d, dict) and isinstance(d.get("pattern"), str) \
                    and any(fnmatch.fnmatch(name, g) for g in d.get("files") or DEFAULT_FILES):
                try:
                    out.append((n, re.compile(d["pattern"], re.I)))
                except re.error:
                    continue
    return out


def _scan_text(detectors: list, text: str) -> list[tuple[dict, int, int, str]]:
    """(no-go, first line, last line, excerpt) for every match in one file's text."""
    out = []
    for n, rx in detectors:
        for m in rx.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            start = text.rfind("\n", 0, m.start()) + 1
            out.append((n, line, line + m.group(0).count("\n"), text[start:start + 200].split("\n")[0].strip()))
    return out


def scan(craft: dict, paths: Iterable[str]) -> list[dict]:
    """Every place in `paths` (files or directories) that a no-go's `detect` pattern matches.

    Each hit: {nogo, file, line, excerpt, instead}. Patterns run over the WHOLE file, so a rule
    spread across lines is caught; write them with [^}]* rather than .* so one match never
    spans two CSS rules."""
    hits = []
    for f in _files(paths):
        mine = _detectors(craft, f.name)
        try:
            if not mine or f.stat().st_size > MAX_BYTES:
                continue
            text = f.read_text(errors="replace")
        except OSError:
            continue
        for n, line, end, excerpt in _scan_text(mine, text):
            hits.append({"nogo": n.get("id"), "file": str(f), "line": line, "endLine": end,
                         "excerpt": excerpt, "instead": n.get("instead")})
    return hits


HEX = re.compile(r"(?<![\w&/-])#([0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})(?![\w-])")
# No word boundary in front: a Tailwind arbitrary value glues it on (`shadow-[0_2px_rgba(...)]`).
RGB = re.compile(r"rgba?\(\s*(\d{1,3})\s*[ ,_]\s*(\d{1,3})\s*[ ,_]\s*(\d{1,3})")
# A Tailwind colour utility from Tailwind's own palette (`ring-black/5`, `text-red-500`): a colour
# the universe never chose, written as a class name instead of a literal.
TW = re.compile(r"(?<![\w-])(?:[a-z]+:)*(?:bg|text|border(?:-[trblxy])?|ring|ring-offset|outline|fill|stroke|from|via|to|"
                r"shadow|decoration|divide|accent|caret|placeholder)-(black|(?:slate|gray|zinc|neutral|stone|red|orange|"
                r"amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose)-\d{2,3})"
                r"(?:/\d{1,3})?(?![\w-])")
ALWAYS = {"#FFFFFF"}
# A hex is a colour only where a VALUE goes: after `:` (a CSS property, an object key), `=` (an
# attribute, an assignment), `(` or `,` (a function's or list's argument), `[` or `{`, or alone
# at the start of a line (an SCSS list item, a Python comment). Quotes and whitespace between
# are skipped. Text after a word or a `>` is prose: "Claim #164208 was approved", `<td>#123456</td>`
# (#68, a claim number refused as an off-palette colour).
_VALUE_LEAD = set(":=(,[{")


_BRACED_CSS = {".css", ".scss", ".less"}
_STRING = re.compile(r"\"[^\"\n]*\"|'[^'\n]*'")


def _in_declaration(text: str, start: int) -> bool:
    """In a stylesheet a colour also follows a word (`border: 1px solid #f00`). It is one after a property's colon and
    outside a string. An id in a selector (`a:hover #fade,` then `.b {`) is not: a brace opens before the next `;` or `}`."""
    lead_at = max(text.rfind(c, 0, start) for c in ";{}") + 1
    lead = _STRING.sub("", text[lead_at:start])
    if ":" not in lead or '"' in lead or "'" in lead:
        return False
    end = re.search(r"[;{}]", text[start:])
    return end is None or end.group(0) != "{"


def _in_value_place(line: str, start: int) -> bool:
    i = start - 1
    while i >= 0 and line[i] in " \t'\"`":
        i -= 1
    return i < 0 or line[i] in _VALUE_LEAD


# A COLOUR IN A COMMENT IS NEVER RENDERED (#71): `// fixed in (#6519)` was read as #665511 and refused on a push.
# So comments are masked before the scan: `/* */` and `<!-- -->` (carried across lines), `//` in the file types that
# have it, and `# ` in Python. Quotes are tracked in script files, so a `//` or `/*` inside a string stays code.
_SLASH_LINE = {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".vue", ".svelte", ".astro", ".scss", ".sass", ".less"}
_QUOTED = _SLASH_LINE - {".scss", ".sass", ".less"} | {".py"}


def _mask_comments(line: str, suffix: str, state: dict) -> str:
    """`line` with every comment character replaced by a space. `state` carries an open block or HTML comment."""
    out = list(line)
    i, n, quote = 0, len(line), None
    while i < n:
        if state.get("close"):
            end = line.find(state["close"], i)
            stop = n if end == -1 else end + len(state["close"])
            for k in range(i, stop):
                out[k] = " "
            if end != -1:
                state["close"] = None
            i = stop
            continue
        c = line[i]
        if quote:
            if c == "\\":
                i += 2
                continue
            if c == quote:
                quote = None
            i += 1
            continue
        if suffix in _QUOTED and c in "'\"`":
            quote = c
        elif line.startswith("/*", i):
            state["close"] = "*/"
            continue
        elif line.startswith("<!--", i):
            state["close"] = "-->"
            continue
        elif (suffix in _SLASH_LINE and line.startswith("//", i) and (i == 0 or line[i - 1] not in ":(")) \
                or (suffix == ".py" and c == "#" and (i + 1 == n or line[i + 1] in " \t#")):
            for k in range(i, n):
                out[k] = " "
            break
        i += 1
    return "".join(out)


def norm_hex(h: str) -> str:
    """`#abc`, `#abcd`, `#aabbcc` or `#aabbccdd` -> `#AABBCC` (alpha dropped: it is not a colour)."""
    h = h.lstrip("#")
    if len(h) in (3, 4):
        h = "".join(c * 2 for c in h[:3])
    return "#" + h[:6].upper()


BARE_HEX = re.compile(r"^\s*#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\s*$")


def colour_values(node: Any) -> set[str]:
    """Every colour VALUE in a parsed record: a string under a `hex` key, or a string that is
    nothing but a hex. Never a hex quoted inside prose.

    A record's prose names colours in order to REFUSE them ("never the system blue #007AFF")
    or to remember what a token used to be ("tomato #DB371F until 2026-10-12"). Reading every
    hex in the file put those on the palette, so the colour the brand refused passed the gate
    (Continental Works, 2026-10-14)."""
    out: set[str] = set()
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "hex" and isinstance(v, str):
                m = HEX.search(v)
                if m and BARE_HEX.match(v):
                    out.add(norm_hex(m.group(0)))
            else:
                out |= colour_values(v)
    elif isinstance(node, list):
        for v in node:
            out |= colour_values(v)
    elif isinstance(node, str) and BARE_HEX.match(node):
        out.add(norm_hex(node.strip()))
    return out


def _check_surface_palettes(root: Path, kid: str, sp: Any) -> list[str]:
    """`surfacePalettes`: {<surface>: {"from": [<file>...], "note"?}}. Each file must exist and parse."""
    if sp is None:
        return []
    if not isinstance(sp, dict):
        return [f"kit {kid}: surfacePalettes must be an object of surface -> {{from: [files]}}"]
    out = []
    for name, entry in sp.items():
        files = entry.get("from") if isinstance(entry, dict) else None
        if not isinstance(files, list) or not files or not all(isinstance(f, str) and f.strip() for f in files):
            out.append(f"kit {kid}: surfacePalettes.{name} needs 'from', a non-empty list of files")
            continue
        for f in files:
            path = root / f.partition("#")[0]
            try:
                json.loads(path.read_text(errors="replace"))
            except OSError:
                out.append(f"kit {kid}: surfacePalettes.{name} names {f}, which does not exist")
            except ValueError:
                out.append(f"kit {kid}: surfacePalettes.{name} names {f}, which is not JSON")
    return out


def surfaces(craft: dict) -> dict[str, list[str]]:
    """Every surface a kit names a palette for, and the files that palette reads."""
    out: dict[str, list[str]] = {}
    for k in kits(craft):
        sp = k.get("surfacePalettes")
        if isinstance(sp, dict):
            for name, entry in sp.items():
                if isinstance(entry, dict) and isinstance(entry.get("from"), list):
                    out.setdefault(name, []).extend(f for f in entry["from"] if isinstance(f, str))
    return out


class UnknownSurface(ValueError):
    pass


def palette(root: Path, craft: dict, surface: str | None = None) -> set[str] | None:
    """Every colour the universe declares: each colour VALUE in each kit's `tokensFrom` file
    (its tokens, and whatever the record derives from them as a `hex`), plus white.

    The whole file, not only the `#fragment`: a record declares derived colours beside its
    tokens (the Ascent's `surfaces.frapp.derived`, each with the mix that produces it), and those
    are decisions made in canon. What never counts is a hex written inside a sentence.

    With `surface`, also every colour value in the files a kit's `surfacePalettes.<surface>.from`
    names: the generated theme that one product surface wears (a roles table, a brand-theme record),
    so a colour that surface reads from its theme is on ITS palette and on no other surface's.
    Earned 2026-12-08 (ContinentalWorks/supertools-template#285): the Pluma glow's hues moved into
    the product roles table Supertools is generated from, and the house tokens alone still called
    them off-palette. Raises UnknownSurface when no kit names that surface.

    None when no kit names a `tokensFrom` (and no surface was asked for), which means the universe
    has not said what its colours are and there is nothing to hold a surface to."""
    # A wholly archived kit lends its colours to nobody: a surface still on that look names it in `surfacePalettes`.
    files = {str(k["tokensFrom"]).partition("#")[0] for k in kits(craft)
             if isinstance(k.get("tokensFrom"), str) and not _wholly_archived(k)}
    if surface is not None:
        known = surfaces(craft)
        if surface not in known:
            raise UnknownSurface(surface)
        files |= {f.partition("#")[0] for f in known[surface]}
    if not files:
        # Every palette the universe has is archived: the check stays on and allows white alone.
        return set(ALWAYS) if any(isinstance(k.get("tokensFrom"), str) for k in kits(craft)) else None
    out = set(ALWAYS)
    for f in files:
        try:
            out |= colour_values(json.loads((root / f).read_text(errors="replace")))
        except (OSError, ValueError):
            continue
    return out


def off_palette(allowed: set[str], paths: Iterable[str]) -> list[dict]:
    """Every colour literal in `paths` that `allowed` does not hold: {nogo: 'off-palette', ...}."""
    hits = []
    for f in _files(paths):
        if not any(fnmatch.fnmatch(f.name, g) for g in DEFAULT_FILES):
            continue
        try:
            if f.stat().st_size > MAX_BYTES:
                continue
            lines = f.read_text(errors="replace").split("\n")
        except OSError:
            continue
        state: dict = {}
        masked = [_mask_comments(raw, f.suffix.lower(), state) for raw in lines]
        text, at, css = "\n".join(masked), 0, f.suffix.lower() in _BRACED_CSS
        for i, (raw, line) in enumerate(zip(lines, masked), 1):
            found = [norm_hex(m.group(0)) for m in HEX.finditer(line) if _in_value_place(line, m.start()) or (css and _in_declaration(text, at + m.start()))]
            found += ["#%02X%02X%02X" % tuple(min(255, int(x)) for x in m.groups()) for m in RGB.finditer(line)]
            at += len(line) + 1
            for v in found:
                if v not in allowed:
                    hits.append({"nogo": "off-palette", "file": str(f), "line": i, "value": v,
                                 "excerpt": raw.strip()[:200], "instead": None})
            for m in TW.finditer(line):
                hits.append({"nogo": "off-palette", "file": str(f), "line": i, "value": m.group(0),
                             "excerpt": raw.strip()[:200], "instead": None})
    return hits


def added_lines(paths: Iterable[str], rng: str) -> set[tuple[str, int]]:
    """(absolute file, line) for every line the git range `rng` adds, in each repo `paths` live in.

    Raises RuntimeError when a path is not in a git repo or git refuses the range, because a gate
    that silently judged nothing would pass everything."""
    import subprocess
    roots = set()
    for p in paths:
        d = Path(p).resolve()
        d = d if d.is_dir() else d.parent
        r = subprocess.run(["git", "-C", str(d), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(f"{p} is not inside a git repository")
        roots.add(r.stdout.strip())
    out: set[tuple[str, int]] = set()
    for root in roots:
        r = subprocess.run(["git", "-C", root, "diff", "-U0", "--no-color", "--no-ext-diff", rng, "--"],
                           capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(f"git diff {rng} failed in {root}: {r.stderr.strip()}")
        cur = None
        for line in r.stdout.split("\n"):
            if line.startswith("+++ "):
                cur = None if line[4:] == "/dev/null" else str(Path(root) / line[6:])
            elif line.startswith("@@") and cur:
                m = re.search(r"\+(\d+)(?:,(\d+))?", line)
                start, n = int(m.group(1)), int(m.group(2) or 1)
                out |= {(cur, start + k) for k in range(n)}
    return out


# `abu-allow: <reason>` in any comment syntax. The reason runs to the end of the comment; a closer
# (`*/`, `-->`, `}}`, `*/}`) is not part of it.
WAIVER = re.compile(r"abu-allow:[ \t]*(.*?)[ \t]*(?:\*/\}?|-->|\}\}|$)")
COMMENT_ONLY = re.compile(r"^\s*(?://|/\*|\{/\*|<!--|#|\*|\{\{!--)")


def apply_waivers(hits: list[dict]) -> tuple[list[dict], list[dict]]:
    """Split hits into (refused, waived). A line is waived by `abu-allow: <reason>` on that line or
    the line directly above it, and only with a reason: a skip nobody can explain is how drift
    comes back. A bare `abu-allow:` waives nothing and marks the hit `bareWaiver` so the output can
    say why it still failed. Earned 2026-10-14: an iMessage simulator must keep the real iOS blue
    the brand refuses as a brand colour, and a baseline cannot excuse code written after it."""
    cache: dict[str, list[str]] = {}
    refused, waived = [], []
    for h in hits:
        lines = cache.get(h["file"])
        if lines is None:
            try:
                lines = Path(h["file"]).read_text(errors="replace").split("\n")
            except OSError:
                lines = []
            cache[h["file"]] = lines
        reason, bare = None, False
        # A match over several lines is waived where it starts or where it ends: the last line is the offending one.
        ends = (h["line"], h.get("endLine", h["line"]))
        for n in dict.fromkeys((*ends, *(e - 1 for e in ends))):
            if 1 <= n <= len(lines):
                text = lines[n - 1]
                # The line above counts only when it is a comment by itself: a waiver at the end of
                # a line of code excuses that line, never the one under it.
                if n not in ends and not COMMENT_ONLY.match(text):
                    continue
                m = WAIVER.search(text)
                if m:
                    if m.group(1).strip():
                        reason = m.group(1).strip()
                        break
                    bare = True
        if reason:
            waived.append(dict(h, waiver=reason))
        else:
            refused.append(dict(h, bareWaiver=True) if bare else h)
    return refused, waived


def only_added(hits: list[dict], added: set[tuple[str, int]], craft: dict | None = None) -> list[dict]:
    """The findings the range adds. A colour counts on its own line. A no-go's match can start on an old line, or look
    past its own end, so its line alone said nothing: a violation added inside an older rule passed (2026-12-29).
    It counts when its first line is new, or when the file without the added lines no longer has it there."""
    out, before = [], {}
    for h in hits:
        path = str(Path(h["file"]).resolve())
        if (path, h["line"]) in added:
            out.append(h)
            continue
        if craft is None or h.get("nogo") == "off-palette":
            continue
        if path not in before:
            text = Path(h["file"]).read_text(errors="replace").split("\n")
            kept = [n for n in range(1, len(text) + 1) if (path, n) not in added]
            old = _scan_text(_detectors(craft, Path(path).name), "\n".join(text[n - 1] for n in kept))
            before[path] = {(n.get("id"), kept[line - 1]) for n, line, _, _ in old}
        if (h["nogo"], h["line"]) not in before[path]:
            out.append(h)
    return out


def _key(h: dict, base: Path) -> tuple:
    """What a finding IS, independent of where it currently sits: line numbers move, so a baseline
    keys on the file, the rule, the value and the line's text."""
    try:
        f = str(Path(h["file"]).resolve().relative_to(base.resolve()))
    except ValueError:
        f = str(h["file"])
    return (f, h.get("nogo") or "", h.get("value") or "", re.sub(r"\s+", " ", h.get("excerpt") or "").strip())


def write_baseline(hits: list[dict], path: str, base: Path) -> int:
    rows = sorted(_key(h, base) for h in hits)
    Path(path).write_text(json.dumps({"version": 1, "note": "Findings this surface carried when the gate was switched on. "
                                      "check-kit --baseline tolerates these and refuses anything new; fix one and delete its row.",
                                      "findings": [dict(zip(("file", "nogo", "value", "excerpt"), r)) for r in rows]}, indent=1) + "\n")
    return len(rows)


def beyond_baseline(hits: list[dict], path: str, base: Path) -> list[dict]:
    """The hits a committed baseline does not account for, counting duplicates (two identical lines
    are two findings, so fixing one never silently excuses a new one)."""
    from collections import Counter
    data = json.loads(Path(path).read_text())
    left = Counter(tuple(r.get(k, "") for k in ("file", "nogo", "value", "excerpt")) for r in data.get("findings", []))
    out = []
    for h in hits:
        k = _key(h, base)
        if left[k] > 0:
            left[k] -= 1
        else:
            out.append(h)
    return out

