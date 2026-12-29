"""A canon entity as a checked record (SPEC §4.1, v0.70), held to https://standards.supersuit.co/canon-entity.

A draft may be unfinished. `status: "locked"` is a claim, so it needs its proof: the pictures on disk, the details that
must never change, and a person with a day behind it. `abu check-entity <universe> <id>` checks one record and `validate`
checks every record that names the standard; an older record is left alone.
"""
from __future__ import annotations

import datetime
import json
import re
from pathlib import Path

from .model import _IDENTITY_SHEETS, IMPLEMENTATION_KINDS, Entity, setting_contract_gaps, sheet_parts
from .pack import KEBAB, PICTURE, _inside, _plain, _text, _texts

STANDARD = "https://hypercontext.wiki/standards/canon-entity/v1"
KINDS = ("character", "setting", "visual-metaphor", "prop", "motif", "group")  # what a picture can show
STATUSES = ("unlocked", "candidate", "locked")
PLACE = ("setting", "visual-metaphor")
PLATES = ("turnaround", "blueprint", "scalePlate", "blockingPlate")
FOREIGN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*:[a-z0-9]+(-[a-z0-9]+)*\Z")
# The standard's rule is "a person". These are the forms this tool knows are not one, and the list may grow. A model's
# name counts only alone or with a model word after it, because Claude, Ai and Todo are also people's names.
NOBODY = {"ai", "todo", "tbd", "tba", "fixme", "none", "nobody", "n/a", "na", "pending", "unknown", "someone", "me", "you"}
AGENT = re.compile(r"\b(autonomous|read-?back|sub-?agent|agent|bot|assistant|chatgpt|gpt[-\d]*\w*|openai|codex|copilot|deepseek)\b"
                   r"|^\s*(claude|gemini)[-\s]*($|\d|code\b|opus\b|sonnet\b|haiku\b|fable\b|neon\b|pro\b|flash\b|ultra\b|ai\b)"
                   r"|^\s*todo\s*[-:]", re.I)


def is_person(v) -> bool:
    """A name that is not a placeholder or an agent's. It cannot prove the person looked; it stops a record that says nobody did."""
    return _text(v) and any(c.isalpha() for c in v) and v.strip().lower() not in NOBODY and not AGENT.search(v)


def _day(v) -> bool:
    """A real YYYY-MM-DD, or a real date and time."""
    try:
        return _text(v) and len(v) >= 10 and v[4] == "-" and bool(datetime.datetime.fromisoformat(v))
    except ValueError:
        return False


def malformed(raw: dict) -> list[str]:
    """What has the wrong JSON type. Reported first and alone, because no other rule can be read off such a record."""
    out = []

    def want(box, key, typ, name, null=False):
        if key not in box or (null and box[key] is None):
            return typ()
        if not isinstance(box[key], typ):
            out.append(f"{name} must be {'a list' if typ is list else 'text' if typ is str else 'an object'}")
            return typ()
        return box[key]

    def texts(box, key, name):
        if not _texts(want(box, key, list, name)):
            out.append(f"{name} must hold only text")

    def slots(box, key, name):
        for k, v in want(box, key, dict, name).items():
            if isinstance(v, dict):
                want(v, "path", str, f"{name}.{k}.path", True); want(v, "role", str, f"{name}.{k}.role", True)
            elif v is not None and not isinstance(v, str):
                out.append(f"{name}.{k} must be a path, or null for a picture not made yet")

    for k in ("standard", "id", "kind", "status", "lifecycle"):
        want(raw, k, str, k)
    s = want(raw, "structured", dict, "structured")
    slots(s, "sheets", "structured.sheets")
    want(s, "sheetAliases", dict, "structured.sheetAliases", True)
    for k in ("requiredForRender", "requiredForRenderOnLock", "invariants"):
        texts(s, k, f"structured.{k}")
    for name, look in want(s, "altLooks", dict, "structured.altLooks", True).items():
        w = f"structured.altLooks.{name}"
        if not isinstance(look, dict):
            out.append(f"{w} must be an object")
            continue
        slots(look, "sheets", f"{w}.sheets")
        for k in ("keepSheets", "dropSheets", "supersedes", "invariants", "photoStack"):
            texts(look, k, f"{w}.{k}")
        want(look, "anchorPhoto", str, f"{w}.anchorPhoto", True)
    impl = want(s, "implementation", dict, "structured.implementation", True)
    for k in ("kind", "path", "repo", "compareAgainst", "reason"):
        want(impl, k, str, f"structured.implementation.{k}", True)
    c = want(raw, "contract", dict, "contract")
    for k in PLATES + ("map", "blocking", "dressing", "blueprintWaived"):
        want(c, k, str, f"contract.{k}", True)
    texts(c, "emptyPlates", "contract.emptyPlates")
    n = c.get("emptyPlatesExpected")
    if n is not None and (type(n) is not int or n < 1):
        out.append("contract.emptyPlatesExpected must be a whole number of 1 or more")
    who = want(raw, "authority", dict, "authority")
    for k in ("lockedBy", "lockedOn"):
        want(who, k, str, f"authority.{k}", True)
    a = want(raw, "archived", dict, "archived", True)
    for k in ("supersededBy", "on", "reason"):
        want(a, k, str, f"archived.{k}", True)
    for box, name in ((raw, "realPerson"), (s, "structured.realPerson")):
        rp = want(box, "realPerson", dict, name, True)
        ok = want(rp, "approval", dict, f"{name}.approval")
        for k in ("state", "by", "on"):
            want(ok, k, str, f"{name}.approval.{k}", True)
        texts(rp, "photoStack", f"{name}.photoStack")
    return out


def pictures(raw: dict) -> list[tuple[str, str]]:
    """Every `(where, path)` this record names for a renderer. An empty slot is a picture not made yet."""
    s, c = raw.get("structured") or {}, raw.get("contract") or {}
    got = [(f"sheets.{k}", v) for k, v in (s.get("sheets") or {}).items()]
    for look, v in (s.get("altLooks") or {}).items():
        got += [(f"altLooks.{look}.{k}", p) for k, p in (v.get("sheets") or {}).items()]
        got.append((f"altLooks.{look}.anchorPhoto", v.get("anchorPhoto")))
    got += [(f"contract.{k}", c.get(k)) for k in PLATES]
    got += [("contract.emptyPlates", p) for p in c.get("emptyPlates") or []]
    got.append(("implementation", Entity.from_dict(raw).implementation_image()))
    got = [(w, sheet_parts(v)[0]) for w, v in got]
    return [(w, p) for w, p in got if p]


def _picture_problem(w: str, p: str, root: Path) -> str | None:
    if not _plain(p):
        return f"{w} names {p!r}, which is not a plain path inside the universe such as reference/mira/face.png"
    if not p.lower().endswith(PICTURE):
        return f"{w} names {p!r}, which is not a picture (by its ending)"
    if _inside(root, p) is None:
        return f"{w} names {p!r}, which is not in the universe (missing, or a link to outside it)"
    return None


def _photo_problem(w: str, p: str, root: Path) -> str | None:
    """A photograph, or a folder with at least one in it."""
    if _plain(p) and not (Path(root) / p).exists():
        return f"{w} names {p!r}, which is not in the universe"
    if _plain(p) and (Path(root) / p).is_dir():
        inside = [f for f in sorted((Path(root) / p).iterdir()) if f.suffix.lower() in PICTURE]
        if not inside:
            return f"{w} names the folder {p!r}, which has no pictures in it"
        return next((x for x in (_picture_problem(w, f"{p}/{f.name}", root) for f in inside) if x), None)
    return _picture_problem(w, p, root)


def _drawn_elsewhere(e: Entity) -> bool:
    """Something real already draws it (§4.1.1): code with a picture to compare against, a generator or a finished file."""
    m = e.implementation() or {}
    return (m.get("kind") in IMPLEMENTATION_KINDS - {"none"} and _text(m.get("path"))
            and (m["kind"] != "component" or _text(m.get("compareAgainst"))))


def lock_gaps(raw: dict, subject_approval: str | None = None) -> list[str]:
    """What `locked` still lacks, from the record alone. Empty means the claim holds, once its pictures are on disk."""
    from .authoring import required_set_for
    e, out = Entity.from_dict(raw), []
    s, a = e.structured, raw.get("authority") or {}
    if not s.get("invariants"):
        out.append("structured.invariants is empty: say what must never change")
    if not is_person(a.get("lockedBy")):
        out.append(f"authority.lockedBy is {a.get('lockedBy')!r}, not the name of the person who approved it")
    if not _day(a.get("lockedOn")):
        out.append("authority.lockedOn is not a real YYYY-MM-DD day")
    if e.kind in PLACE:
        out += [f"contract.{g}" for g in setting_contract_gaps(raw.get("contract") or {}, e.kind)]
    elif e.kind == "character" or not _drawn_elsewhere(e):
        try:
            least = required_set_for(raw, e.kind)
        except ValueError as err:
            least = []
            out.append(str(err))
        # An entity argued across states leaves requiredForRender empty and names them all in requiredForRenderOnLock (§12).
        always = s.get("requiredForRender") or []
        if not s.get("requiredForRenderOnLock"):
            if not always:
                out.append("structured.requiredForRender is empty: name the pictures every render needs")
            out += [f"structured.requiredForRender leaves out {k!r}, so a render would not be given it" for k in least if always and k not in always]
        out += [f"structured.sheets has no picture for {k!r}, which a locked {e.kind} needs" for k in least if not e.sheet_path(k)]
    if e.kind == "character":
        for name in s.get("altLooks") or {}:
            if not _IDENTITY_SHEETS & set(e.look_sheets(name)):
                out.append(f"altLooks.{name} has no picture of the face: add 'face-neutral' to its keepSheets, or give it its own")
    rp = e.real_person
    if rp and subject_approval != "none-required":
        ok = rp.get("approval") or {}
        if not (ok.get("state") == "approved" and is_person(ok.get("by")) and _day(ok.get("on"))):
            out.append("realPerson.approval is not 'approved' with a name in 'by' and a day in 'on': the person has not said yes")
    return out


def settle_status(raw: dict, root=None, subject_approval: str | None = None) -> list[str]:
    """After a picture is locked in: `locked` when the proof is all there, `unlocked` when a locked record lost it. A
    candidate waits for a decision, and only a person ends that. Returns what is missing."""
    gaps = malformed(raw) or lock_gaps(raw, subject_approval)
    if root and not gaps:
        gaps = [q for w, p in pictures(raw) if (q := _picture_problem(w, p, Path(root)))]
    if not gaps and raw.get("status") != "candidate":
        raw["status"] = "locked"
    elif gaps and raw.get("status") == "locked":
        raw["status"] = "unlocked"
    return gaps


def entity_problems(raw: dict, root: Path, stem: str, ids: dict, subject_approval: str | None = None) -> list[str]:
    """Every way one record breaks the standard. `ids` maps each id in the universe to the files that declare it."""
    where = raw.get("id") if _text(raw.get("id")) else stem
    bad = malformed(raw)
    if bad:
        return [f"{where}: {p}" for p in bad]
    out = []
    if raw.get("standard") != STANDARD:
        out.append(f"standard must be {STANDARD}, not {raw.get('standard')!r}")
    if not KEBAB.match(raw.get("id") or ""):
        out.append(f"id must be kebab-case, got {raw.get('id')!r}")
    if raw.get("id") != stem:
        out.append(f"the file is {stem}.json and its id is {raw.get('id')!r}; one name for both, so no record hides another")
    others = [f for f in ids.get(raw.get("id"), []) if f != f"{stem}.json"]
    if others:
        out.append(f"{', '.join(others)} declares the same id, and only one of them would be used")
    if raw.get("kind") not in KINDS:
        out.append(f"kind must be one of {', '.join(KINDS)}, got {raw.get('kind')!r}")
    if raw.get("status") not in STATUSES:
        out.append(f"status must be one of {', '.join(STATUSES)}, got {raw.get('status')!r}")
    e, s = Entity.from_dict(raw), raw.get("structured") or {}
    if raw.get("kind") in KINDS and raw["kind"] not in PLACE and not isinstance(s.get("requiredForRender"), list):
        out.append("structured.requiredForRender must be a list, empty until a picture is ready")
    out += [f"structured.requiredForRender names {k!r}, which has no picture in sheets" for k in s.get("requiredForRender") or [] if not e.sheet_path(k)]
    for name, look in (s.get("altLooks") or {}).items():
        out += [f"altLooks.{name}.keepSheets names {k!r}, which has no picture in sheets" for k in look.get("keepSheets") or [] if not e.sheet_path(k)]
        out += [q for p in look.get("photoStack") or [] if (q := _photo_problem(f"altLooks.{name}.photoStack", p, root))]
    out += [q for w, p in pictures(raw) if (q := _picture_problem(w, p, root))]
    out += [q for p in (e.real_person or {}).get("photoStack") or [] if (q := _photo_problem("realPerson.photoStack", p, root))]
    if subject_approval != "none-required" and ((e.real_person or {}).get("approval") or {}).get("state") == "none-required":
        out.append("realPerson.approval is 'none-required', and only the universe can say that, for everybody in it")
    if raw.get("lifecycle") == "archived":
        a = raw.get("archived") or {}
        if not _text(a.get("reason")):
            out.append("archived.reason does not say why")
        if not _day(a.get("on")):
            out.append("archived.on is not a real YYYY-MM-DD day")
        to = a.get("supersededBy")
        if to and (to == raw.get("id") or not (to in ids or FOREIGN.match(to))):
            out.append(f"archived.supersededBy names {to!r}, which is not another record in this universe")
    if raw.get("status") == "locked" and raw.get("kind") in KINDS:
        out += [f"locked, but {g}" for g in lock_gaps(raw, subject_approval)]
    return [f"{where}: {p}" for p in out]


def _records(folder: Path) -> tuple[dict, dict]:
    """`({file name: record}, {id: [file names]})`, from the files, because the store keeps one record per id."""
    raws, ids = {}, {}
    for f in sorted(folder.glob("*.json")):
        try:
            raw = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue  # loading the universe names an unreadable file
        if isinstance(raw, dict):
            raws[f.name] = raw
            if _text(raw.get("id")):
                ids.setdefault(raw["id"], []).append(f.name)
    return raws, ids


def malformed_records(folder: Path) -> list[str]:
    """Records that name the standard and have the wrong shape. `validate` reports these before it reads anything else."""
    raws, _ = _records(folder)
    return [f"{n}: {p}" for n, raw in raws.items() if "standard" in raw for p in malformed(raw)]


def validate_entities(store) -> list[str]:
    raws, ids = _records(store.dir / "canon" / "entities")
    return [f"{n}: {p}" for n, raw in raws.items() if "standard" in raw
            for p in entity_problems(raw, store.asset_root, n[:-5], ids, store.subject_approval)]


def describe(universe, eid: str) -> dict:
    """One record, read without its neighbours having to be sound. ValueError when it cannot be read."""
    root = Path(universe).expanduser()
    try:
        man = json.loads((root / "universe.json").read_text(encoding="utf-8"))
        if not isinstance(man, dict) or "/" in eid or "\\" in eid:
            raise ValueError("not a universe, or not an id")
        raws, ids = _records(root / "canon" / "entities")
        raw = raws[f"{eid}.json"]
    except (OSError, ValueError, KeyError) as e:
        raise ValueError(f"no readable record '{eid}' in {root} ({e})")
    assets = Path(man.get("assetRoot") or ".")
    assets = assets if assets.is_absolute() else (root / assets).resolve()
    policy = ((man.get("identity") or {}).get("subjectApproval") or {}).get("realLivingPerson")
    problems, notes, made = entity_problems(raw, assets, eid, ids, policy), [], []
    if not malformed(raw):
        problems += [p for p in Entity.from_dict(raw).validate(subject_approval=policy) if p not in problems]
        made = list(dict.fromkeys(p for w, p in pictures(raw) if not _picture_problem(w, p, assets)))
        if raw.get("status") != "locked" and raw.get("kind") in KINDS:
            notes += [f"before it can be locked: {g}" for g in lock_gaps(raw, policy)]
    with_recipe = sum(1 for p in made if (assets / (p + ".recipe.json")).is_file())
    return {"id": raw.get("id"), "kind": raw.get("kind"), "status": raw.get("status"), "problems": problems, "notes": notes,
            "pictures": len(made), "withRecipe": with_recipe}
