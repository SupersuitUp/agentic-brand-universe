"""A brand universe's `universe.json` as a checked record (SPEC §11, v0.71), held to https://standards.supersuit.co/brand-universe.

`validate` runs this for a universe that names the standard, beside the checks of every part in it. An older universe
validates as before.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .entity_standard import _day, is_person
from .pack import KEBAB, PICTURE, _inside, _plain, _text, _texts
from .register import pack_dir
from .scope import decided_problems

STANDARD = "https://hypercontext.wiki/standards/brand-universe/v1"
POLICIES = ("requires-blessing", "none-required")


def read_manifest(path: Path) -> dict:
    """`universe.json`, or a ValueError that names it."""
    try:
        man = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise ValueError(f"{path} is not valid JSON ({e})") from e
    if not isinstance(man, dict):
        raise ValueError(f"{path}: universe.json must be a JSON object")
    return man


def malformed(man: dict) -> list[str]:
    """What has the wrong JSON type. Reported first and alone, because the readers behind the other checks would crash."""
    out = []

    def want(box, key, typ, name):
        v = box.get(key)
        if v is None:
            return typ()
        if not isinstance(v, typ):
            out.append(f"{name} must be {'a list' if typ is list else 'text' if typ is str else 'an object'}")
            return typ()
        return v

    want(man, "standard", str, "standard"); want(man, "name", str, "name"); want(man, "assetRoot", str, "assetRoot")
    want(want(man, "spec", dict, "spec"), "version", str, "spec.version")
    i = want(man, "identity", dict, "identity")
    for k in ("mark", "favicon"):
        want(i, k, str, f"identity.{k}")
    for name, s in want(i, "surfaces", dict, "identity.surfaces").items():
        if name.startswith("_"):
            continue
        s = s if isinstance(s, dict) else want({"s": s}, "s", dict, f"identity.surfaces.{name}")
        want(s, "tokens", str, f"identity.surfaces.{name}.tokens")
        for role, token in want(s, "roles", dict, f"identity.surfaces.{name}.roles").items():
            want({"t": token}, "t", str, f"identity.surfaces.{name}.roles.{role}")
    want(want(i, "subjectApproval", dict, "identity.subjectApproval"), "realLivingPerson", str, "identity.subjectApproval.realLivingPerson")
    r = want(i, "register", dict, "identity.register")
    for k in ("name", "anchor", "stylePack", "anchorSubject"):
        want(r, k, str, f"identity.register.{k}")
    v = want(i, "voice", dict, "identity.voice")
    want(v, "preferTerms", list, "identity.voice.preferTerms")
    for box, key, name in ((r, "rejectedPoles", "identity.register.rejectedPoles"),
                           *((v, k, f"identity.voice.{k}") for k in ("capitalize", "oneWord", "neverDisparage"))):
        if not _texts(want(box, key, list, name)):
            out.append(f"{name} must be a list of text")
    return out


def _term_problems(terms: list) -> list[str]:
    """`voice.preferTerms`: the voice check skips an entry it cannot read, so a broken one is a rule that enforces nothing."""
    out = []
    for n, e in enumerate(terms):
        at = f"identity.voice.preferTerms[{n}]"
        if not isinstance(e, dict) or not _text(e.get("prefer")):
            out.append(f"{at} has no 'prefer', the words to use")
            continue
        avoid = [e["avoid"]] if isinstance(e.get("avoid"), str) else e.get("avoid")
        if not avoid or not _texts(avoid):
            out.append(f"{at} has no 'avoid', the words {e['prefer']!r} replaces")
            avoid = []
        exc = e["except"] if e.get("except") is not None else []
        if not _texts(exc):
            out.append(f"{at}.except must be a list of text")
            exc = []
        # Wrapped as the voice check wraps them, so a pattern that passes here is one it can use.
        for pat, whole in [*((a, rf"\b(?:{a})\b") for a in avoid), *((x, x) for x in exc)]:
            try:
                re.compile(pat, re.I); re.compile(whole, re.I)
            except (re.error, OverflowError, RecursionError) as x:
                out.append(f"{at}: the pattern {pat!r} does not compile ({x})")
        if e.get("severity") not in (None, "review", "block"):
            out.append(f"{at}.severity must be 'review' or 'block', not {e['severity']!r}")
    return out


def _pack_problem(spec: str, root: Path) -> str | None:
    if not _plain(spec):
        return "which is not a folder inside the universe"
    home = pack_dir(spec).as_posix()
    if not home.startswith("reference/style/"):
        return "which is not in reference/style, where a universe keeps its packs"
    file = _inside(root, f"{home}/pack.json")
    if file is None:
        return f"and there is no {home}/pack.json in the universe"
    try:
        pack = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return f"and {home}/pack.json is not readable JSON"
    a = pack.get("anchor") if isinstance(pack, dict) else None
    if not (_text(a) and _plain(a) and a.lower().endswith(PICTURE) and _inside(root, f"{home}/{a}")):
        return f"whose 'anchor' is {a!r}, not a picture inside the pack"
    return None


def _look_problems(reg: dict, root: Path) -> list[str]:
    out = []
    if not _text(reg.get("name")):
        out.append("identity.register.name is missing: say the look in a few words")
    spec, anchor = reg.get("stylePack"), reg.get("anchor")
    if spec and anchor:
        out.append("identity.register names two looks, 'stylePack' and 'anchor'. Keep one: a picture maker would have to guess")
    if spec and (why := _pack_problem(spec, root)):
        out.append(f"identity.register.stylePack names {spec!r}, {why}")
    if anchor:
        if not _plain(anchor) or _inside(root, anchor) is None:
            out.append(f"identity.register.anchor names {anchor!r}, which is not in the universe")
        elif not anchor.lower().endswith(PICTURE):
            out.append(f"identity.register.anchor names {anchor!r}, which is not a picture (by its ending)")
    return out


def universe_problems(man: dict, root: Path) -> list[str]:
    """Every way `universe.json` breaks the standard it names, once `malformed` finds nothing."""
    out, i = [], man.get("identity") or {}
    if man.get("standard") != STANDARD:
        out.append(f"standard must be {STANDARD}, not {man.get('standard')!r}")
    if not KEBAB.match(man.get("name") or ""):
        out.append(f"name must be kebab-case, such as lantern-tea, got {man.get('name')!r}")
    home = man.get("assetRoot")
    if home not in (None, ".") and not (_plain(home) and (Path(root) / home).is_dir()
                                       and (Path(root) / home).resolve().is_relative_to(Path(root).resolve())):
        out.append(f"assetRoot must be a folder inside the universe, got {home!r}. Leave it out when that is the universe's own folder")
    if not i:
        out.append("identity is missing")
    for k in ("mark", "favicon"):
        v = i.get(k) or ""
        if (k == "favicon" and v) or v.lower().endswith((".svg", *PICTURE)):
            if not _plain(v) or _inside(root, v) is None:
                out.append(f"identity.{k} names {v!r}, which is not in the universe")
    if i.get("register") is not None:
        out += _look_problems(i["register"], root)
    for name, surf in (i.get("surfaces") or {}).items():
        file = (surf.get("tokens") or "").partition("#")[0] if isinstance(surf, dict) and not name.startswith("_") else ""
        if file and (not _plain(file) or ((Path(root) / file).exists() and _inside(root, file) is None)):
            out.append(f"identity.surfaces.{name}.tokens names {file!r}, which is not a file inside the universe")
    ask = i.get("subjectApproval") or {}
    if ask.get("realLivingPerson") not in POLICIES:
        out.append(f"identity.subjectApproval.realLivingPerson must be one of {', '.join(POLICIES)}, got {ask.get('realLivingPerson')!r}")
    elif ask["realLivingPerson"] == "none-required":
        at, d = "identity.subjectApproval", ask.get("decided")
        out += decided_problems(d, at)
        if isinstance(d, dict) and _text(d.get("by")) and not is_person(d["by"]):
            out.append(f"{at}: decided.by is {d['by']!r}, not the name of the person who decided")
        if isinstance(d, dict) and _text(d.get("on")) and not _day(d["on"]):
            out.append(f"{at}: decided.on is not a real day, got {d['on']!r}")
    return out + _term_problems((i.get("voice") or {}).get("preferTerms") or [])
