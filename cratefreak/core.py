"""Scan → propose → (user approves) → apply.

Files are the only source of truth: no database, no XML, no sidecar.
The only thing written outside the audio file is an optional safety copy of
the untouched original, made right before it is changed.
"""
from __future__ import annotations

import copy
import json
import logging
import multiprocessing
import os
import shutil
import tempfile
import threading
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from . import formats, rules
from .i18n import T
from .formats import AUDIO_EXT, TagState

WORKERS = min(8, (os.cpu_count() or 4))     # files read / planned at the same time
# From this many files a scan reads them in separate processes: reading tags is Python work,
# so threads take turns on one core (4,000 files: 15 s with threads, about 3 s with processes).
# Below it, starting the processes costs more than it saves.
PROCESS_MIN = 200
log = logging.getLogger("cratefreak.core")

BACKUP_DIRNAME = "CrateFreak Backup"
OLD_BACKUP_DIRNAMES = ("Crate Freak Backup", "Music Manager Backup")   # never scanned either
DEFAULT_BACKUP = Path.home() / "Music" / BACKUP_DIRNAME


@dataclass
class Entry:
    path: Path
    state: TagState | None
    error: str | None = None

    @property
    def issues(self) -> list[str]:
        return rules.issues(self.state) if self.state else [T("unreadable: {error}", error=self.error)]


def scan(folder: str | Path, recursive: bool = True, known: list[Entry] | None = None) -> list[Entry]:
    """The audio files of a folder.

    known: entries read before; a file unchanged since keeps its entry and is not read again.
    """
    folder = Path(folder)
    it = folder.rglob("*") if recursive else folder.glob("*")
    files = [p for p in sorted(it, key=lambda x: str(x).lower())
             if not (p.suffix.lower() not in AUDIO_EXT or not p.is_file() or p.name.startswith("._")
                     or BACKUP_DIRNAME in p.parts or any(d in p.parts for d in OLD_BACKUP_DIRNAMES))]

    if not known:
        return _read_entries(files)
    before = {e.path: e for e in known}
    kept = {p: before[p] for p in files if p in before and _unchanged(before[p])}
    fresh = iter(_read_entries([p for p in files if p not in kept]))
    return [kept.get(p) or next(fresh) for p in files]


def _unchanged(e: Entry) -> bool:
    try:
        return e.state is not None and e.state.same_file(e.path.stat())
    except OSError:
        return False


def _read_entries(files: list[Path]) -> list[Entry]:
    # several files read at once: the disk (and a network share even more) answers in parallel
    if len(files) < 8:
        return [_read_entry(p) for p in files]
    if len(files) >= PROCESS_MIN:
        try:
            # "spawn": a clean process, never a copy of the app's threads (the server, the window)
            with ProcessPoolExecutor(WORKERS, mp_context=multiprocessing.get_context("spawn")) as ex:
                return list(ex.map(_read_entry, files, chunksize=32))
        except Exception:
            log.exception("scan in separate processes failed: reading with threads")
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return list(ex.map(_read_entry, files))


def _read_entry(p: Path) -> Entry:
    try:
        return Entry(p, formats.read(p))
    except Exception as e:  # unreadable file: report it, never crash the scan
        return Entry(p, None, f"{type(e).__name__}: {e}")


def propose(entries: list[Entry], edits: dict[str, dict[str, str]] | None = None,
            covers: dict[str, bytes] | None = None, auto_clean: bool = True,
            options: dict | None = None, skips: dict[str, set[str]] | None = None,
            found: dict[str, tuple[bytes, str]] | None = None,
            store: dict[str, dict] | None = None,
            edit_actions: dict[str, dict[str, str]] | None = None,
            cache: "PlanCache | None" = None) -> list[rules.Plan]:
    """Plans for every readable file (empty plans included).

    skips: per file, automatic changes the user left out
    found: per file, (cover bytes, source) found automatically
    store: per file, the track found on a store (sources.meta_of)
    edit_actions: per file, {field: action} of edits not typed by hand
    cache: plans of the previous call; a file whose inputs did not change keeps its plan
    """
    edits, covers, skips, found = edits or {}, covers or {}, skips or {}, found or {}
    store, edit_actions = store or {}, edit_actions or {}
    states = [e.state for e in entries if e.state]
    on = rules.active_rules(auto_clean, options)
    harm = rules.harmonize(states, on) if "harmonize" in on else {}
    if cache is not None:
        cache.settings(auto_clean, options)

    def plan(s):
        p = str(s.path)
        args = (edits.get(p), covers.get(p), harm.get(p), skips.get(p), found.get(p),
                store.get(p), edit_actions.get(p))
        if cache is not None:
            hit = cache.get(s, args)
            if hit is not None:
                return hit
        out = rules.build_plan(s, args[0], args[1], auto_clean, args[2], options,
                               args[3], args[4], args[5], args[6])
        if cache is not None:
            cache.put(s, args, out)
        return out
    todo = states if cache is None else [s for s in states if not cache.fresh(s, edits, covers, harm, skips,
                                                                                found, store, edit_actions)]
    # the cover conversion (Pillow) runs outside Python's lock: several plans at once
    if len(todo) >= 16:
        with ThreadPoolExecutor(max_workers=WORKERS) as ex:
            list(ex.map(plan, todo))
    return [plan(s) for s in states]


class PlanCache:
    """The plan of each file, kept between two preview rebuilds: an edit on one track
    rebuilds that track (and the ones its edit changes, e.g. Uniforma grafia), not 10,000.

    A plan is reused only when the file state is the same object (a new scan or a write
    gives a new one) and every input of build_plan compares equal to the one it was built
    from; inputs are deep-copied when stored, so a dict changed in place is seen as changed."""

    def __init__(self):
        self._plans: dict[str, tuple[TagState, tuple, rules.Plan]] = {}
        self._settings: str | None = None
        self._lock = threading.Lock()

    def settings(self, auto_clean: bool, options: dict | None):
        used = {k: v for k, v in (options or {}).items() if k not in ("acoustid_key", "meta_source")}
        if "rules" in used:
            used["rules"] = {k: v for k, v in used["rules"].items() if k != "backup"}
        key = json.dumps([auto_clean, used], sort_keys=True, default=str)
        with self._lock:
            if key != self._settings:           # another rule or notation: every plan changes (backup, no)
                self._plans.clear()
                self._settings = key

    def clear(self):
        with self._lock:
            self._plans.clear()

    def get(self, state: TagState, args: tuple) -> rules.Plan | None:
        with self._lock:
            hit = self._plans.get(str(state.path))
        if hit and hit[0] is state and hit[1] == args:
            return hit[2]
        return None

    def put(self, state: TagState, args: tuple, plan: rules.Plan):
        # covers (bytes) are immutable: kept as they are, not copied
        frozen = tuple(a if isinstance(a, (bytes, tuple)) or a is None else copy.deepcopy(a) for a in args)
        with self._lock:
            self._plans[str(state.path)] = (state, frozen, plan)

    def fresh(self, s: TagState, edits, covers, harm, skips, found, store, edit_actions) -> bool:
        p = str(s.path)
        return self.get(s, (edits.get(p), covers.get(p), harm.get(p), skips.get(p), found.get(p),
                            store.get(p), edit_actions.get(p))) is not None


class StaleFile(Exception):
    pass


_backup_lock = threading.Lock()


def backup(path: Path, root: Path | None) -> Path | None:
    if root is None:
        return None
    day = root / time.strftime("%Y-%m-%d")
    day.mkdir(parents=True, exist_ok=True)
    dest = day / path.name
    n = 1
    # files are written several at a time: the name is claimed (created empty) under a lock,
    # so two files called the same never share a backup copy
    with _backup_lock:
        while dest.exists():
            dest = day / f"{path.stem} ({n}){path.suffix}"
            n += 1
        dest.touch()
    try:
        shutil.copy2(path, dest)
    except BaseException:
        dest.unlink(missing_ok=True)        # half a copy is not a backup
        raise
    return dest


def _put_back(path: Path, safe: Path, moved_to: Path, st: os.stat_result) -> None:
    """The file as it was before a write that failed half way: same name, bytes and dates.
    The bytes go back into the same file, so Finder tags and permissions stay."""
    if moved_to != path and moved_to.exists():
        os.rename(moved_to, path)
    now = path.stat()
    if (now.st_mtime_ns, now.st_size) == (st.st_mtime_ns, st.st_size):
        return                              # never touched, e.g. a read-only file
    shutil.copyfile(safe, path)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))


def _convert_cover(plan: rules.Plan):
    try:
        plan.cover_jpeg
    except Exception:   # file changed or unreadable: apply() reports it for that file
        pass


class _Collect:
    """Stands in for the Journal while several files are written at once."""
    def __init__(self):
        self.items: list[tuple] = []

    def add(self, path, copy, mtime_ns, size, orig=None):
        self.items.append((path, copy, mtime_ns, size, orig))


def apply_many(plans: list[rules.Plan], backup_root: Path | None = DEFAULT_BACKUP,
               journal: "Journal | None" = None) -> list[tuple[rules.Plan, TagState | None, str]]:
    """apply() for several files in one go, one after the other: one request from the window
    and one save of the journal instead of one per file. Not in parallel on purpose: two
    files renamed to the same name must see each other ("Nome (2)"), and on a Mac's disk
    writing in parallel was slower anyway (measured: 240 files 0.8 s in a row, 1.2 s parallel).
    [(plan, new state or None, error)], in the same order."""
    notes = _Collect()
    out = []
    # covers are converted on first use: all of them now, several at once (Pillow runs
    # outside Python's lock), then the files are written one after the other as before
    todo = [p for p in plans if p.cover_action == "replace" and not p.empty]
    if len(todo) > 1:
        with ThreadPoolExecutor(max_workers=WORKERS) as ex:
            list(ex.map(_convert_cover, todo))
    for plan in plans:
        try:
            out.append((plan, apply(plan, backup_root, notes), ""))
        except Exception as e:
            out.append((plan, None, str(e)))
    if journal is not None and notes.items:
        journal.add_many(notes.items)
    return out


def apply(plan: rules.Plan, backup_root: Path | None = DEFAULT_BACKUP,
          journal: "Journal | None" = None) -> TagState:
    """Write exactly what the preview showed. Refuses if the file changed since.
    All or nothing: if anything fails (disk full, disk unplugged) the original is put back.
    journal: where the backup is noted, so undoing the last Apply can put it back."""
    path = plan.state.path
    st = path.stat()
    if (st.st_mtime_ns, st.st_size) != (plan.state.mtime_ns, plan.state.size):
        raise StaleFile(T("{name} changed after the preview: read the folder again", name=path.name))
    if plan.empty:
        return plan.state
    copy = backup(path, backup_root)
    spare = None
    if copy is None:                        # backup off: a copy only for the time of the write
        spare = Path(tempfile.mkdtemp(prefix="cratefreak-write-"))
    new_path, done = path, False
    try:
        safe = copy or Path(shutil.copy2(path, spare / path.name))
        try:
            if any(c.key != "file:rename" for c in plan.active):
                formats.write(path, plan.target, plan.remove, plan.cover_jpeg, plan.cover_action,
                              touch=plan.touch, id3_version=plan.id3_version, strip_v1=plan.strip_v1,
                              set_extra=plan.set_extra)
            if plan.rename_to:
                dest = free_name(path.parent / plan.rename_to, path)
                if dest != path:
                    os.rename(path, dest)
                    new_path = dest
            new = formats.read(new_path)
            done = True
        except Exception as e:
            try:
                _put_back(path, safe, new_path, st)
                done = True
            except OSError as e2:
                log.exception("the original of %s could not be put back", path)
                raise RuntimeError(T("{error}. The file may be incomplete: its original is in {copy}",
                                     error=e, copy=safe)) from e2
            raise
    finally:
        if spare is not None and (done or not any(spare.iterdir())):
            shutil.rmtree(spare, ignore_errors=True)
    if journal is not None and copy is not None:
        journal.add(new_path, copy, new.mtime_ns, new.size, orig=path)
    return new


def free_name(dest: Path, current: Path) -> Path:
    """dest, or "dest (2)" if another file already has that name (never overwrite)."""
    n = 2
    cand = dest
    while cand.exists() and not (current.exists() and os.path.samefile(cand, current)):
        cand = dest.with_name(f"{dest.stem} ({n}){dest.suffix}")
        n += 1
    return cand


class Journal:
    """The files written by the last Applica and their backup copies, in a small JSON
    file next to the settings: "Annulla ultimo Applica" works after a restart too.
    A file changed again after the Applica (by another app) is never overwritten."""

    def __init__(self, file: Path):
        self.file = file

    def load(self) -> dict:
        try:
            data = json.loads(self.file.read_text(encoding="utf-8"))
            return data if isinstance(data.get("items"), list) else {"batch": "", "items": []}
        except (OSError, ValueError, AttributeError):
            return {"batch": "", "items": []}

    def _save(self, data: dict):
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            self.file.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass

    def begin(self, batch: str):
        """A new Applica: the previous one can no longer be undone from the app."""
        if self.load().get("batch") != batch:
            self._save({"batch": batch, "time": time.strftime("%Y-%m-%d %H:%M"), "items": []})

    def add(self, path: Path, copy: Path, mtime_ns: int, size: int, orig: Path | None = None):
        self.add_many([(path, copy, mtime_ns, size, orig)])

    def add_many(self, items: list[tuple]):
        """Several files written by the same Applica: one read and one write of the journal."""
        data = self.load()
        new = {str(p): {"path": str(p), "backup": str(c), "mtime_ns": m, "size": s, "orig": str(o or p)}
               for p, c, m, s, o in items}
        data["items"] = [i for i in data["items"] if i["path"] not in new] + list(new.values())
        self._save(data)

    def status(self) -> dict:
        """{"time", "count": files that can be put back, "changed": files edited since}"""
        data = self.load()
        ok = changed = 0
        for i in data["items"]:
            p, b = Path(i["path"]), Path(i["backup"])
            if not (p.exists() and b.exists()):
                continue
            st = p.stat()
            if (st.st_mtime_ns, st.st_size) == (i["mtime_ns"], i["size"]):
                ok += 1
            else:
                changed += 1
        return {"time": data.get("time", ""), "count": ok, "changed": changed}

    def undo(self) -> dict:
        """Put the originals back. Returns {"restored": [paths], "skipped": [(path, reason)]}."""
        r = undo_items(self.load()["items"])
        self._save({"batch": "", "items": []})
        return r

    def forget(self, batch: str):
        """That Applica was undone from the history: nothing left to undo here."""
        if self.load().get("batch") == batch:
            self._save({"batch": "", "items": []})


def undo_items(items: list[dict]) -> dict:
    """The files of one Applica back as they were, from their backup copies.
    A file changed again since (by another app) is left as it is."""
    restored, skipped = [], []
    for i in items:
        p, b = Path(i["path"]), Path(i["backup"])
        if not b.exists():
            skipped.append((str(p), T("backup copy not found")))
            continue
        if not p.exists():
            skipped.append((str(p), T("the file is no longer there")))
            continue
        st = p.stat()
        if (st.st_mtime_ns, st.st_size) != (i["mtime_ns"], i["size"]):
            skipped.append((str(p), T("changed after the Apply: left as it is")))
            continue
        orig = Path(i.get("orig") or p)           # renamed by the Applica: back to its old name
        if orig != p and orig.exists() and not os.path.samefile(orig, p):
            skipped.append((str(p), T("there is already another file named {name}", name=orig.name)))
            continue
        # one file that cannot be put back must not stop the others
        tmp = orig.with_name(".cratefreak-undo-" + p.suffix.lstrip("."))
        try:
            shutil.copy2(b, tmp)
            if orig != p:
                os.remove(p)
            os.replace(tmp, orig)
        except OSError as e:
            log.exception("undo of %s failed", p)
            if p.exists():
                tmp.unlink(missing_ok=True)
            skipped.append((str(p), T("{error}. Its original is in {copy}", error=e, copy=b)))
            continue
        restored.append(str(orig))
    return {"restored": restored, "skipped": skipped}
