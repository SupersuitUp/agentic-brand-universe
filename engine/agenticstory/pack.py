"""A Style Pack as a checked record (SPEC §4.7, v0.69), held to https://standards.supersuit.co/style-pack.

A pack is portable, so it is checked with no universe: `abu check-pack <pack>`. `validate` runs the same rules on
every pack in a universe that names the standard. An older pack inside a universe stays with `lint-universe`.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import re
from pathlib import Path

STANDARD = "https://hypercontext.wiki/standards/style-pack/v1"
KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*\Z")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}(?!\d)")
SHA = re.compile(r"^[0-9a-f]{64}\Z")
PICTURE = (".png", ".jpg", ".jpeg", ".webp", ".avif", ".gif", ".heic", ".tif", ".tiff")
TEXT_POLICIES = ("none", "diegetic", "furniture")


def _text(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _texts(v) -> bool:
    return isinstance(v, list) and all(_text(x) for x in v)


def load(path) -> tuple[dict, Path]:
    """`(pack, its folder)` from a folder or a pack.json. ValueError says why it cannot be read."""
    p = Path(path).expanduser()
    f = p if p.name == "pack.json" else p / "pack.json"
    try:
        pack = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError(f"no readable pack.json at {f} ({e})")
    if not isinstance(pack, dict):
        raise ValueError(f"{f} is not a JSON object")
    return pack, f.parent


def _plain(ref: str) -> bool:
    """A path that means one file on every computer: relative, forward slashes, no `.`, `..` or empty step, no drive, and no `~`, which a tool may open as the home folder. The checker
    and the image maker then open the same file, and one picture has one name."""
    return not any(c in ref for c in "\\\0:") and not ref.startswith("~") and all(part not in ("", ".", "..") for part in ref.split("/"))


def _inside(folder: Path, ref: str) -> Path | None:
    """The real file behind `ref`, or None when it is missing or a link leads out of the pack."""
    home = Path(folder).resolve()
    try:
        real = (home / ref).resolve()
        return real if real.is_relative_to(home) and real.is_file() else None
    except (OSError, RuntimeError, ValueError):
        return None


def _digest(real: Path) -> str | None:
    """The picture's sha256, or None when this account cannot open it."""
    try:
        return hashlib.sha256(real.read_bytes()).hexdigest()
    except OSError:
        return None


def _dated(v) -> bool:
    """A real day, with or without a time after it."""
    if not isinstance(v, str) or not DAY.match(v):
        return False
    try:
        datetime.date.fromisoformat(v[:10])
        return True
    except ValueError:
        return False


def approval(folder: Path, ref: str) -> tuple[str, str]:
    """`(state, why)` for one picture: blessed, unblessed, STALE (its bytes changed), BAD (the marker proves nothing) or
    MISSING (no such picture in the pack)."""
    real = _inside(folder, ref) if _plain(ref) else None
    if real is None:
        return "MISSING", ""
    marker = Path(folder) / (ref + ".blessed.json")
    if not marker.exists() and not marker.is_symlink():
        return "unblessed", ""
    if marker.exists() and _inside(folder, ref + ".blessed.json") is None:
        return "BAD", "its .blessed.json is a link to a file outside the pack"
    try:
        m = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        m = None
    if not isinstance(m, dict):
        return "BAD", "its .blessed.json is not readable"
    lacks = []
    if not _text(m.get("blessedBy")):
        lacks.append("a blessedBy (who approved it)")
    if not _dated(m.get("blessedOn")):
        lacks.append("a blessedOn that starts with a real YYYY-MM-DD date")
    if not isinstance(m.get("sha256"), str) or not SHA.match(m["sha256"]):
        lacks.append("the picture's whole sha256, 64 lowercase characters")
    if lacks:
        return "BAD", "its .blessed.json needs " + ", and ".join(lacks)
    digest = _digest(real)
    if digest is None:
        return "BAD", "the picture cannot be opened, so its approval cannot be checked"
    if m["sha256"] != digest:
        return "STALE", "it changed since it was approved, so nobody has approved this picture"
    return "blessed", ""


def _ref_problems(refs, folder: Path, where: str, approving=()) -> list[str]:
    if not isinstance(refs, list) or not refs:
        return [f"{where}: refs must list at least one picture inside the pack"]
    out, seen = [], {}
    for r in refs:
        if not _text(r):
            out.append(f"{where}: refs holds {r!r}, which is not a path to a picture")
            continue
        if not _plain(r):
            out.append(f"{where}: refs names {r!r}, which is not a plain path inside the pack such as refs/a.png")
            continue
        real = _inside(folder, r)
        if real is None:
            out.append(f"{where}: refs names {r!r}, which is not in the pack (missing, or a link to outside the pack)")
            continue
        if not r.lower().endswith(PICTURE):
            out.append(f"{where}: refs names {r!r}, which is not a picture (by its ending)")
            continue
        digest = _digest(real)
        if digest is None:
            out.append(f"{where}: refs names {r!r}, which cannot be opened")
            continue
        if digest in seen:
            out.append(f"{where}: refs names {r!r}, which is the same picture as {seen[digest]!r}")
            continue
        seen[digest] = r
        state, why = approval(folder, r) if r not in approving else ("", "")
        if state in ("STALE", "BAD"):
            out.append(f"{where}: {r}: {why}")
    return out


def pack_problems(pack: dict, folder: Path, where: str, approving=()) -> list[str]:
    """Every way `pack` breaks the standard, at once. `approving` names the refs the caller is about to approve, whose
    old approval is not judged."""
    from .scope import scope_problems
    out = []
    if pack.get("standard") != STANDARD:
        out.append(f"{where}: standard must be {STANDARD}, not {pack.get('standard')!r}")
    if not isinstance(pack.get("id"), str) or not KEBAB.match(pack["id"]):
        out.append(f"{where}: id must be kebab-case, got {pack.get('id')!r}")
    for k, what in (("name", "what the look is called"), ("styleLine", "the look in one line, which goes into every prompt")):
        if not _text(pack.get(k)):
            out.append(f"{where}: {k} is missing ({what})")
    refs = pack.get("refs")
    out += _ref_problems(refs, folder, where, approving)
    if not _text(pack.get("anchor")) or not isinstance(refs, list) or pack["anchor"] not in refs:
        out.append(f"{where}: anchor must be one of refs (the picture passed first), got {pack.get('anchor')!r}")
    pal = pack.get("palette")
    if "palette" in pack and (not isinstance(pal, dict) or not pal or not all(_texts(v) and v for v in pal.values())):
        out.append(f"{where}: palette must be an object of part to a list of colours, e.g. {{\"ground\": [\"#F6E7C5\"]}}")
    if not _texts(pack.get("rejectedPoles")):
        out.append(f"{where}: rejectedPoles must be a list of what the look is not (it may be empty)")
    if not _texts(pack.get("gate")) or not pack["gate"]:
        out.append(f"{where}: gate must list at least one thing to check in the finished picture")
    if pack.get("textPolicy") not in TEXT_POLICIES:
        out.append(f"{where}: textPolicy must be none, diegetic or furniture, got {pack.get('textPolicy')!r}")
    n = pack.get("maxElements")
    if "maxElements" in pack and (not isinstance(n, int) or isinstance(n, bool) or n < 1):
        out.append(f"{where}: maxElements must be a whole number of 1 or more, got {n!r}")
    if "anchorSubject" in pack and not _text(pack["anchorSubject"]):
        out.append(f"{where}: anchorSubject must say what the anchor shows, in words")
    if "requiredEntities" in pack and not _texts(pack["requiredEntities"]):
        out.append(f"{where}: requiredEntities must be a list of entity ids")
    if "scope" in pack:
        out += scope_problems(pack["scope"], where)
    return out


def validate_packs(root: Path) -> list[str]:
    """The packs under a universe's reference/style that name the standard. Their scope and sounds have their own checks."""
    out = []
    for pj in sorted((Path(root) / "reference" / "style").rglob("pack.json")):
        try:
            pack, folder = load(pj)
        except ValueError as e:
            out.append(f"style pack {pj.parent.relative_to(root).as_posix()}: {e}")
            continue
        if "standard" in pack:
            pack = {k: v for k, v in pack.items() if k != "scope"}
            out += pack_problems(pack, folder, f"style pack {folder.relative_to(root).as_posix()}")
    return out


def describe(pack: dict, folder: Path) -> dict:
    refs = list(dict.fromkeys(r for r in pack["refs"] if _text(r))) if isinstance(pack.get("refs"), list) else []
    states = {r: approval(folder, r)[0] for r in refs}
    notes = [] if 3 <= len(refs) <= 8 else [f"{len(refs)} picture(s): 3 to 8 hold a look best"]
    if not isinstance(pack.get("anchor"), str) or states.get(pack["anchor"]) != "blessed":
        notes.append("nobody has approved the anchor, which leads this pack's pictures in every render")
    return {"id": pack.get("id"), "problems": pack_problems(pack, folder, str(pack.get("id") or folder.name)),
            "notes": notes, "refs": states, "anchor": pack.get("anchor")}
