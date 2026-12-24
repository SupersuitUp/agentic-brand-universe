"""The sound palette (SPEC §13.3, v0.66): a universe's saved SOUNDS, as a validated record.

A generated sound cannot be recovered from its prompt: the same prompt makes a different sound
every time. So a sound is a saved FILE inside the universe, bound to its record by digest, with
the prompt and settings that made it kept beside it as history rather than as a way to get it back.

The record is built like the golden lines (§13.2) and shares their machinery: named approvers, a
yes with who, when and in what words, candidate / golden / retired, one writer that validates and
rolls back. That part is imported from `lines.py`, never copied. What is new here is only what a
sentence does not have: a file, a role, a tone, a volume, how it was made, and a lookup.

What `validate` holds: the file is on disk, under the universe, with the recorded bytes, for
retired sounds too (a sound is retired, never deleted); a Style Pack's `sounds` names only sounds
the palette holds. Which works used a sound is one fact kept in one place: a work inside the
universe says it in its own work.json `sounds`; a work that lives elsewhere is in `usedIn`.

Earned by issue #67: two narrated videos for one brand could not share an intro sound.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from .lines import (ID, STATUSES, Kept, LineError, _check_decided, _check_instead, _date, _loops, _put, _str,
                    find, lines_of, records)

KIND = "sounds"
DEFAULT_FILE = "canon/craft/brand-sounds.json"
FOLDER = "reference/sounds"
ROLES = ("intro", "outro", "transition", "check", "error", "celebration")   # a brand may add its own
SUFFIXES = (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac")
ADJUSTABLE = ("volume", "tone", "role")
OUTSIDE = re.compile(r"^[^\s:]+:\S.*$")   # <repo>:<path>, a work this universe does not hold

SOUNDS = Kept(KIND, "sound", DEFAULT_FILE, lambda root, craft: validate_sounds(root, craft))


def sounds_of(craft: dict) -> list[dict]:
    return [s for r in records(craft, KIND) for s in lines_of(r, KIND) if isinstance(s, dict)]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _kebab(v: Any) -> bool:
    return isinstance(v, str) and bool(ID.match(v))


def _volume(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v <= 1


def _made(m: Any) -> bool:
    if not isinstance(m, dict):
        return False
    return _str(m.get("source")) or (_str(m.get("prompt")) and isinstance(m.get("settings"), dict) and bool(m["settings"]))


def _check_file(root: Path, where: str, s: dict) -> list[str]:
    rel = s.get("file")
    if not (_str(rel) and Path(rel).suffix.lower() in SUFFIXES):
        return [f"{where}: file must be an audio file ({', '.join(SUFFIXES)}) inside the universe, got {rel!r}"]
    path = (Path(root) / rel).resolve()
    if not path.is_relative_to(Path(root).resolve()):
        return [f"{where}: file {rel} is outside the universe; the saved sound lives inside it"]
    if not path.is_file():
        return [f"{where}: file {rel} is not on disk; its prompt cannot make it again, so restore the file "
                f"(a sound is retired, never deleted)"]
    if s.get("sha256") != digest(path):
        return [f"{where}: {rel} is not the sound that was saved (its bytes do not match sha256); "
                f"restore it, or save the new one as its own sound"]
    return []


def _check_history(where: str, s: dict) -> list[str]:
    hist = s.get("history", [])
    ok = isinstance(hist, list) and all(
        isinstance(h, dict) and isinstance(h.get("was"), dict) and h["was"] and set(h["was"]) <= set(ADJUSTABLE)
        and _date(h.get("replacedOn")) and _str(h.get("replacedBy")) for h in hist)
    return [] if ok else [f"{where}: history must be a list of {{was: {{{' | '.join(ADJUSTABLE)}}}, replacedOn, replacedBy}}"]


def validate_sounds(root: Path, craft: dict) -> list[str]:
    """Every defect across every sounds record; empty when there are none (sounds are optional)."""
    recs = records(craft, KIND)
    out: list[str] = []
    status_of: dict[str, Any] = {}
    home: dict[str, Any] = {}
    nxt: dict[str, str] = {}
    roles = set(ROLES)
    for r in recs:
        for s in lines_of(r, KIND):
            if not isinstance(s, dict):
                continue
            if _kebab(s.get("role")):
                roles.add(s["role"])
            if isinstance(s.get("id"), str) and s["id"] not in status_of:
                status_of[s["id"]] = s.get("status")
                home[s["id"]] = r.get("id", "?")
                if s.get("status") == "retired" and isinstance(s.get("instead"), str):
                    nxt[s["id"]] = s["instead"]
    seen: dict[str, Any] = {}
    bytes_of: dict[str, Any] = {}
    for r in recs:
        rid = r.get("id", "?")
        approvers = r.get("approvers")
        if not (isinstance(approvers, list) and approvers and all(_str(a) for a in approvers)):
            out.append(f"sounds {rid}: 'approvers' must list at least one person whose yes makes a sound golden")
            approvers = []
        if not isinstance(r.get(KIND), list):
            out.append(f"sounds {rid}: needs a 'sounds' list (it may be empty)")
            continue
        for i, s in enumerate(r[KIND]):
            if not isinstance(s, dict):
                out.append(f"sounds {rid}: sound #{i} must be an object")
                continue
            sid = s.get("id")
            where = f"sounds {rid} sound '{sid}'" if sid else f"sounds {rid} sound #{i}"
            if not _kebab(sid):
                out.append(f"{where}: id must be kebab-case")
            elif sid in seen:
                out.append(f"{where}: id is already used in sounds {seen[sid]}")
            else:
                seen[sid] = rid
                if sid in roles:
                    out.append(f"{where}: id is also a role, so a lookup could not tell which was meant; name the sound itself")
            if not _str(s.get("name")):
                out.append(f"{where}: 'name' is missing")
            if not _kebab(s.get("role")):
                out.append(f"{where}: role must be one of {', '.join(ROLES)}, or the brand's own kebab-case role, got {s.get('role')!r}")
            if not _kebab(s.get("tone")):
                out.append(f"{where}: tone must be one kebab-case tag (warm, professional, comedic, ...), got {s.get('tone')!r}")
            if not _volume(s.get("volume")):
                out.append(f"{where}: volume must be a number above 0 and up to 1 (the default under narration; "
                           f"1 is the file's own level), got {s.get('volume')!r}")
            if not _made(s.get("made")):
                out.append(f"{where}: 'made' must hold the prompt and the settings that made it, or, for a sound "
                           f"that was not generated, a source saying where it came from")
            out += _check_file(root, where, s)
            out += _check_history(where, s)
            used = s.get("usedIn", [])
            if not (isinstance(used, list) and all(isinstance(u, str) and OUTSIDE.match(u) for u in used)):
                out.append(f"{where}: usedIn must list works outside this universe as <repo>:<path>; "
                           f"a work inside it names its sounds in its own work.json")
            status = s.get("status")
            if status not in STATUSES:
                out.append(f"{where}: status must be one of {', '.join(STATUSES)}, got {status!r}")
            if status in ("golden", "retired"):
                out += _check_decided(where, s, approvers, "sound")
            elif status == "candidate" and s.get("decided") is not None:
                out.append(f"{where}: a candidate carries no 'decided'; a person's yes makes it golden (abu sound-bless)")
            if status == "retired":
                out += _check_instead(where, s, status_of, "sound")
            elif _str(s.get("sha256")):
                if s["sha256"] in bytes_of:
                    out.append(f"{where}: has the same file contents as sound '{bytes_of[s['sha256']]}'; one file is one sound")
                else:
                    bytes_of[s["sha256"]] = sid
    for loop in _loops(nxt):
        out.append(f"sounds {home[loop[0]]} sound '{loop[0]}': instead chain loops: {' -> '.join(loop)}")
    return out


def validate_pack_sounds(root: Path, craft: dict) -> list[str]:
    """A Style Pack's `sounds` ({role: sound id}, §4.7) names only sounds the palette holds."""
    held = {s["id"] for s in sounds_of(craft) if isinstance(s.get("id"), str)}
    out: list[str] = []
    for pj in sorted((Path(root) / "reference" / "style").rglob("pack.json")):
        try:
            pack = json.loads(pj.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(pack, dict) or "sounds" not in pack:
            continue
        where = pj.parent.relative_to(root).as_posix()
        got = pack["sounds"]
        if not isinstance(got, dict):
            out.append(f"{where}: sounds must be an object of role to sound id, e.g. {{\"intro\": \"warm-sting\"}}")
            continue
        for role, sid in got.items():
            if not _kebab(role):
                out.append(f"{where}: sounds has the role {role!r}; a role is kebab-case")
            if not isinstance(sid, str) or sid not in held:
                out.append(f"{where}: sounds.{role} names {sid!r}, which is not in the universe's sound palette "
                           f"(`abu sounds <universe>` lists it, `abu sound-add` saves one)")
    return out


def works_using(root: Path) -> dict[str, list[str]]:
    """Sound id -> the works inside the universe whose work.json `sounds` names it."""
    out: dict[str, list[str]] = {}
    for _, work in _works(root):
        named = work.get("sounds")
        for sid in dict.fromkeys(x for x in named if isinstance(x, str)) if isinstance(named, list) else ():
            out.setdefault(sid, []).append(str(work.get("id")))
    return out


def _works(root: Path) -> list[tuple[Path, dict]]:
    out = []
    for f in sorted((Path(root) / "works").glob("*/work.json")):
        try:
            got = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(got, dict):
            out.append((f, got))
    return out


def listing(root: Path, craft: dict) -> list[dict]:
    """Every sound as recorded, with `usedIn` completed by the works inside the universe and `path`
    the file's place on this machine."""
    inside = works_using(root)
    out = []
    for s in sounds_of(craft):
        used = s.get("usedIn") if isinstance(s.get("usedIn"), list) else []
        out.append({**s, "usedIn": [*used, *inside.get(str(s.get("id")), [])],
                    "path": str((Path(root) / str(s.get("file"))).resolve())})
    return out


def lookup(root: Path, craft: dict, query: str, tone: str | None = None, pack: str | None = None) -> dict:
    """The ONE lookup: {query, found, matches, note}. By id, by role, then by name.

    One sound is returned only when one is meant. Approved sounds are preferred to candidates, a
    candidate is still returned (reuse beats a new roll) with a note, a retired sound leads to the
    one that replaced it, and several equals are listed for a person or a pack to choose between."""
    every = listing(root, craft)
    by_id = {s["id"]: s for s in every if isinstance(s.get("id"), str)}
    notes: list[str] = []
    if pack:
        named = _pack_choice(root, pack).get(query)
        if named:
            notes.append(f"pack '{pack}' names '{named}' for {query}")
            query_id = named
        else:
            query_id = query
    else:
        query_id = query

    def done(found, matches):
        if found and not Path(found["path"]).is_file():
            notes.append(f"'{found['id']}' is recorded but its file {found.get('file')} is not on disk")
            found = None
        if found and found.get("status") == "candidate":
            notes.append(f"nobody has approved '{found['id']}' yet (abu sound-bless)")
        return {"query": query, "found": found, "matches": matches, "note": "; ".join(notes)}

    if query_id in by_id:
        s, seen = by_id[query_id], set()
        while s.get("status") == "retired":
            seen.add(s["id"])
            nxt = s.get("instead")
            if not isinstance(nxt, str) or nxt in seen or nxt not in by_id:
                notes.append(f"'{s['id']}' is retired and nothing replaces it: {s.get('insteadNote') or 'no reason recorded'}")
                return done(None, [])
            notes.append(f"'{s['id']}' is retired; use '{nxt}'")
            s = by_id[nxt]
        return done(s, [s])
    live = [s for s in every if s.get("status") != "retired" and (tone is None or s.get("tone") == tone)]
    hits = [s for s in live if s.get("role") == query] or \
           [s for s in live if str(s.get("name", "")).casefold() == query.casefold()]
    hits = [s for s in hits if s.get("status") == "golden"] or hits
    return done(hits[0] if len(hits) == 1 else None, hits)


def _pack_choice(root: Path, spec: str) -> dict:
    from .register import pack_dir
    pj = Path(root) / pack_dir(spec) / "pack.json"
    try:
        got = json.loads(pj.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise LineError(f"no Style Pack to read at {pj}") from e
    named = got.get("sounds") if isinstance(got, dict) else None
    return named if isinstance(named, dict) else {}


# --- the writers -------------------------------------------------------------------------------

def new_record(approvers: list[str], id: str = "brand-sounds") -> dict:
    if not approvers:
        raise LineError("this universe has no sounds record yet, so name who can make a sound golden: "
                        "--approver \"Full Name\" (repeat it for each person)")
    return {"id": id, "kind": KIND, "name": "The brand's sound palette",
            "summary": "Every saved sound of the brand: the file, how it was made, its role, tone and volume "
                       "under narration, and who approved it. SPEC §13.3.",
            "approvers": list(approvers), KIND: []}


def made(prompt: str | None, settings: list[str], source: str | None) -> dict:
    """How the sound was made, from the flags: a prompt with its settings, or a source."""
    if source is not None:
        if prompt is not None or settings or not _str(source):
            raise LineError("--source is for a sound that was not generated; it does not go with --prompt or --setting")
        return {"source": source}
    if not (_str(prompt) and settings):
        raise LineError("say how the sound was made: --prompt with at least one --setting key=value (the model, the "
                        "seconds, ...), or --source \"where it came from\" for a sound that was not generated")
    got: dict[str, Any] = {}
    for pair in settings:
        key, eq, value = pair.partition("=")
        if not (eq and key.strip() and value.strip()):
            raise LineError(f"--setting takes key=value, got {pair!r}")
        try:
            got[key.strip()] = json.loads(value)
        except ValueError:
            got[key.strip()] = value
    return {"prompt": prompt, "settings": got}


def add(root: Path, rec: dict, *, id: str, name: str, role: str, tone: str, volume: float, src: Path,
        made: dict, decided: dict | None = None) -> tuple[dict, Path | None]:
    """A new sound, its bytes copied into the universe. Returns it and the file this call created
    (None when the sound was already sitting in the folder), which the caller removes if the
    record is then refused."""
    if not _kebab(id):
        raise LineError(f"a sound's id is kebab-case, got {id!r}")
    if any(isinstance(s, dict) and s.get("id") == id for s in lines_of(rec, KIND)):
        raise LineError(f"{rec.get('id')} already has a sound '{id}'; a different take is a new sound, and then "
                        f"`abu sound-retire {id} --instead <the new one>`")
    src = Path(src)
    if src.suffix.lower() not in SUFFIXES or not src.is_file():
        raise LineError(f"--file must be an audio file on disk ({', '.join(SUFFIXES)}), got {src}")
    data = src.read_bytes()
    if not data:
        raise LineError(f"{src} is empty")
    folder = Path(root).resolve() / FOLDER
    created = None
    if src.resolve().parent == folder.resolve():
        dest = folder / src.resolve().name
    else:
        dest = folder / f"{id}{src.suffix.lower()}"
        if dest.exists():
            raise LineError(f"{FOLDER}/{dest.name} already exists and is not overwritten; give this sound another id, "
                            f"or pass that file itself as --file")
        folder.mkdir(parents=True, exist_ok=True)
        _put(dest, data)
        created = dest
    sound = {"id": id, "name": name, "role": role, "tone": tone, "status": "golden" if decided else "candidate",
             "file": f"{FOLDER}/{dest.name}", "sha256": hashlib.sha256(data).hexdigest(), "volume": volume, "made": made}
    if decided:
        sound["decided"] = dict(decided)
    rec.setdefault(KIND, []).append(sound)
    return sound, created


def adjust(rec: dict, sid: str, changes: dict, decided: dict | None = None) -> dict:
    """A new volume, tone or role for the same file. An approved sound keeps what it was in
    `history` and takes the new yes; a candidate is simply changed, as a candidate line is."""
    s = find(rec, sid, SOUNDS)
    new = {k: v for k, v in changes.items() if v is not None and v != s.get(k)}
    if not new:
        raise LineError(f"nothing to change on sound '{sid}': pass a different --volume, --tone or --role")
    if s.get("status") == "retired":
        raise LineError(f"sound '{sid}' is retired; a retired sound is not adjusted")
    if s.get("status") == "candidate":
        if decided:
            raise LineError(f"sound '{sid}' is a candidate: adjust it without a yes, then make it golden with sound-bless")
    else:
        if not decided:
            raise LineError(f"sound '{sid}' is golden, so a change needs --by and --verbatim: whose yes, in what words")
        if not isinstance(s.setdefault("history", []), list):
            raise LineError(f"sound '{sid}' has a history the verbs cannot continue; `abu validate` says what is wrong")
        s["history"].append({"was": {k: s.get(k) for k in new}, "replacedOn": decided["on"], "replacedBy": decided["by"]})
        s["decided"] = dict(decided)
    s.update(new)
    return s


def use(root: Path, rec: dict, sid: str, work: str) -> tuple[bool, str]:
    """Record that a work used a sound, once, where the fact lives. Returns (whether the RECORD
    changed and must be written, what to say). A work inside the universe is written here."""
    s = find(rec, sid, SOUNDS)
    note = f"; note: '{sid}' is retired" if s.get("status") == "retired" else ""
    for f, got in _works(root):
        if work not in (got.get("id"), f.parent.name):
            continue
        named = got.setdefault("sounds", [])
        if not isinstance(named, list):
            raise LineError(f"works/{f.parent.name}/work.json: 'sounds' is not a list; fix it by hand")
        if sid not in named:
            named.append(sid)
            try:
                _put(f, (json.dumps(got, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
            except OSError as e:
                raise LineError(f"works/{f.parent.name}/work.json could not be written ({e})") from e
        return False, f"work '{work}' uses sound '{sid}'  (works/{f.parent.name}/work.json){note}"
    if not OUTSIDE.match(work):
        raise LineError(f"no work '{work}' in this universe (works/*/work.json); for a work that lives elsewhere "
                        f"pass --work <repo>:<path>")
    used = s.setdefault("usedIn", [])
    if not isinstance(used, list):
        raise LineError(f"sound '{sid}': usedIn is not a list; fix the record by hand")
    said = f"'{work}' uses sound '{sid}'{note}"
    if work in used:
        return False, said
    used.append(work)
    return True, said
