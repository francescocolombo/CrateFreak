"""Local app: a small HTTP server on 127.0.0.1 plus a native window (pywebview)
or, if pywebview is missing, the default browser.

Run:  python -m cratefreak [folder]
"""
from __future__ import annotations

import io
import json
import logging
import mimetypes
import os
import platform
import re
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from PIL import Image

from . import (__version__, changelog, core, dupes, formats, freaky, history, i18n, keys, musicbrainz, organize, rules,
               sources, tokens, updater)
from .i18n import T, Tn

UI_DIR = Path(__file__).parent / "ui"
mimetypes.add_type("font/woff2", ".woff2")
log = logging.getLogger("cratefreak.app")


APP_NAME = "CrateFreak"               # of its files and folders: changing it would lose settings and backups
DISPLAY_NAME = "cratefreak"           # what people read: always lowercase, as in the logo
SETTINGS_VERSION = 3


def _settings_file(name: str = APP_NAME) -> Path:
    if os.environ.get("CRATEFREAK_SETTINGS"):
        return Path(os.environ["CRATEFREAK_SETTINGS"])
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / name / "settings.json"
    return Path.home() / ".config" / name.lower().replace(" ", "-") / "settings.json"


def _used_before() -> bool:
    """Whether the app already ran on this Mac: a setting never changed was not saved up to 0.6.5."""
    return any(_settings_file().with_name(n).exists()
               for n in ("seen-version.txt", "last-folder.json", "vocabulary.json", "last-apply.json"))


def _new_install() -> bool:
    """Whether nobody has used the app on this Mac yet, under any of its names."""
    return not _used_before() and not any(_settings_file(n).exists() for n in (APP_NAME, "Crate Freak", "Music Manager"))


def load_settings() -> dict:
    """{"auto_clean": bool, "rules": {rule: bool}} — defaults from rules.RULE_DEFAULTS.
    Settings saved by the app when it was called Music Manager are picked up."""
    data, found = {}, False
    for f in (_settings_file(), _settings_file("Crate Freak"), _settings_file("Music Manager")):
        try:
            text = f.read_text(encoding="utf-8")
        except OSError:
            continue
        found = True
        try:
            read = json.loads(text)
        except ValueError:
            continue
        if isinstance(read, dict):          # anything else is a damaged file: the defaults
            data = read
            break
    saved = data.get("rules") if isinstance(data.get("rules"), dict) else {}
    version = data.get("version", 1)
    if not isinstance(version, int) or version < 2:          # before 0.2.0 every rule was saved as on
        saved.pop("align_album_artist", None)
    # renaming was on by default up to 0.6.5: whoever already used the app keeps it as it was
    if (saved and (not isinstance(version, int) or version < 3)) or (not found and _used_before()):
        saved.setdefault("rename_file", True)
    notation = data.get("key_notation")
    language = data.get("language")
    return {"auto_clean": bool(data.get("auto_clean", True)),
            "language": language if language in i18n.LANGUAGES else i18n.AUTO,
            "rules": {k: bool(saved.get(k, rules.RULE_DEFAULTS[k])) for k in rules.RULE_KEYS},
            "key_notation": notation if notation in keys.NOTATIONS else keys.DEFAULT_NOTATION,
            "name_pattern": rules.name_pattern({"name_pattern": data.get("name_pattern")}),
            "acoustid_key": str(data.get("acoustid_key") or "").strip(),
            "meta_source": data.get("meta_source") if data.get("meta_source") in sources.META_SOURCES
            else sources.DEFAULT_META_SOURCE}


def save_settings(auto_clean: bool, rule_flags: dict, key_notation: str = keys.DEFAULT_NOTATION,
                  name_pattern: str = rules.DEFAULT_NAME_PATTERN, acoustid_key: str = "",
                  meta_source: str = "", language: str = i18n.AUTO) -> None:
    f = _settings_file()
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"version": SETTINGS_VERSION, "auto_clean": auto_clean, "rules": rule_flags,
                                 "language": language,
                                 "key_notation": key_notation, "name_pattern": name_pattern,
                                 "acoustid_key": acoustid_key,
                                 "meta_source": meta_source or sources.DEFAULT_META_SOURCE}, indent=2),
                     encoding="utf-8")
    except OSError:
        log.exception("saving the settings failed")


DEV = __version__.startswith("0.0.0")
LAST_VERSION_BEFORE_NEWS = "0.5.0"      # installs that never saved a seen version came from here


def _seen_file() -> Path:
    return _settings_file().with_name("seen-version.txt")


def whats_new() -> list[dict]:
    """The new version's changelog, shown once on the first start after an update. Never from source (dev) builds:
    there the window opens only from Settings, so the real seen version is left alone."""
    if DEV:                             # CRATEFREAK_SHOW_NEWS=1: preview the window from source
        return changelog.all_entries()[:1] if os.environ.get("CRATEFREAK_SHOW_NEWS") else []
    try:
        seen = _seen_file().read_text(encoding="utf-8").strip()
    except OSError:
        seen = LAST_VERSION_BEFORE_NEWS
    # only the version just installed; all of them are in Settings → Changelog
    return changelog.since(seen or LAST_VERSION_BEFORE_NEWS, __version__)[:1]


def _intro_file() -> Path:
    return _settings_file().with_name("introduction.txt")


def plan_intro() -> None:
    """On a new install, leaves a note to show the introduction: it stays until the introduction is over, so
    quitting half way shows it again. Whoever updates has no note and gets the What's new card instead."""
    if not _new_install():
        return
    try:
        f = _intro_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("to show", encoding="utf-8")
    except OSError:
        pass


def show_intro() -> bool:
    if DEV:                             # CRATEFREAK_SHOW_INTRO=1: preview it from source
        return bool(os.environ.get("CRATEFREAK_SHOW_INTRO"))
    return _intro_file().exists()


def mark_intro_seen() -> None:
    """The introduction also lists what is new, so its card must not follow at the next start."""
    if DEV:
        return
    mark_news_seen()
    try:
        _intro_file().unlink(missing_ok=True)
    except OSError:
        pass


def mark_news_seen() -> None:
    if DEV:
        return
    try:
        f = _seen_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(__version__, encoding="utf-8")
    except OSError:
        pass


class Vocabulary:
    """Artists, genres, labels... already used in the folders opened so far (vocabulary.json):
    the tag form suggests them while you type, so the same name is not written two ways."""
    FIELDS = ("artist", "album_artist", "remixer", "label", "genre", "album", "grouping")
    MAX = 5000

    def __init__(self, file: Path):
        self.file = file
        try:
            self.data = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}
        raw = self.data
        self.data = {f: v for f, v in raw.items() if f in self.FIELDS and isinstance(v, dict)}
        # MusicBrainz: {normalized alias: canonical name} and the artist ids already asked
        self.aliases: dict[str, str] = raw.get("_aliases") if isinstance(raw.get("_aliases"), dict) else {}
        self.mb_ids: dict[str, str] = raw.get("_mb_ids") if isinstance(raw.get("_mb_ids"), dict) else {}

    def known_ids(self):
        return self.mb_ids

    def learn_names(self, mbid: str, name: str, aliases: list[str]):
        self.mb_ids[mbid] = name
        self.data.setdefault("artist", {})[name] = int(time.time())
        for a in aliases:                  # {alias as written: canonical name}; the UI compares loosely
            if a and a != name and len(a) <= 120:
                self.aliases[a] = name
        self._save()

    def _save(self):
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            self.file.write_text(json.dumps({**self.data, "_aliases": self.aliases, "_mb_ids": self.mb_ids},
                                            ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def learn(self, plans):
        changed = False
        now = int(time.time())
        for pl in plans:
            for f in self.FIELDS:
                v = pl.target.get(f, "")
                if v and len(v) <= 120:
                    d = self.data.setdefault(f, {})
                    changed |= v not in d
                    d[v] = now
        if not changed:
            return
        for f, d in self.data.items():
            if len(d) > self.MAX:            # forget the ones not seen for longest
                self.data[f] = dict(sorted(d.items(), key=lambda kv: -kv[1])[: self.MAX])
        self._save()

    def values(self, plans) -> dict[str, list[str]]:
        """{field: values}: the open folder's most used first, then the rest A-Z."""
        out = {}
        for f in self.FIELDS:
            here: dict[str, int] = {}
            for pl in plans:
                v = pl.target.get(f, "")
                if v:
                    here[v] = here.get(v, 0) + 1
            rest = sorted((v for v in self.data.get(f, {}) if v not in here), key=str.lower)
            out[f] = sorted(here, key=lambda v: (-here[v], v.lower())) + rest
        return out


class Session:
    """Tracks, edits and chosen covers live in memory while the app is open.
    Only the auto-clean settings are saved (settings.json), never track data."""

    def __init__(self):
        self.lock = threading.RLock()
        self.folder: Path | None = None
        self.entries: list[core.Entry] = []
        self.edits: dict[str, dict[str, str]] = {}
        self.covers: dict[str, bytes] = {}
        self.cover_src: dict[str, str] = {}
        self.skips: dict[str, set[str]] = {}            # automatic changes left out, per file
        self.found: dict[str, tuple[bytes, str]] = {}   # covers found automatically, per file
        self.tried: set[str] = set()                     # files already looked up
        self.store: dict[str, dict] = {}                 # track found on a store, per file
        self.store_miss: dict[str, str] = {}             # looked up on the stores, not found (why)
        self.edit_src: dict[str, dict[str, str]] = {}    # edits not typed: {field: "filename" | "freaky"}
        self.meta_job = {"running": False, "done": 0, "total": 0, "found": 0, "gen": 0}
        self.journal = core.Journal(_settings_file().parent / "last-apply.json")
        self.org_log = organize.Log(_settings_file().parent / "last-organize.json")
        self.org_settings = organize.Settings(_settings_file().parent / "organize.json")
        self.history = history.History()
        self._seed_history()
        self.job = {"running": False, "done": 0, "total": 0, "gen": 0}
        self.gen = 0                    # bumped at every scan: a cover lookup for an old scan stops
        st = load_settings()
        self.auto_clean = True          # no on/off switch any more: Impostazioni chooses what to fix
        self.options = {"rules": st["rules"], "key_notation": st["key_notation"], "name_pattern": st["name_pattern"],
                        "acoustid_key": st["acoustid_key"], "meta_source": st["meta_source"],
                        "language": st["language"]}
        i18n.set_language(st["language"])
        self.vocab = Vocabulary(_settings_file().parent / "vocabulary.json")
        self.plans: dict[str, rules.Plan] = {}
        self.plan_cache = core.PlanCache()      # an edit rebuilds the tracks it touches only
        self.sent: dict[str, tuple[dict, int]] = {}   # last copy of each track sent to the window
        self.rev = 0
        self.thumbs: dict[tuple, bytes] = {}

    def save(self):
        save_settings(self.auto_clean, self.options["rules"], rules.key_notation(self.options),
                      rules.name_pattern(self.options), self.options.get("acoustid_key", ""),
                      self.options.get("meta_source", ""), self.options.get("language", i18n.AUTO))

    # ------------------------------------------------------------ history (undo / redo)
    def snapshot(self) -> dict:
        """What the user changed in the preview: enough to put it back exactly.
        Covers found automatically are not in it: they are not the user's doing."""
        return {"edits": {p: dict(v) for p, v in self.edits.items()}, "covers": dict(self.covers),
                "cover_src": dict(self.cover_src), "skips": {p: set(v) for p, v in self.skips.items()},
                "store": {p: dict(v) for p, v in self.store.items()}, "store_miss": dict(self.store_miss),
                "edit_src": {p: dict(v) for p, v in self.edit_src.items()}}

    def restore(self, snap: dict):
        self.edits = {p: dict(v) for p, v in snap["edits"].items()}
        self.covers = dict(snap["covers"])
        self.cover_src = dict(snap["cover_src"])
        self.skips = {p: set(v) for p, v in snap["skips"].items()}
        self.store = {p: dict(v) for p, v in snap["store"].items()}
        self.store_miss = dict(snap["store_miss"])
        self.edit_src = {p: dict(v) for p, v in snap["edit_src"].items()}
        self.thumbs.clear()
        self.replan()

    def step(self, label: str, before: dict, merge=None):
        """A change to the preview just made: one step of the history (none if nothing changed)."""
        if self.snapshot() == before:
            return None
        return self.history.push({"kind": "preview", "label": label.rstrip(". "), "before": before, "merge": merge})

    def disk_step(self, kind: str, batch: str, label: str, before: dict | None = None) -> dict:
        """Applica / Organizza: one step per batch, even when written in several requests."""
        st = self.history.find("disk", batch)
        if st is None or st.get("disk") != kind:
            st = self.history.push({"kind": "disk", "disk": kind, "batch": batch, "label": label,
                                    "before": before, "items": [], "dirs": [], "mode": "copy"})
        return st

    def _seed_history(self):
        """After a restart: the last Applica and the last Organizza can still be undone."""
        seeds = []
        j = self.journal.load()
        if j.get("items") and j.get("batch"):
            seeds.append((j.get("time", ""), {"kind": "disk", "disk": "apply", "batch": j["batch"], "before": None,
                                              "label": T("Apply of {time}", time=j.get('time', '')), "items": j["items"]}))
        o = self.org_log.load()
        if o.get("items") and o.get("batch"):
            seeds.append((o.get("time", ""), {"kind": "disk", "disk": "organize", "batch": o["batch"],
                                              "label": T("Organize of {time}", time=o.get('time', '')), "items": o["items"],
                                              "dirs": o.get("dirs", []), "mode": o.get("mode", "copy")}))
        for _, st in sorted(seeds, key=lambda x: x[0]):
            self.history.push(st)

    def undo(self) -> dict:
        """Annulla the last step. {"label", "kind", ...}; disk steps say what was put back."""
        h = self.history
        if not h.undo:
            return {"ok": False}
        st = h.undo.pop()
        if st["kind"] == "preview":
            after = self.snapshot()
            self.restore(st["before"])
            h.redo.append({**st, "after": after, "merge": None})
            return {"ok": True, "kind": "preview", "label": st["label"]}
        h.redo.clear()                  # files put back: Applica / Organizza again is the redo
        if st["disk"] == "apply":
            r = core.undo_items(st["items"])
            self.journal.forget(st["batch"])
            out = {"done": len(r["restored"]), "skipped": r["skipped"]}
        else:
            r = organize.undo_items(st["items"], st.get("dirs", []), st.get("mode", "copy"))
            self.org_log.forget(st["batch"])
            out = {"done": len(r["done"]), "skipped": r["skipped"], "mode": r["mode"]}
        if st.get("before") is not None:
            self.restore(st["before"])  # the changes that were written are in the preview again
        return {"ok": True, "kind": "disk", "disk": st["disk"], "label": st["label"], "rescan": True, **out}

    def redo(self) -> dict:
        h = self.history
        if not h.redo:
            return {"ok": False}
        st = h.redo.pop()
        before = self.snapshot()
        self.restore(st["after"])
        h.undo.append({**st, "before": before, "after": None, "time": time.time()})
        return {"ok": True, "kind": "preview", "label": st["label"]}

    def scan(self, folder: str, keep: bool = False):
        """Read the folder. keep=True (re-read the same folder) keeps the edits and
        covers not written yet for the files that are still there, and reads only the
        files changed since."""
        with self.lock:
            folder = Path(folder).expanduser()
            keep = keep and folder == self.folder
            self.folder = folder
            self.entries = core.scan(self.folder, known=self.entries if keep else None)
            self._remember_folder()
            self.thumbs.clear()
            self.gen += 1
            if keep:
                alive = {str(e.path) for e in self.entries}
                for d in (self.edits, self.covers, self.cover_src, self.skips, self.found, self.store,
                          self.store_miss, self.edit_src):
                    for p in [p for p in d if p not in alive]:
                        d.pop(p)
                self.tried &= alive
            else:
                self.history.undo = [{**st, "before": None} for st in self.history.undo if st["kind"] == "disk"]
                self.history.redo.clear()
                self.edits.clear(); self.covers.clear(); self.cover_src.clear()
                self.skips.clear(); self.found.clear(); self.tried.clear()
                self.store.clear(); self.store_miss.clear(); self.edit_src.clear()
            self.replan()
            self.vocab.learn(self.plans.values())
        self.find_covers()

    @property
    def folder_file(self) -> Path:
        return _settings_file().parent / "last-folder.json"     # reopened at the next start

    def _remember_folder(self):
        try:
            self.folder_file.parent.mkdir(parents=True, exist_ok=True)
            self.folder_file.write_text(json.dumps({"folder": str(self.folder)}), encoding="utf-8")
        except OSError:
            pass

    def last_folder(self) -> str:
        """The folder opened last time, if it is still there (an external disk may be unplugged)."""
        try:
            f = Path(json.loads(self.folder_file.read_text(encoding="utf-8"))["folder"])
        except (OSError, ValueError, KeyError, TypeError):
            return ""
        return str(f) if f.is_dir() else ""

    def written(self, path: str):
        """After writing a file: what was proposed for it is now in the file."""
        for d in (self.edits, self.covers, self.cover_src, self.found, self.store, self.edit_src):
            d.pop(path, None)
        self.tried.add(path)            # its cover is settled: no new lookup

    def moved(self, path: str, st):
        """After writing (and maybe renaming) a file: its entry follows the new name."""
        e = self.entry(path)
        named = "filename" in self.edits.get(path, {})
        e.path, e.state = st.path, st
        self.written(path)
        self.skips.pop(path, None)
        self.store_miss.pop(path, None)
        if named:
            # a name typed by hand is not renamed again by the pattern (it stays a proposal)
            self.skips[str(st.path)] = {"file:rename"}

    def replan(self):
        found = self.found if "find_cover" in rules.active_rules(self.auto_clean, self.options) else {}
        # a cover taken from a store (by the search or in its window) shows that store, not "You"
        actions = dict(self.edit_src)
        for p, src in self.cover_src.items():
            store = self.store_cover_of(p)
            if store:
                actions[p] = {**actions.get(p, {}), "cover": f"store:{store}"}
        plans = core.propose(self.entries, self.edits, self.covers, self.auto_clean, self.options,
                             self.skips, found, self.store, actions, cache=self.plan_cache)
        self.plans = {str(p.state.path): p for p in plans}

    def track_revs(self, tracks: list[dict]) -> int:
        """Number the tracks that changed since the last /api/state: one revision per call."""
        changed = [t for t in tracks if self.sent.get(t["path"], (None,))[0] != t]
        if changed:
            self.rev += 1
            for t in changed:
                self.sent[t["path"]] = (t, self.rev)
        return self.rev

    def store_cover_of(self, path: str) -> str:
        """The store the chosen cover of this file comes from ("Beatport"), or ""."""
        name = (self.cover_src.get(path) or "").split(" (")[0]
        return name if self.covers.get(path) and name in sources.META_SOURCES.values() else ""

    def needs_cover(self, path: str) -> bool:
        p = self.plans.get(path)
        return bool(p) and any(c.pending and not c.excluded and c.key in ("cover:missing", "cover:small")
                               for c in p.changes)

    def find_covers(self):
        """Look up missing / small covers on Apple Music and Deezer, in the background.
        One lookup per release (same artist + album), results land in the preview."""
        with self.lock:
            if (self.job["running"] and self.job.get("gen") == self.gen) \
                    or "find_cover" not in rules.active_rules(self.auto_clean, self.options):
                return
            groups: dict[tuple, list[str]] = {}
            for path, plan in self.plans.items():
                if path in self.tried or path in self.found or path in self.covers or not self.needs_cover(path):
                    continue
                t = plan.target
                key = (sources.norm(t.get("album_artist") or t.get("artist", "")), sources.norm(t.get("album", ""))) \
                    if t.get("album") else (path,)
                groups.setdefault(key, []).append(path)
            if not groups:
                return
            job = self.job = {"running": True, "done": 0, "total": sum(len(v) for v in groups.values()),
                              "gen": self.gen}

        def run():
            import requests
            s = requests.Session()
            try:
                for paths in groups.values():
                    if job["gen"] != self.gen:       # another folder was opened meanwhile
                        return
                    hit = None
                    for p in paths[:3]:      # any track of the release may match; 3 tries are enough
                        with self.lock:
                            if p not in self.plans:
                                continue
                            t = dict(self.plans[p].target)
                        while True:
                            try:
                                hit = sources.find_cover(t.get("artist", ""), t.get("title", ""), s)
                                break
                            except sources.Unavailable as u:
                                if not u.wait:            # offline: stop, "Rileggi" tries again
                                    job["error"] = "offline"
                                    return
                                time.sleep(min(u.wait, sources.PAUSE) + 0.5)   # rate limited: wait
                        if hit:
                            hit = (rules.normalize_cover(hit[0]), hit[1])
                            break
                    with self.lock:
                        if job["gen"] != self.gen:
                            return
                        for p in paths:
                            self.tried.add(p)
                            if hit and p not in self.covers:
                                self.found[p] = hit
                        job["done"] += len(paths)
                        if hit:
                            self.replan()
            except Exception:
                log.exception("cover lookup failed")
            finally:
                with self.lock:
                    job["running"] = False

        threading.Thread(target=run, daemon=True).start()

    def wants_store(self, path: str) -> bool:
        """A track worth "Cerca dati online": artist and title known, some store field still
        empty, and not looked up yet in this folder. The search starts only from the button
        (nothing to wait for that you did not ask for)."""
        p = self.plans.get(path)
        if not p or path in self.store or path in self.store_miss:
            return False
        t = p.target
        return bool(t.get("artist") and t.get("title")) and any(not t.get(f) for f in rules.STORE_FIELDS)

    def find_meta(self, paths: list[str], recognize: bool = False, auto: bool = False, source: str = ""):
        """"Cerca dati online" for the selected tracks, in the background, one at a time
        (the stores do not like many requests at once). Results land in the preview.
        recognize: "Recognize by sound" instead (AcoustID + MusicBrainz)."""
        with self.lock:
            if self.meta_job["running"]:
                return False
            todo = [p for p in paths if p in self.plans]
            # the source is chosen in "Get data from…" each time
            src_key = source if source in sources.META_SOURCES else self.options.get("meta_source", "")
            only = sources.META_SOURCES.get(src_key, "")
            job = self.meta_job = {"running": True, "done": 0, "total": len(todo), "found": 0, "source": only,
                                   "gen": self.gen, "errors": {}, "kind": "recognize" if recognize else "store", "source_key": src_key,
                                   "auto": auto, "missed": [],
                                   # Beatport, Traxsource: the tracks not found are offered in the store window
                                   "pick_missed": not recognize and src_key in sources.AUTO_PICK_SOURCES,
                                   "current": "", "stop": False, "needs_user": False}
            key = self.options.get("acoustid_key", "")
            if not auto:
                # the results come in later: the step is pushed now, with the preview before them
                where = only or T("online stores")
                label = (Tn(len(todo), "Recognize by sound", "Recognize by sound on {n} tracks") if recognize
                         else Tn(len(todo), "Data from {source}", "Data from {source} on {n} tracks", source=where))
                self.history.push({"kind": "preview", "before": self.snapshot(), "merge": None, "label": label})

        def run():
            s = sources._session()
            try:
                for p in todo:
                    with self.lock:
                        if job["gen"] != self.gen or p not in self.plans:
                            job["done"] += 1
                            continue
                        if job["stop"]:             # "Ferma"
                            break
                        plan = self.plans[p]
                        t = dict(plan.target)
                        duration = plan.state.duration
                        job["current"] = " – ".join(x for x in (t.get("artist"), t.get("title")) if x) \
                            or Path(p).name
                    stop = False
                    try:
                        if recognize:
                            c, errs = self._recognize(s, p, key), {}
                        else:
                            for attempt in range(2):
                                c, errs = sources.find_meta(t.get("artist", ""), t.get("title", ""), duration,
                                                            t.get("store_id", ""), s, only=only,
                                                            isrc=t.get("isrc", ""))
                                # no store could answer and some are resting after "too many requests":
                                # wait for the first one once and retry, instead of calling it "not found"
                                resting = [sources._paused[k] - time.monotonic() for k, v in errs.items()
                                           if sources._paused.get(k, 0) > time.monotonic()]
                                if c or not resting or len(errs) < (1 if only else len(sources.META_CHAIN)) or attempt \
                                        or job["gen"] != self.gen:
                                    break
                                time.sleep(min(min(resting), sources.PAUSE) + 1)
                    except (musicbrainz.NoKey, musicbrainz.NoFpcalc) as e:
                        c, errs, stop = None, {"AcoustID": str(e)}, True
                    except sources.NeedsUser:
                        # Cloudflare wants a person: this track and the ones left go on by hand
                        with self.lock:
                            job["needs_user"] = True
                            rest = todo[todo.index(p):]
                            job["missed"].extend(x for x in rest if x not in job["missed"])
                            job["done"] = job["total"]
                        break
                    except Exception as e:
                        log.exception("store lookup failed")
                        c, errs = None, {"": str(e)[:120]}
                    cover = self._store_cover(c, p) if c and not recognize else None
                    with self.lock:
                        if job["gen"] != self.gen:
                            return
                        job["done"] += 1
                        job["errors"].update(errs)
                        if c:
                            job["found"] += 1
                            self.store[p] = c
                            self.store_miss.pop(p, None)
                            if cover and p not in self.covers:
                                self.covers[p], self.cover_src[p] = cover
                        else:
                            job["missed"].append(p)
                            # "not_found" / "not_recognized": the page says it in its language
                            self.store_miss[p] = ("not_recognized" if recognize else "not_found") if not errs \
                                else "; ".join(f"{k}: {v}" if k else v for k, v in errs.items())
                        self.replan()
                    if stop:
                        with self.lock:
                            job["done"] = job["total"]
                        break
                    if c and c.get("mb_artists"):
                        self._learn_artists(s, c["mb_artists"])
                    time.sleep(0.7)          # gentle with the stores
            finally:
                with self.lock:
                    job["running"] = False
                HIDDEN.close()          # the hidden Beatport window, if the search used it

        threading.Thread(target=run, daemon=True).start()
        return True

    def _store_cover(self, m: dict, path: str) -> tuple[bytes, str] | None:
        """The cover of a track found on Beatport or Traxsource by the automatic search, taken
        as the store window takes it: proposed for every track found, also over the cover in
        the file (data and cover in one go). It lands in the preview,
        Annulla takes it back; never over a cover chosen by hand in this folder."""
        if m.get("source") not in [sources.META_SOURCES[k] for k in sources.AUTO_PICK_SOURCES] \
                or not m.get("cover") or path in self.covers:
            return None
        try:
            data = sources.download_image(m["cover"], m.get("url", ""))
            info = formats.image_info(data)
            if info.width:
                return data, f"{m['source']} ({info.width}×{info.height})"
        except Exception:
            log.info("cover from %s failed", m.get("url"), exc_info=True)
        return None

    def _recognize(self, s, path: str, key: str) -> dict | None:
        c = musicbrainz.identify(s, path, key)
        if not c:
            return None
        m = sources.meta_of(c)
        m["recognized"] = True
        m["field_src"] = {k: "AcoustID" for k in ("artist", "title", *m["fields"])}
        return m

    def _learn_artists(self, s, artists: list[dict]):
        """Canonical MusicBrainz spelling and aliases of the artists found: the suggestions use them."""
        for a in artists[:4]:
            if not a.get("id") or a["id"] in self.vocab.known_ids():
                continue
            try:
                name, aliases = musicbrainz.artist_names(s, a["id"])
            except Exception as e:
                log.info("musicbrainz artist %s: %r", a.get("id"), e)
                continue
            if name:
                self.vocab.learn_names(a["id"], name, aliases)

    def entry(self, path: str) -> core.Entry:
        for e in self.entries:
            if str(e.path) == path:
                return e
        raise KeyError(path)


def migrate_old_names(home: Path | None = None) -> None:
    """The app was "Crate Freak" (with a space) from 0.2 to 0.4: move its settings, word list,
    journal and window storage, and the backup folder, to the new "CrateFreak" names.
    The journal of the last Applica points into the backup folder: its paths are updated."""
    if os.environ.get("CRATEFREAK_SETTINGS") or (home is None and sys.platform != "darwin"):
        return
    home = home or Path.home()
    support = home / "Library" / "Application Support"
    old_dir, new_dir = support / "Crate Freak", support / APP_NAME
    old_bk, new_bk = home / "Music" / "Crate Freak Backup", home / "Music" / core.BACKUP_DIRNAME
    try:
        if old_dir.is_dir() and not new_dir.exists():
            old_dir.rename(new_dir)
        if old_bk.is_dir() and not new_bk.exists():
            old_bk.rename(new_bk)
            j = new_dir / "last-apply.json"
            if j.is_file():
                j.write_text(j.read_text(encoding="utf-8").replace(
                    json.dumps(str(old_bk))[1:-1], json.dumps(str(new_bk))[1:-1]), encoding="utf-8")
        old_logs = home / "Library" / "Logs" / "Crate Freak"
        if old_logs.is_dir() and not (home / "Library" / "Logs" / APP_NAME).exists():
            old_logs.rename(home / "Library" / "Logs" / APP_NAME)
    except OSError:
        log.exception("moving the old Crate Freak folders failed")


migrate_old_names()
S = Session()
MAIN_WINDOW = None          # pywebview main window, when running as an app
PICKER_JS = (UI_DIR / "picker.js").read_text(encoding="utf-8")


def _picker_js() -> str:
    """The picker script with the texts of the interface language (the store page can't ask the app)."""
    return f"window.__mmI18n={json.dumps(i18n.catalog(i18n.current()), ensure_ascii=False)};" + PICKER_JS


class PickerApi:
    """Bridge exposed to the store page opened in the cover window (window.pywebview.api)."""

    def __init__(self, paths: list[str]):
        self._paths = list(paths)
        self._window = None

    def pick(self, url, page="", alt=""):
        try:
            data = sources.download_image(url, page)
            info = formats.image_info(data)
            if not info.width:
                return {"ok": False, "error": T("not an image")}
            host = urlparse(page).netloc.replace("www.", "") or "browser"
            with S.lock:
                before = S.snapshot()
                for p in self._paths:
                    S.covers[p] = data
                    S.cover_src[p] = f"{host} ({info.width}×{info.height})"
                S.replan()
                S.step(T("Cover from {source}", source=host), before)
            if MAIN_WINDOW is not None:
                MAIN_WINDOW.evaluate_js(
                    f"window.mmCoverPicked && window.mmCoverPicked({json.dumps(self._paths)})")
            return {"ok": True, "size": f"{info.width}×{info.height}"}
        except Exception as e:
            return {"ok": False, "error": str(e)[:160]}

    def close(self):
        if self._window is not None:
            self._window.destroy()


class MetaPickerApi(PickerApi):
    """The store page opened by "Get data from Beatport": the user opens the right track and presses
    "Use this track's data"; every field comes from that page. Several tracks: one after
    the other in the same window."""

    def __init__(self, paths: list[str], source: str):
        super().__init__(paths)
        self._source = source
        self._i = 0

    def info(self):
        p = self._paths[self._i] if self._i < len(self._paths) else ""
        t = S.plans[p].target if p in S.plans else {}
        return {"mode": "meta", "source": sources.META_SOURCES[self._source], "n": self._i + 1,
                "total": len(self._paths), "track": " – ".join(x for x in (t.get("artist"), t.get("title")) if x)}

    def pick_track(self, html, url):
        try:
            if self._i >= len(self._paths):
                return {"ok": False, "error": T("no track left to fill in")}
            p = self._paths[self._i]
            m = sources.PAGE_META[self._source](html, url)
            m["picked"] = True
            m["field_src"] = {k: m["source"] for k in m["fields"]}
            cover = b""
            if m.get("cover"):
                try:
                    cover = sources.download_image(m["cover"], url)
                except Exception:
                    log.info("cover from %s failed", url, exc_info=True)
            with S.lock:
                before = S.snapshot()
                S.store[p] = m
                S.store_miss.pop(p, None)
                if cover and formats.image_info(cover).width:
                    info = formats.image_info(cover)
                    S.covers[p] = cover
                    S.cover_src[p] = f"{m['source']} ({info.width}×{info.height})"
                S.replan()
                S.step(T("Data from {source}", source=m['source']), before)
            if MAIN_WINDOW is not None:
                MAIN_WINDOW.evaluate_js(f"window.mmMetaPicked && window.mmMetaPicked({json.dumps([p])})")
            self._i += 1
            if self._i < len(self._paths) and self._window is not None:
                t = S.plans[self._paths[self._i]].target if self._paths[self._i] in S.plans else {}
                q = sources.query_for(t.get("artist", ""), t.get("title", ""))
                self._window.load_url(sources.search_links(q)[sources.META_SOURCES[self._source]])
            return {"ok": True, "next": self._i < len(self._paths),
                    "what": " – ".join(x for x in (m.get("artist"), m.get("title")) if x)}
        except Exception as e:
            return {"ok": False, "error": str(e)[:160]}


class HiddenBrowser:
    """Beatport behind Cloudflare: its pages loaded in a hidden WebKit window, a real browser
    that passes the "Just a moment..." check the app's own requests fail (403), and read from
    there. The window never shows: while it works the app shows its own progress, and if the
    check wants a person, NeedsUser stops the search and the user goes on by hand in the store
    window. Same cookies as the store window."""

    READ = """(() => { const t = document.title || '', want = %s
      if (/just a moment|un momento|attention required|cloudflare/i.test(t)) return JSON.stringify({check: true})
      if (document.readyState !== 'complete') return '{}'
      if (want !== null) {
        let q = null; try { q = new URL(location.href).searchParams.get('q') } catch (e) {}
        if (!document.getElementById('__NEXT_DATA__') || (q || '').trim().toLowerCase() !== want) return '{}'
      }
      return JSON.stringify({html: document.documentElement.outerHTML}) })()"""
    CHECK = 12              # seconds Cloudflare's check may take on its own before it needs a person
    WAIT = 25               # seconds for a page

    def __init__(self):
        self._lock = threading.Lock()
        self._win = None

    def fetch(self, url: str, site: str = "") -> str:
        import webview
        u = urlparse(url)
        # Beatport's search: wait for the results of this very search (its page is built by script)
        want = parse_qs(u.query).get("q", [""])[0].strip().lower() if u.path.startswith("/search") and "beatport" in u.netloc else None
        js = self.READ % json.dumps(want)
        with self._lock:
            if self._win is None:
                self._win = webview.create_window(f"{site.capitalize() or 'Store'} · " + T("search"), url, hidden=True,
                                                  width=1100, height=800)
            else:
                self._win.load_url(url)
            win, start, check_since = self._win, time.monotonic(), None
            while time.monotonic() - start < self.WAIT:
                time.sleep(0.5)
                try:
                    r = json.loads(win.evaluate_js(js) or "{}")
                except Exception:
                    continue                # still loading, or between two pages
                if r.get("html"):
                    return r["html"]
                if r.get("check"):
                    check_since = check_since or time.monotonic()
                    if time.monotonic() - check_since > self.CHECK:
                        raise sources.NeedsUser(site)
            raise RuntimeError(T("the page did not open in the hidden window"))

    def close(self):
        with self._lock:
            if self._win is not None:
                try:
                    self._win.destroy()
                except Exception:
                    pass
                self._win = None


HIDDEN = HiddenBrowser()


def open_meta_picker(paths: list[str], source: str = "") -> bool:
    """"Get data from Beatport": the store search for the first track, in an app window."""
    if MAIN_WINDOW is None:
        return False
    import webview
    src = source if source in sources.PAGE_META else S.options.get("meta_source", sources.DEFAULT_META_SOURCE)
    api = MetaPickerApi(paths, src)
    t = S.plans[paths[0]].target if paths[0] in S.plans else {}
    q = sources.query_for(t.get("artist", ""), t.get("title", ""))
    win = webview.create_window(T("Data from {source}", source=sources.META_SOURCES[src]),
                                sources.search_links(q)[sources.META_SOURCES[src]],
                                js_api=api, width=1200, height=850)
    api._window = win

    def on_loaded(window):
        try:
            window.evaluate_js("window.__mmMode='meta';" + _picker_js())
        except Exception:
            pass

    win.events.loaded += on_loaded
    return True


def open_picker(url: str, title: str, paths: list[str]) -> bool:
    """Open the store page in an app window where the user picks the cover."""
    if MAIN_WINDOW is None:
        return False
    import webview
    api = PickerApi(paths)
    win = webview.create_window(title, url, js_api=api, width=1200, height=850)
    api._window = win

    def on_loaded(window):
        try:
            window.evaluate_js(_picker_js())
        except Exception:
            pass

    win.events.loaded += on_loaded
    return True


def _dup_groups() -> dict[str, tuple[int, int]]:
    """path -> (group number from 1, tracks in the group), for the duplicate tracks only."""
    items = []
    for e in S.entries:
        p, st = S.plans.get(str(e.path)), e.state
        f = p.target if p else (st.fields if st else {})
        items.append((str(e.path), f.get("artist", ""), f.get("title", ""), st.duration if st else 0.0))
    return {path: (i, len(g)) for i, g in enumerate(dupes.groups(items), 1) for path in g}


def _track_json(e: core.Entry, dups: dict | None = None) -> dict:
    p = S.plans.get(str(e.path))
    st = e.state
    dup = (dups or {}).get(str(e.path), (0, 0))
    return {
        "dup": dup[0],                  # same track elsewhere in the folder: group number, 0 = none
        "dup_n": dup[1],
        "secs": round(st.duration) if st and st.duration else 0,
        "size": st.size if st else 0,
        "path": str(e.path),
        "rel": str(e.path.relative_to(S.folder)) if S.folder else e.path.name,
        "fmt": st.fmt if st else e.path.suffix[1:],
        "fields": st.fields if st else {},
        "target": p.target if p else (st.fields if st else {}),   # fields after the clean-up (file name example)
        "issues": e.issues,
        "has_cover": bool(st and st.covers),
        "cover": (f"{st.covers[0].width}×{st.covers[0].height}" if st and st.covers else ""),
        "tag_version": st.tag_version if st else None,
        "n_changes": len(p.active) if p else 0,          # what Applica writes
        "renames": bool(p and p.rename_to),              # Applica gives the file a new name
        "n_fix": len(p.todo) if p else 0,                # badge: everything still to fix
        "fix": p.categories if p else [],                # "Cover", "ID tag", "Metadata"
        "pending": sum(c.pending for c in p.todo) if p else 0,
        "skipped": bool(S.skips.get(str(e.path))),
        "edited": str(e.path) in S.edits or S.covers.get(str(e.path)) == b"",
        "new_cover": bool(S.covers.get(str(e.path))),
        "store_cover": S.store_cover_of(str(e.path)),   # from a store, not chosen by the user
        "cover_removed": S.covers.get(str(e.path)) == b"",
        "cover_src": S.cover_src.get(str(e.path)) or (S.found[str(e.path)][1] if str(e.path) in S.found else ""),
        "store": S.store.get(str(e.path), {}).get("source", ""),
        "store_miss": S.store_miss.get(str(e.path), ""),
        "wants_store": S.wants_store(str(e.path)),    # store fields empty and not looked up yet
        "error": e.error,
        "mtime": st.mtime_ns if st else 0,
    }


def _plan_json(path: str) -> dict:
    p = S.plans.get(path)
    if not p:
        return {"changes": [], "target": {}}
    src = S.cover_src.get(path) or (S.found[path][1] if path in S.found else "")
    changes = [dict(c.__dict__) for c in p.changes]
    for c in changes:                   # a cover you chose: source · size · format
        if c["key"] == "cover:new" and src:
            c["after"] = f"{src.split(':')[0]} · {c['after']}"
    return {
        "changes": changes,
        "target": p.target,
        "extras": [x.__dict__ for x in p.state.extras],
        "cover_action": p.cover_action,
        "cover_src": S.cover_src.get(path) or (S.found[path][1] if path in S.found else ""),
        "store": {k: v for k, v in S.store.get(path, {}).items() if k != "fields"},
        "store_miss": S.store_miss.get(path, ""),
        "duration": p.state.duration,
    }


def _thumb(data: bytes, size: int) -> bytes:
    with Image.open(io.BytesIO(data)) as im:
        im = im.convert("RGB")
        im.thumbnail((size, size))
        b = io.BytesIO()
        im.save(b, "JPEG", quality=85)
        return b.getvalue()


def choose_folder(prompt: str = "") -> str:
    """Native macOS folder picker."""
    prompt = prompt or T("Choose the folder with the tracks")
    if sys.platform == "darwin":
        prompt = prompt.replace('"', "'")
        r = subprocess.run(["osascript", "-e",
                            f'POSIX path of (choose folder with prompt "{prompt}")'],
                           capture_output=True, text=True)
        return r.stdout.strip()
    return ""


def licenses() -> str:
    """The license texts made by tools/licenses.py for the packaged app; from source, the GPL only."""
    here = Path(__file__).parent
    for f in (here / "licenses.txt", here.parent / "LICENSE"):
        if f.is_file():
            return f.read_text(encoding="utf-8")
    return "GNU General Public License v3.0 or later: https://www.gnu.org/licenses/gpl-3.0.html"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    # ---------------------------------------------------------------- helpers
    def _send(self, code, body: bytes, ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode())

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    AUDIO_TYPES = {".mp3": "audio/mpeg", ".aif": "audio/aiff", ".aiff": "audio/aiff",
                   ".wav": "audio/wav", ".flac": "audio/flac"}

    def _audio(self, path: str):
        """The track itself, for the player: only files of the open folder, with byte
        ranges (WebKit asks for them to play and to jump ahead)."""
        with S.lock:
            known = any(str(e.path) == path for e in S.entries)
        f = Path(path)
        if not known or not f.is_file():
            return self._send(404, b"", "text/plain")
        size = f.stat().st_size
        start, end = 0, size - 1
        rng = self.headers.get("Range", "")
        m = re.match(r"bytes=(\d*)-(\d*)", rng)
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                start = int(m.group(1))
                end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
            else:                       # last N bytes
                start = max(0, size - int(m.group(2)))
            if start > end or start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", self.AUDIO_TYPES.get(f.suffix.lower(), "application/octet-stream"))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            with open(f, "rb") as fh:
                fh.seek(start)
                left = end - start + 1
                while left > 0:
                    chunk = fh.read(min(256 * 1024, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass                        # the player stopped or jumped elsewhere

    def _refused(self) -> bool:
        """Answers 403 unless the request comes from the app's own page. Any website open in the
        user's browser can send requests to 127.0.0.1, and a hostile domain can even resolve to it:
        without this check it could read the library or start an Apply."""
        port = self.server.server_address[1]
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        origin = self.headers.get("Origin")
        ok = (self.headers.get("Host") in hosts
              and (origin is None or origin in {f"http://{h}" for h in hosts})
              and self.headers.get("Sec-Fetch-Site", "none") in ("same-origin", "none"))
        if ok and self.command == "POST":
            # a page elsewhere cannot send this type without asking first, and nobody answers yes
            ok = self.headers.get_content_type() == "application/json"
        if not ok:
            log.warning("refused %s %s from host %r, origin %r", self.command, urlparse(self.path).path,
                        self.headers.get("Host"), origin)
            self.close_connection = True
            self._json({"error": "forbidden"}, 403)
        return not ok

    # ---------------------------------------------------------------- GET
    def do_GET(self):
        if self._refused():
            return
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path == "/api/state":
                with S.lock:
                    dups = _dup_groups()
                    tracks = [_track_json(e, dups) for e in S.entries]
                    rev = S.track_revs(tracks)
                    since = int(q["since"]) if q.get("since", "").isdigit() else None
                    if since is not None:
                        # while a search runs the window asks every 1.2 s: only the tracks
                        # that changed since its last copy, not the whole folder again
                        tracks = [t for t in tracks if S.sent[t["path"]][1] > since]
                    return self._json({"folder": str(S.folder or ""), "auto_clean": S.auto_clean,
                                       "rev": rev, "gen": S.gen, "count": len(S.entries),
                                       "partial": since is not None,
                                       "last_folder": "" if S.folder else S.last_folder(),
                                       "rules": [{"key": k, "title": T(t), "desc": T(d),
                                                  "on": S.options["rules"].get(k, rules.RULE_DEFAULTS[k])}
                                                 for k, t, d in rules.RULES],
                                       "language": S.options.get("language", i18n.AUTO), "lang": i18n.current(),
                                       "tracks": tracks,
                                       "cover_job": S.job, "meta_job": S.meta_job,
                                       "key_notation": rules.key_notation(S.options),
                                       "name_pattern": tokens.localize(rules.name_pattern(S.options)),
                                       "name_tokens": tokens.aliases(),
                                       "name_fields": tokens.braced(rules.NAME_TOKENS[:-1]),
                                       "parse_fields": tokens.braced(("track", "artist", "title", "remixer", "album", "label",
                                                                      "year", "bpm", "key", "catalog", "genre", "skip")),
                                       "acoustid_key": S.options.get("acoustid_key", ""),
                                       "meta_source": S.options.get("meta_source", sources.DEFAULT_META_SOURCE),
                                       "meta_sources": [{"key": k, "title": t, "pick": k in sources.PICK_SOURCES,
                                                         "auto_pick": k in sources.AUTO_PICK_SOURCES}
                                                        for k, t in sources.META_SOURCES.items()],
                                       "fpcalc": bool(musicbrainz.fpcalc_path()),
                                       "groups": [{"key": k, "title": T(t), "rules": r} for k, t, r in rules.RULE_GROUPS],
                                       "notations": [{"key": k, "title": T(t)} for k, t in keys.NOTATIONS.items()],
                                       "history": S.history.labels(),
                                       "organize": {**(org := S.org_settings.load()),
                                                    "pattern": tokens.localize(org["pattern"]),
                                                    "builtin": organize.presets(),
                                                    "tokens": [tokens.name(t) for t in organize.TOKENS]},
                                       "backup": str(core.DEFAULT_BACKUP), "version": __version__,
                                       "macos": platform.mac_ver()[0],
                                       "whats_new": whats_new()})
            if u.path == "/api/intro":
                return self._json({"show": show_intro()})
            if u.path == "/api/i18n":
                return self._json(i18n.messages())
            if u.path == "/api/freaky":
                return self._json({"model": freaky.model_status()})
            if u.path == "/api/licenses":
                return self._json({"text": licenses()})
            if u.path == "/api/changelog":
                return self._json({"version": __version__, "entries": changelog.all_entries()})
            if u.path == "/api/update":
                try:
                    return self._json(updater.check())
                except Exception as e:  # offline etc.: not an error for the user
                    return self._json({"current": __version__, "available": False, "error": str(e)})
            if u.path == "/api/values":
                # values already used, for the suggestions while typing (this folder first)
                with S.lock:
                    return self._json({**S.vocab.values(S.plans.values()), "_aliases": S.vocab.aliases})
            if u.path == "/api/plan":
                with S.lock:
                    return self._json(_plan_json(q["path"]))
            if u.path == "/api/cover":
                # current embedded cover, or the newly chosen one (?new=1)
                path, size = q["path"], int(q.get("size", 300))
                with S.lock:
                    plan = S.plans.get(path)
                    st = S.entry(path).state
                # the picture is read and scaled outside the lock: the list asks for dozens at once
                if q.get("new") and plan and plan.cover_action == "replace":
                    try:
                        data = plan.cover_jpeg
                    except (OSError, formats.CoverChanged):
                        data = None
                    if data:
                        key = (path, size, True, len(data))
                        if key not in S.thumbs:
                            S.thumbs[key] = _thumb(data, size)
                        return self._send(200, S.thumbs[key], "image/jpeg")
                if not st or not st.covers:
                    return self._send(404, b"")
                # embedded: known by the file version, so a cached thumbnail needs no file read
                key = (path, size, False, st.mtime_ns, st.covers[0].size_bytes)
                if key not in S.thumbs:
                    try:
                        S.thumbs[key] = _thumb(st.covers[0].data, size)
                    except (OSError, formats.CoverChanged):
                        return self._send(404, b"")
                return self._send(200, S.thumbs[key], "image/jpeg")
            if u.path == "/api/audio":
                return self._audio(q["path"])
            if u.path == "/api/img":
                data = sources.download_image(q["url"], q.get("ref", ""))
                return self._send(200, data, "image/jpeg")
            # static UI
            rel = "index.html" if u.path in ("/", "") else u.path.lstrip("/")
            f = (UI_DIR / rel).resolve()
            if UI_DIR.resolve() not in f.parents or not f.is_file():
                return self._send(404, b"not found", "text/plain")
            ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            if f.suffix == ".js":
                ctype = "text/javascript"
            return self._send(200, f.read_bytes(), ctype)
        except Exception as e:
            return self._json({"error": f"{type(e).__name__}: {e}"}, 500)

    # ---------------------------------------------------------------- POST
    def do_POST(self):
        if self._refused():
            return
        u = urlparse(self.path)
        try:
            b = self._body()
            if u.path == "/api/update/install":
                updater.install()
                threading.Timer(0.8, lambda: os._exit(0)).start()   # swap script relaunches us
                return self._json({"ok": True})
            if u.path == "/api/choose_folder":
                return self._json({"folder": choose_folder(b["prompt"]) if b.get("prompt") else choose_folder()})
            if u.path == "/api/scan":
                S.scan(b.get("folder") or str(S.folder or ""), bool(b.get("keep")))
                return self._json({"ok": True, "count": len(S.entries)})
            if u.path == "/api/auto_clean":
                with S.lock:
                    S.auto_clean = bool(b["on"])
                    S.save()
                    S.replan()
                S.find_covers()
                return self._json({"ok": True})
            if u.path == "/api/options":
                # {"rules": {rule: bool}}: which auto-clean rules apply
                with S.lock:
                    S.options["rules"].update({k: bool(v) for k, v in (b.get("rules") or {}).items()
                                               if k in rules.RULE_KEYS})
                    if b.get("key_notation") in keys.NOTATIONS:
                        S.options["key_notation"] = b["key_notation"]
                    if "name_pattern" in b:
                        pat = (b["name_pattern"] or "").strip() or rules.DEFAULT_NAME_PATTERN
                        rules.render_name(pat, {}, "")           # unknown {field}: ValueError, shown to the user
                        if "{" not in pat:
                            raise ValueError(T("the pattern needs at least one field, e.g. {example}",
                                               example=tokens.localize(rules.DEFAULT_NAME_PATTERN)))
                        S.options["name_pattern"] = pat
                    if "acoustid_key" in b:
                        k = re.sub(r"\s+", "", str(b["acoustid_key"] or ""))
                        if k and not re.fullmatch(r"[A-Za-z0-9_-]{6,64}", k):
                            raise ValueError(T("the AcoustID key has only letters and numbers, e.g. 8XaBELgH"))
                        S.options["acoustid_key"] = k
                    if b.get("meta_source") in sources.META_SOURCES:
                        S.options["meta_source"] = b["meta_source"]
                    if b.get("language") in (i18n.AUTO, *i18n.LANGUAGES):
                        # the page reloads in the new language; the preview is rebuilt in it here
                        S.options["language"] = b["language"]
                        i18n.set_language(b["language"])
                    S.save()
                    S.replan()
                S.find_covers()
                return self._json({"ok": True})
            if u.path == "/api/intro_seen":
                mark_intro_seen()
                return self._json({"ok": True})
            if u.path == "/api/news_seen":
                mark_news_seen()
                return self._json({"ok": True})
            if u.path == "/api/find_meta":
                started = S.find_meta(b["paths"], recognize=bool(b.get("recognize")), source=b.get("source") or "")
                return self._json({"ok": True, "started": started})
            if u.path == "/api/stop_meta":
                with S.lock:
                    S.meta_job["stop"] = True
                return self._json({"ok": True})
            if u.path == "/api/forget_meta":
                with S.lock:
                    before = S.snapshot()
                    store_names = tuple(sources.META_SOURCES[k] for k in sources.AUTO_PICK_SOURCES)
                    for p in b["paths"]:
                        S.store.pop(p, None); S.store_miss.pop(p, None)
                        if S.cover_src.get(p, "").startswith(store_names):     # its cover goes too
                            S.covers.pop(p, None); S.cover_src.pop(p, None)
                    S.replan()
                    S.step(T("Store data removed"), before)
                return self._json({"ok": True})
            if u.path in ("/api/name_preview", "/api/from_name"):
                # values read from the file names with a template ({track} - {artist} - {title})
                tpl = (b.get("template") or "").strip()
                if "{" not in tpl:
                    raise ValueError(T("write a pattern with at least one field, e.g. {example}",
                                       example=tokens.localize(rules.DEFAULT_NAME_PATTERN)))
                out, miss = {}, []
                for p in b["paths"]:
                    v = rules.parse_filename(Path(p).stem, tpl)
                    (out.__setitem__(p, v) if v else miss.append(p))
                if u.path == "/api/name_preview":
                    return self._json({"ok": True, "matched": len(out), "missed": len(miss),
                                       "examples": [{"file": Path(p).name, "fields": v}
                                                    for p, v in list(out.items())[:3]],
                                       "miss_examples": [Path(p).name for p in miss[:3]]})
                with S.lock:
                    before = S.snapshot()
                    for p, v in out.items():
                        S.edits.setdefault(p, {}).update(v)
                        S.edit_src.setdefault(p, {}).update({k: "filename" for k in v})
                    S.replan()
                    S.step(Tn(len(out), "From the file name", "From the file name on {n} tracks"), before)
                return self._json({"ok": True, "matched": len(out), "missed": len(miss)})
            if u.path == "/api/history":
                # {"action": "undo" | "redo"}: undo / redo the last step, whatever it was
                with S.lock:
                    r = S.undo() if b.get("action") == "undo" else S.redo()
                if r.get("rescan") and S.folder:
                    S.scan(str(S.folder), keep=True)       # files are back: read them again
                r["skipped"] = [{"file": Path(p).name, "why": w} for p, w in r.get("skipped", [])]
                return self._json(r)
            if u.path == "/api/plans":
                # proposed changes of several tracks (multi-selection preview)
                with S.lock:
                    return self._json({"plans": {p: [c.__dict__ for c in S.plans[p].changes]
                                                 for p in b["paths"] if p in S.plans}})
            if u.path == "/api/selection":
                # common value of each field across the selected tracks (None = values differ)
                with S.lock:
                    plans = [S.plans[p] for p in b["paths"] if p in S.plans]
                    common = {}
                    for name in formats.FIELDS:
                        vals = {pl.target.get(name, "") for pl in plans}
                        common[name] = vals.pop() if len(vals) == 1 else None
                    by_freaky = sorted({k for p in b["paths"] for k, v in S.edit_src.get(p, {}).items()
                                        if v == "freaky"})
                return self._json({"count": len(plans), "fields": common, "freaky": by_freaky})
            if u.path == "/api/open_meta_picker":
                paths = [p for p in b["paths"] if p in S.plans]
                if not paths:
                    return self._json({"ok": False})
                return self._json({"ok": True, "window": open_meta_picker(paths, b.get("source") or "")})
            if u.path == "/api/open_picker":
                src = b["source"]
                q = sources.query_for(b.get("artist", ""), b.get("title", ""))
                url = sources.search_links(q)[src]
                if open_picker(url, T("Cover from {source}", source=src) + f" · {q}", b["paths"]):
                    return self._json({"ok": True, "window": True})
                webbrowser.open(url) if sys.platform != "darwin" else subprocess.run(["open", url])
                return self._json({"ok": True, "window": False})
            if u.path == "/api/open":
                url = b["url"]
                if url.startswith(("https://", "http://")):
                    if sys.platform == "darwin":
                        subprocess.run(["open", url])
                    else:
                        webbrowser.open(url)
                return self._json({"ok": True})
            if u.path in ("/api/cover_from_url", "/api/cover_upload"):
                if u.path == "/api/cover_from_url":
                    url = b["url"].strip()
                    if not url.startswith(("https://", "http://")):
                        raise RuntimeError(T("the address must start with https://"))
                    data, src = sources.download_image(url), url
                else:
                    import base64
                    data, src = base64.b64decode(b["data"]), b.get("name") or "file"
                info = formats.image_info(data)
                if not info.width:
                    raise RuntimeError(T("not a valid image"))
                with S.lock:
                    before = S.snapshot()
                    for p in b["paths"]:
                        S.covers[p] = data
                        S.cover_src[p] = f"{src} ({info.width}×{info.height})"
                    S.replan()
                    S.step(T("New cover"), before)
                return self._json({"ok": True, "size": f"{info.width}×{info.height}"})
            if u.path == "/api/apply_one":
                with S.lock:
                    p = b["path"]
                    plan = S.plans.get(p)
                    if not plan or plan.empty:
                        return self._json({"path": p, "ok": True, "skipped": True})
                    try:
                        before = S.snapshot()
                        if b.get("batch"):
                            S.journal.begin(b["batch"])
                        st = core.apply(plan, core.DEFAULT_BACKUP if b.get("backup", True) else None,
                                        S.journal if b.get("batch") else None)
                        if b.get("batch") and b.get("backup", True):
                            S.disk_step("apply", b["batch"], T("Apply on {name}", name=st.path.name), before)["items"] = \
                                S.journal.load()["items"]
                        S.moved(p, st)
                        return self._json({"path": p, "new_path": str(st.path), "ok": True,
                                           "changes": len(plan.active)})
                    except Exception as ex:
                        return self._json({"path": p, "ok": False, "error": str(ex)})
            if u.path == "/api/apply_many":
                # several files per request, written at the same time: same result as apply_one
                with S.lock:
                    before = S.snapshot()
                    if b.get("batch"):
                        S.journal.begin(b["batch"])
                    todo = [S.plans[p] for p in b["paths"] if p in S.plans and not S.plans[p].empty]
                    done = core.apply_many(todo, core.DEFAULT_BACKUP if b.get("backup", True) else None,
                                           S.journal if b.get("batch") else None)
                    if b.get("batch") and b.get("backup", True) and done:
                        # one step for the whole Apply; the preview before its first part comes back with Undo
                        stp = S.disk_step("apply", b["batch"], T("Apply"), before)
                        stp["items"] = S.journal.load()["items"]
                        stp["label"] = Tn(len(stp["items"]), "Apply on 1 file", "Apply on {n} files")
                    res = [{"path": p, "ok": True, "skipped": True} for p in b["paths"]
                           if p not in S.plans or S.plans[p].empty]
                    for plan, st, err in done:
                        p = str(plan.state.path)
                        if st is None:
                            res.append({"path": p, "ok": False, "error": err})
                        else:
                            S.moved(p, st)
                            res.append({"path": p, "new_path": str(st.path), "ok": True, "changes": len(plan.active)})
                return self._json({"results": res})
            if u.path in ("/api/organize_preview", "/api/organize_run"):
                # {paths, dest, pattern[, mode, batch]}: where each track goes / copy or move it there
                with S.lock:
                    dest = organize.check_dest(b.get("dest"), S.folder)
                    pattern = b.get("pattern") or organize.DEFAULT_PATTERN
                    items = [(Path(p), S.entry(p).state) for p in b["paths"]
                             if any(str(e.path) == p for e in S.entries)]
                    plan = organize.plan(items, dest, pattern)
                    if u.path == "/api/organize_preview":
                        return self._json(plan.summary())
                    mode = "move" if b.get("mode") == "move" else "copy"
                    S.org_settings.save(dest=str(dest), pattern=pattern, mode=mode)
                    batch = b.get("batch") or str(time.time())
                    S.org_log.begin(batch, mode, dest)
                    done = organize.run(plan.moves, mode, S.org_log)
                    log_now = S.org_log.load()
                    stp = S.disk_step("organize", batch, T("Organize"))
                    n = len(log_now["items"])
                    stp.update(items=log_now["items"], dirs=log_now.get("dirs", []), mode=mode,
                               label=Tn(n, "Organize: 1 track moved", "Organize: {n} tracks moved") if mode == "move"
                               else Tn(n, "Organize: 1 track copied", "Organize: {n} tracks copied"))
                    return self._json({"results": [{"path": str(m.src), "ok": t is not None, "error": err,
                                                    "dest": str(t) if t else ""} for m, t, err in done]})
            if u.path == "/api/organize_done":
                if b.get("mode") == "move" and S.folder:
                    S.scan(str(S.folder), keep=True)        # the moved tracks left this folder
                return self._json({"ok": True})
            if u.path == "/api/organize_presets":
                presets = []
                for x in b.get("presets") or []:
                    organize.check_pattern(x.get("pattern", ""))
                    name = str(x.get("name") or x["pattern"]).strip()[:40]
                    presets.append({"name": name, "pattern": x["pattern"].strip()})
                return self._json({"ok": True, "presets": S.org_settings.save(presets=presets)["presets"]})
            if u.path == "/api/apply_done":
                with S.lock:
                    S.thumbs.clear()
                    S.replan()
                return self._json({"ok": True})
            if u.path == "/api/edit":
                # {paths, fields: {name: value}, unset: [name]}: same values on many tracks;
                # unset = the field is back to what the app proposes (no manual edit)
                with S.lock:
                    before = S.snapshot()
                    for p in b["paths"]:
                        ed = S.edits.setdefault(p, {})
                        ed.update(b.get("fields") or {})
                        for k in b.get("unset") or []:
                            ed.pop(k, None)
                        src = S.edit_src.get(p, {})
                        for k in list(b.get("fields") or {}) + list(b.get("unset") or []):
                            src.pop(k, None)
                        if not src:
                            S.edit_src.pop(p, None)
                        if not ed:
                            S.edits.pop(p, None)
                    S.replan()
                    names = sorted(set(b.get("fields") or {}) | set(b.get("unset") or []))
                    what = ", ".join(T(formats.FIELD_LABELS[n]) if n in formats.FIELD_LABELS
                                     else T("File name") if n == "filename" else n.removeprefix("extra:")
                                     for n in names[:3]) \
                        + ("…" if len(names) > 3 else "")
                    S.step(Tn(len(b["paths"]), "Edited by hand: {what}", "Edited by hand: {what} on {n} tracks", what=what),
                           before,
                           merge=("edit", tuple(sorted(b["paths"])), tuple(names)))
                return self._json({"ok": True})
            if u.path == "/api/freaky":
                # {text, paths (selection), all (every track in the list)}: the command becomes
                # edits in the preview, like the ones made by hand; nothing is written here
                try:
                    cmd = freaky.understand(b.get("text", ""))
                except freaky.NotUnderstood as ex:
                    log.info("freaky: not understood %r", b.get("text", ""))   # to improve the rules
                    return self._json({"ok": False, "model": freaky.model_status(), "hint": str(ex)})
                except Exception as ex:
                    log.exception("freaky")
                    return self._json({"ok": False, "model": freaky.model_status(), "error": str(ex)})
                paths = b.get("all") if cmd["all"] and b.get("all") else b.get("paths") or []
                if not paths:
                    return self._json({"ok": False, "empty": True})
                fields = {a["field"]: a["value"] for a in cmd["actions"] if a["field"] != "cover"}
                no_cover = any(a["field"] == "cover" for a in cmd["actions"])
                with S.lock:
                    before = S.snapshot()
                    known = {str(e.path) for e in S.entries}
                    paths = [p for p in paths if p in known]
                    for p in paths:
                        if no_cover:            # the cover goes away with Applica
                            S.covers[p] = b""
                            S.cover_src.pop(p, None)
                        if not fields:
                            continue
                        S.edits.setdefault(p, {}).update(fields)
                        # where Freaky acted: the sheet marks the field with "Freaky"
                        S.edit_src.setdefault(p, {}).update({k: "freaky" for k in fields})
                    S.replan()
                    S.step(f"Freaky: {freaky.summary(cmd['actions'], len(paths))}", before)
                return self._json({"ok": True, "paths": paths, "actions": cmd["actions"], "engine": cmd["engine"],
                                   "message": freaky.summary(cmd["actions"], len(paths))})
            if u.path == "/api/keep":
                # {paths, key, what}: ↺ in the sheet, keep what the file has. A value typed (or by
                # Freaky, a store, a chosen cover) goes away and the automatic proposal is left out:
                # it stays visible as "Proposed", to take back with one click.
                key = b["key"]
                with S.lock:
                    before = S.snapshot()
                    for p in b["paths"]:
                        if key.startswith(("field:", "extra:")) or key == "file:rename":
                            name = "filename" if key == "file:rename" else key if key.startswith("extra:") else key[6:]
                            ed = S.edits.get(p, {})
                            ed.pop(name, None)
                            if not ed:
                                S.edits.pop(p, None)
                            src = S.edit_src.get(p, {})
                            src.pop(name, None)
                            if not src:
                                S.edit_src.pop(p, None)
                        skips = S.skips.setdefault(p, set())
                        if key in ("cover:new", "cover:remove", "cover:found"):
                            S.covers.pop(p, None)
                            S.cover_src.pop(p, None)
                            skips.add("cover:found")
                        else:
                            skips.add(key)
                    S.replan()
                    S.step(Tn(len(b["paths"]), "Kept the original: {what}", "Kept the original: {what} on {n} tracks",
                              what=b.get("what") or key), before)
                return self._json({"ok": True})
            if u.path == "/api/cover_set":
                # {paths, action}: "remove" = no cover after Applica; "unset" = back to what the app proposes
                with S.lock:
                    before = S.snapshot()
                    for p in b["paths"]:
                        if b.get("action") == "remove":
                            S.covers[p] = b""
                        else:
                            S.covers.pop(p, None)
                        S.cover_src.pop(p, None)
                    S.replan()
                    S.step(T("Cover removed") if b.get("action") == "remove" else T("Previous cover"), before)
                return self._json({"ok": True})
            if u.path == "/api/reveal":
                with S.lock:
                    known = {str(e.path) for e in S.entries}
                if b.get("path") in known and sys.platform == "darwin":
                    subprocess.run(["open", "-R", b["path"]])
                return self._json({"ok": True})
            if u.path == "/api/skip":
                # {paths, key, skip}: leave an automatic change out (or take it back)
                with S.lock:
                    before = S.snapshot()
                    for p in b["paths"]:
                        skipped = S.skips.setdefault(p, set())
                        skipped.add(b["key"]) if b.get("skip", True) else skipped.discard(b["key"])
                        if not skipped:
                            S.skips.pop(p, None)
                    S.replan()
                    S.step(T("Automatic change left out") if b.get("skip", True) else T("Automatic change back"), before)
                return self._json({"ok": True})
            if u.path == "/api/reset":
                # Reset: the track back to the automatic proposal only (no edits by hand,
                # Freaky, store data or chosen cover). One step of the history.
                with S.lock:
                    before = S.snapshot()
                    for p in b["paths"]:
                        S.edits.pop(p, None); S.covers.pop(p, None); S.cover_src.pop(p, None)
                        S.skips.pop(p, None); S.edit_src.pop(p, None)
                        S.store.pop(p, None); S.store_miss.pop(p, None)
                    S.replan()
                    S.step(Tn(len(b["paths"]), "Reset track", "Reset {n} tracks"), before)
                return self._json({"ok": True})
            if u.path == "/api/search":
                with S.lock:
                    st = S.entry(b["path"]).state
                artist = b.get("artist") or (st.fields.get("artist") if st else "")
                title = b.get("title") or (st.fields.get("title") if st else "")
                res = sources.search(artist, title, b.get("sources"))
                return self._json({"query": sources.query_for(artist, title),
                                   "candidates": [c.to_dict() for c in res.candidates],
                                   "errors": res.errors, "links": res.links})
            if u.path == "/api/choose_cover":
                c = sources.Candidate(**b["candidate"])
                url = sources.resolve_cover_url(c)
                data = sources.download_image(url, c.url)
                info = formats.image_info(data)
                if not info.width:
                    raise RuntimeError(T("not a valid image"))
                with S.lock:
                    before = S.snapshot()
                    for p in b["paths"]:
                        S.covers[p] = data
                        S.cover_src[p] = f"{c.source}: {c.artist} – {c.title} ({info.width}×{info.height})"
                        if b.get("take_metadata"):
                            S.store[p] = sources.meta_of(c)     # only empty fields, as in the preview
                            S.store_miss.pop(p, None)
                    S.replan()
                    S.step(T("Cover from {source}", source=c.source), before)
                return self._json({"ok": True, "size": f"{info.width}×{info.height}"})
            if u.path == "/api/apply":
                results = []
                with S.lock:
                    for p in b["paths"]:
                        plan = S.plans.get(p)
                        if not plan:
                            continue
                        try:
                            S.journal.begin(b.get("batch") or str(time.time()))
                            st = core.apply(plan, core.DEFAULT_BACKUP if b.get("backup", True) else None,
                                            S.journal)
                            S.moved(p, st)
                            results.append({"path": p, "new_path": str(st.path), "ok": True})
                        except Exception as ex:
                            results.append({"path": p, "ok": False, "error": str(ex)})
                    S.thumbs.clear()
                    S.replan()
                return self._json({"results": results})
            return self._json({"error": "unknown endpoint"}, 404)
        except Exception as e:
            return self._json({"error": f"{type(e).__name__}: {e}"}, 500)


class Server(ThreadingHTTPServer):
    # the page loads ~40 UI SDK modules at once: with the default backlog of 5 a browser
    # such as Chrome gets "connection reset" on some of them and the interface breaks
    request_queue_size = 128
    daemon_threads = True


def _setup_logging():
    import logging
    from logging.handlers import RotatingFileHandler
    d = Path.home() / "Library" / "Logs" / APP_NAME
    try:
        d.mkdir(parents=True, exist_ok=True)
        h = RotatingFileHandler(d / "app.log", maxBytes=1_000_000, backupCount=2)
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        logging.basicConfig(level=logging.INFO, handlers=[h])
    except OSError:
        pass


def accept_folders(win) -> None:
    """A folder dropped on the window opens when the list is empty. Only the window knows the path of
    what is dropped, not the page: it hands it to folderDrop in app.js, which reads it as after
    "Choose folder…". An empty path means that no folder was among the things dropped."""
    def dropped(event):
        files = (event.get("dataTransfer") or {}).get("files") or []
        paths = [f["pywebviewFullPath"] for f in files if f.get("pywebviewFullPath")]
        if paths:
            folder = next((p for p in paths if os.path.isdir(p)), "")
            win.evaluate_js(f"folderDrop.open({json.dumps(folder)})")

    def loaded():
        try:
            win.dom.get_element("#empty-drop").events.drop += dropped     # not the document: see app.js
            # through the page's own element: the window can be loaded before app.js has run
            win.evaluate_js("document.getElementById('empty-drop').hidden = false")
        except Exception:       # the list just does not take folders
            log.exception("drag and drop of folders not available")
    win.events.loaded += loaded


def main(argv=None):
    _setup_logging()
    try:
        updater.rename_old_bundle_on_quit()
    except Exception:
        log.exception("rename of the old app bundle failed")
    plan_intro()
    if not _settings_file().exists():       # from now on the defaults of this first start are a choice
        S.save()
    argv = argv if argv is not None else sys.argv[1:]
    no_window = "--browser" in argv or "--serve" in argv
    port = next((int(a.split("=", 1)[1]) for a in argv if a.startswith("--port=")), 0)
    args = [a for a in argv if not a.startswith("--")]
    if args:
        S.scan(args[0])
    srv = Server(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"{DISPLAY_NAME} on {url}")
    try:
        if no_window:
            raise ImportError
        import webview  # pywebview
        global MAIN_WINDOW
        MAIN_WINDOW = webview.create_window(f"{DISPLAY_NAME} {__version__}", url, width=1440, height=900,
                                            min_size=(1100, 700))
        sources.BROWSER_FETCH = HIDDEN.fetch
        # the hidden Beatport window must not keep the app open once the main window is closed
        MAIN_WINDOW.events.closed += lambda *a: HIDDEN.close()
        accept_folders(MAIN_WINDOW)
        # not private: the window keeps its local storage (column widths) and the stores' cookies
        # from source (DEV): right-click → Ricarica / Ispeziona elemento, to work on the UI
        webview.start(private_mode=False, storage_path=str(_settings_file().parent / "webview"), debug=DEV)
    except ImportError:
        if "--serve" not in argv:
            webbrowser.open(url)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
    srv.shutdown()


if __name__ == "__main__":
    main()
