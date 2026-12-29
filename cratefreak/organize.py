"""Organizza: copy or move tracks into folders named after their tags, in a folder other
than the source. "{genre}/{artist}" -> Destination/House/Kerri Chandler/<file>.

Folders come from the tags that are in the file now (what Applica wrote), never from
changes still in the preview. A track without the tag goes into "No genre" (etc., in the
interface language). Nothing is ever overwritten: a name already taken becomes "Name (2)". The last Organize
can be undone: copies are removed, moved files go back where they were.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import rules, tokens
from .formats import TagState
from .i18n import N_, T

# {token}: field of the file, in English or Italian (tokens.py). "initial" and "format" are made from the file.
TOKENS = ("genre", "artist", "label", "year", "key", "bpm", "album", "remixer", "catalog", "initial", "format")
# folder of the tracks without that field (English; translated when the folders are made)
MISSING = {"genre": N_("No genre"), "artist": N_("No artist"), "label": N_("No label"),
           "year": N_("No year"), "key": N_("No key"), "bpm": N_("No BPM"), "album": N_("No album"),
           "remixer": N_("No remixer"), "catalog": N_("No catalog"), "_initial": N_("No artist"),
           "_format": N_("Other")}
PRESETS = [                  # names translated and tokens localized when shown
    {"name": N_("Genre"), "pattern": "{genre}"},
    {"name": N_("Artist"), "pattern": "{artist}"},
    {"name": N_("Genre › Artist"), "pattern": "{genre}/{artist}"},
    {"name": N_("Label › Year"), "pattern": "{label}/{year}"},
    {"name": "Key", "pattern": "{key}"},
    {"name": N_("Year"), "pattern": "{year}"},
]
DEFAULT_PATTERN = "{genre}"


def _field(tok: str) -> str:
    canon = tokens.canonical(tok)
    if canon not in TOKENS:
        raise ValueError(T("{token} is not a field: use {fields}", token="{%s}" % tok.strip(),
                           fields=tokens.braced(TOKENS)))
    return tokens.FIELDS[canon]


def missing_name(field: str) -> str:
    return T(MISSING[field])


def presets() -> list[dict]:
    """The ready-made schemas in the interface language."""
    return [{"name": T(p["name"]), "pattern": tokens.localize(p["pattern"])} for p in PRESETS]
MAX_LEVELS = 5
_BAD = re.compile(r'[/:\\\x00-\x1f"*?<>|]')
_TOKEN = re.compile(r"\{([^{}]*)\}")


def check_pattern(pattern: str) -> list[str]:
    """The levels of "{genre}/{artist}", or ValueError with a message for the user."""
    levels = [p.strip() for p in (pattern or "").replace("\\", "/").split("/") if p.strip()]
    example = tokens.braced(["genre"])
    if not levels:
        raise ValueError(T("choose at least one field, e.g. {example}", example=example))
    if len(levels) > MAX_LEVELS:
        raise ValueError(T("{n} folder levels at most", n=MAX_LEVELS))
    for lv in levels:
        toks = _TOKEN.findall(lv)
        if not toks:
            raise ValueError(T("“{level}” has no field: use for example {example}", level=lv, example=example))
        for t in toks:
            _field(t)
    return levels


def _value(state: TagState | None, path: Path, name: str) -> str:
    if name == "_format":
        return (state.fmt if state else path.suffix[1:]).upper()
    f = state.fields if state else {}
    if name == "_initial":
        a = rules.clean_text(f.get("artist", ""))
        if not a:
            return ""
        a = re.sub(r"^(the|il|lo|la|i|gli|le)\s+", "", a, flags=re.I) or a
        c = a[0].upper()
        return c if c.isalpha() else "#"
    v = rules.clean_text(f.get(name, ""))
    if name == "year":
        m = re.search(r"\d{4}", v)
        return m.group(0) if m else ""
    if name == "bpm":
        try:
            return str(round(float(v.replace(",", ".")))) if v else ""
        except ValueError:
            return ""
    return v


def _segment(text: str) -> str:
    """A folder name that every disk accepts: no / : etc., no leading dot, not too long."""
    s = _BAD.sub("-", text)
    s = re.sub(r"\s+", " ", s).strip().lstrip(".").strip(" .")
    return s[:120].rstrip(" .")


def folders_for(state: TagState | None, path: Path, levels: list[str]) -> tuple[list[str], list[str]]:
    """(folder names, fields missing). A missing field becomes "No genre" etc."""
    out, missing = [], []
    for lv in levels:
        def sub(m):
            name = _field(m.group(1))
            v = _value(state, path, name)
            if not v:
                missing.append(name)
                return missing_name(name)
            return v
        out.append(_segment(_TOKEN.sub(sub, lv)) or missing_name("_format"))
    return out, missing


def check_dest(dest: str | Path, source: Path | None) -> Path:
    if not str(dest or "").strip():
        raise ValueError(T("choose the destination folder"))
    d = Path(dest).expanduser()
    if not d.is_absolute():
        raise ValueError(T("the destination must be a full path"))
    if source is not None:
        s = source.resolve()
        r = d.resolve() if d.exists() else d
        if r == s or s in r.parents:
            raise ValueError(T("the destination must be outside the source folder"))
    return d


def _existing_child(parent: Path, name: str, cache: dict) -> str:
    """The spelling of a folder already there with the same name in another case
    ("house" when "House" exists): on a Mac they are the same folder anyway."""
    if parent not in cache:
        try:
            cache[parent] = {p.name.casefold(): p.name for p in parent.iterdir() if p.is_dir()}
        except OSError:
            cache[parent] = {}
    return cache[parent].get(name.casefold(), name)


@dataclass
class Move:
    src: Path
    dest: Path
    folders: list[str]
    missing: list[str]
    renamed: bool = False       # name already taken: "Name (2)"


@dataclass
class Plan:
    dest_root: Path
    moves: list[Move] = field(default_factory=list)

    def tree(self) -> list[dict]:
        """[{"name", "count", "children": [...]}], folders sorted, count = tracks inside."""
        root: dict = {}
        for m in self.moves:
            node = root
            for i, name in enumerate(m.folders):
                n = node.setdefault(name, {"count": 0, "kids": {}})
                n["count"] += 1
                node = n["kids"]

        last = {missing_name(f) for f in MISSING}      # "No genre", "Other": at the bottom

        def out(d):
            return [{"name": k, "count": v["count"], "children": out(v["kids"])}
                    for k, v in sorted(d.items(), key=lambda kv: (kv[0] in last, kv[0].casefold()))]
        return out(root)

    def summary(self) -> dict:
        miss: dict[str, int] = {}
        for m in self.moves:
            for f in set(m.missing):
                miss[missing_name(f)] = miss.get(missing_name(f), 0) + 1
        ren = [m for m in self.moves if m.renamed]
        return {"total": len(self.moves), "tree": self.tree(),
                "folders": len({tuple(m.folders[:i + 1]) for m in self.moves for i in range(len(m.folders))}),
                "missing": [{"label": k, "count": v} for k, v in sorted(miss.items(), key=lambda kv: -kv[1])],
                "renamed": len(ren),
                "renamed_examples": [f"{'/'.join(m.folders)}/{m.dest.name}" for m in ren[:4]]}


def _inside_already(dest_root: Path, names: list[str]) -> list[str]:
    """The destination is already the track's folder: "House" chosen as destination and
    genre House -> straight into it, not House/House. Same for deeper levels
    (destination House/Kerri Chandler, schema {genre}/{artist})."""
    tail = [p.casefold() for p in dest_root.parts]
    for k in range(min(len(names), len(tail)), 0, -1):
        if tail[-k:] == [n.casefold() for n in names[:k]]:
            return names[k:]
    return names


def plan(items: list[tuple[Path, TagState | None]], dest_root: Path, pattern: str) -> Plan:
    """Where each file goes. Names are settled here as they will be on disk: a name taken
    by a file already in the destination, or by another track of the same batch, gets (2)."""
    levels = check_pattern(pattern)
    p = Plan(dest_root)
    cache: dict = {}
    spelled: dict[tuple, str] = {}       # same folder written in two cases: the first one wins
    taken: set[str] = set()
    for src, st in items:
        names, missing = folders_for(st, src, levels)
        names = _inside_already(dest_root, names)
        parent = dest_root
        real = []
        for n in names:
            key = (str(parent).casefold(), n.casefold())
            if key not in spelled:
                spelled[key] = _existing_child(parent, n, cache)
            real.append(spelled[key])
            parent = parent / spelled[key]
        target, k = parent / src.name, 2
        while str(target).casefold() in taken or target.exists():
            target = parent / f"{src.stem} ({k}){src.suffix}"
            k += 1
        taken.add(str(target).casefold())
        p.moves.append(Move(src, target, real, missing, renamed=target.name != src.name))
    return p


class Log:
    """The last Organizza, so it can be undone after a restart too (next to the settings)."""

    def __init__(self, file: Path):
        self.file = file

    def load(self) -> dict:
        try:
            d = json.loads(self.file.read_text(encoding="utf-8"))
            return d if isinstance(d.get("items"), list) else {"items": []}
        except (OSError, ValueError, AttributeError):
            return {"items": []}

    def _save(self, d: dict):
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            self.file.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass

    def begin(self, batch: str, mode: str, dest: Path):
        if self.load().get("batch") != batch:
            self._save({"batch": batch, "mode": mode, "dest": str(dest),
                        "time": time.strftime("%Y-%m-%d %H:%M"), "items": [], "dirs": []})

    def add(self, items: list[dict], dirs: list[str]):
        d = self.load()
        d["items"] += items
        d["dirs"] = list(dict.fromkeys(d.get("dirs", []) + dirs))
        self._save(d)

    def status(self) -> dict:
        d = self.load()
        n = sum(1 for i in d["items"] if Path(i["dest"]).exists())
        return {"time": d.get("time", ""), "count": n, "mode": d.get("mode", "copy"), "dest": d.get("dest", "")}

    def undo(self) -> dict:
        d = self.load()
        r = undo_items(d["items"], d.get("dirs", []), d.get("mode", "copy"))
        self._save({"items": []})
        return r

    def forget(self, batch: str):
        if self.load().get("batch") == batch:
            self._save({"items": []})


def undo_items(items: list[dict], dirs: list[str], mode: str) -> dict:
    """Copies: removed. Moved files: back where they were. Folders it made: removed if empty.
    A file changed after the Organizza, or whose old place is taken, stays where it is."""
    d = {"items": items, "dirs": dirs, "mode": mode}
    done, skipped = [], []
    for i in reversed(d["items"]):
        dest, src = Path(i["dest"]), Path(i["src"])
        if not dest.exists():
            skipped.append((str(dest), T("no longer there")))
            continue
        st = dest.stat()
        if (st.st_mtime_ns, st.st_size) != (i["mtime_ns"], i["size"]):
            skipped.append((str(dest), T("changed afterwards: left where it is")))
            continue
        if d.get("mode") == "move":
            if src.exists():
                skipped.append((str(dest), T("the old folder already has a file named {name}", name=src.name)))
                continue
            src.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dest), str(src))
        else:
            os.remove(dest)
        done.append(str(src))
    for x in sorted(d.get("dirs", []), key=lambda s: -len(Path(s).parts)):
        try:
            Path(x).rmdir()            # only if empty
        except OSError:
            pass
    return {"done": done, "skipped": skipped, "mode": d.get("mode", "copy")}


def run(moves: list[Move], mode: str, log: Log | None = None) -> list[tuple[Move, Path | None, str]]:
    """Copy or move, one file after the other. The name is checked again right before
    (another app may have put a file there since the preview): never overwrite."""
    out, notes, made = [], [], []
    for m in moves:
        try:
            if not m.src.exists():
                raise FileNotFoundError(T("{name} is no longer there", name=m.src.name))
            parent = m.dest.parent
            missing = []
            p = parent
            while not p.exists():
                missing.append(p)
                p = p.parent
            parent.mkdir(parents=True, exist_ok=True)
            made += [str(x) for x in missing]
            target, k = m.dest, 2
            while target.exists():
                target = parent / f"{m.src.stem} ({k}){m.src.suffix}"
                k += 1
            if mode == "move":
                shutil.move(str(m.src), str(target))
            else:
                shutil.copy2(m.src, target)
            st = target.stat()
            notes.append({"src": str(m.src), "dest": str(target), "mtime_ns": st.st_mtime_ns, "size": st.st_size})
            out.append((m, target, ""))
        except Exception as e:
            out.append((m, None, str(e)))
    if log is not None and (notes or made):
        log.add(notes, made)
    return out


class Settings:
    """Last destination, schema and mode, and the schemas the user saved (organize.json)."""

    def __init__(self, file: Path):
        self.file = file

    def load(self) -> dict:
        try:
            d = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            d = {}
        presets = [p for p in d.get("presets", []) if isinstance(p, dict) and p.get("pattern") and p.get("name")]
        return {"dest": str(d.get("dest") or ""), "pattern": str(d.get("pattern") or DEFAULT_PATTERN),
                "mode": "move" if d.get("mode") == "move" else "copy", "presets": presets}

    def save(self, **kw):
        d = {**self.load(), **{k: v for k, v in kw.items() if v is not None}}
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            self.file.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass
        return d
