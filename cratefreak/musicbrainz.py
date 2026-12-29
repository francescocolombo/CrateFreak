"""MusicBrainz (open music database) and AcoustID (audio fingerprints).

MusicBrainz is the fourth source after Beatport, Apple Music and Deezer: label, catalogue
number, ISRC and original year, covers from the Cover Art Archive, and the canonical
spelling of artist names with their aliases (fed to the suggestions while you type).

"Recognize by sound" identifies a file by its sound: fpcalc (Chromaprint) makes a fingerprint,
AcoustID says which MusicBrainz recording it is. That needs an AcoustID application key,
set in Impostazioni.

Rules of both services: at most one request per second and a User-Agent naming the app.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import requests

from . import __version__
from .i18n import T
from .sources import TIMEOUT, Candidate, match, norm

log = logging.getLogger(__name__)

API = "https://musicbrainz.org/ws/2"
CAA = "https://coverartarchive.org"
ACOUSTID = "https://api.acoustid.org/v2/lookup"
# MusicBrainz asks for "app/version ( contact )": the app's public download page, no e-mail
HEADERS = {"User-Agent": f"CrateFreak/{__version__} ( https://github.com/francescocolombo/cratefreak )",
           "Accept": "application/json"}

_lock = threading.Lock()
_last = {"musicbrainz": 0.0, "acoustid": 0.0}


def _wait(service: str, gap: float = 1.05):
    """At most one request per second per service, across all threads."""
    with _lock:
        now = time.monotonic()
        sleep = _last[service] + gap - now
        if sleep > 0:
            time.sleep(sleep)
        _last[service] = time.monotonic()


def _get(s: requests.Session, path: str, **params) -> dict:
    _wait("musicbrainz")
    r = s.get(f"{API}/{path}", headers=HEADERS, timeout=TIMEOUT, params={"fmt": "json", **params})
    if r.status_code == 503:            # MusicBrainz says "slow down" with 503
        from .sources import RateLimited
        raise RateLimited(T("MusicBrainz: too many requests"))
    r.raise_for_status()
    return r.json()


def _credit(ac: list) -> str:
    """"Artist A feat. Artist B" from an artist-credit list."""
    return "".join((a.get("name") or (a.get("artist") or {}).get("name", "")) + (a.get("joinphrase") or "")
                   for a in ac or []).strip()


def _artists(ac: list) -> list[dict]:
    return [{"id": (a.get("artist") or {}).get("id", ""), "name": (a.get("artist") or {}).get("name", "")}
            for a in ac or [] if (a.get("artist") or {}).get("id")]


def _pick_release(releases: list) -> dict:
    """The original official release: Official first, then the earliest date."""
    def key(r):
        return (r.get("status") != "Official", r.get("date") or "9999")
    return min(releases or [{}], key=key)


def _quote(s: str) -> str:
    return '"' + s.replace("\\", " ").replace('"', " ") + '"'


def _candidate(rec: dict) -> Candidate:
    rel = _pick_release(rec.get("releases") or [])
    c = Candidate("MusicBrainz", _credit(rec.get("artist-credit")), rec.get("title", ""),
                  album=rel.get("title", ""), year=(rec.get("first-release-date") or rel.get("date") or "")[:4],
                  isrc=(rec.get("isrcs") or [""])[0], track_id=rec.get("id", ""),
                  duration=(rec.get("length") or 0) / 1000,
                  url=f"https://musicbrainz.org/recording/{rec.get('id', '')}")
    c.extra = {"release": rel.get("id", ""), "artists": _artists(rec.get("artist-credit"))}
    if rel.get("id"):
        c.cover = f"{CAA}/release/{rel['id']}/front-1200"
        c.thumb = f"{CAA}/release/{rel['id']}/front-250"
    return c


def search(s: requests.Session, artist: str, title: str) -> list[Candidate]:
    """Recordings with this artist and title (best matches first)."""
    from .sources import _strip_mix
    t = _strip_mix(title)
    if not artist or not t:
        return []
    j = _get(s, "recording", query=f"recording:{_quote(t)} AND artist:{_quote(artist)}", limit=8)
    return [_candidate(r) for r in j.get("recordings") or []]


def recording(s: requests.Session, mbid: str) -> Candidate:
    """One recording by id, with releases, ISRCs and artists."""
    j = _get(s, f"recording/{mbid}", inc="artist-credits+releases+isrcs")
    return _candidate(j)


def by_isrc(s: requests.Session, isrc: str) -> list[Candidate]:
    """The recordings with this ISRC (none: MusicBrainz answers 404), the first with its label."""
    try:
        j = _get(s, f"isrc/{isrc}", inc="artist-credits+releases+isrcs")
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            return []
        raise
    cands = [_candidate(r) for r in j.get("recordings") or []]
    for c in cands:
        if not c.isrc or c.isrc.upper() != isrc:
            c.isrc = isrc               # the recording may list several codes: this one matched
    if cands:
        add_label(s, cands[0])
    return cands[:3]


def add_label(s: requests.Session, c: Candidate) -> Candidate:
    """Label and catalogue number come from the release: one more request, only for the match."""
    rid = (getattr(c, "extra", None) or {}).get("release")
    if rid:
        try:
            j = _get(s, f"release/{rid}", inc="labels")
            li = next((x for x in j.get("label-info") or [] if x.get("label")), {})
            c.label = (li.get("label") or {}).get("name", "") or c.label
            cat = li.get("catalog-number") or ""
            c.catalog = "" if cat.lower() in ("[none]", "none") else cat
        except Exception as e:
            log.info("musicbrainz release %s: %r", rid, e)
    return c


def meta(s: requests.Session, artist: str, title: str) -> list[Candidate]:
    """For the data chain: the matching recordings, the best one with its label."""
    from .sources import META_MIN
    cands = search(s, artist, title)
    good = [c for c in cands if match(c, artist, title) >= META_MIN]
    if good:
        add_label(s, good[0])
    return good[:3]


def catalog(s: requests.Session, artist: str, title: str) -> list[Candidate]:
    """For the cover chain: recordings whose release has a front cover on the Cover Art Archive."""
    return [c for c in search(s, artist, title) if c.cover]


def artist_names(s: requests.Session, mbid: str) -> tuple[str, list[str]]:
    """(canonical name, aliases) of an artist: "Kerri Chandler", ["Kerri 'Kaoz 6:23' Chandler", ...]."""
    j = _get(s, f"artist/{mbid}", inc="aliases")
    name = j.get("name", "")
    aliases = [a.get("name", "") for a in j.get("aliases") or []]
    return name, [a for a in dict.fromkeys(aliases) if a and a != name]


# ------------------------------------------------------------------ AcoustID: "Riconosci brano"

class NoKey(Exception):
    """No AcoustID key in Impostazioni."""


class NoFpcalc(Exception):
    """fpcalc (Chromaprint) not found next to the app or on the PATH."""


def fpcalc_path() -> str | None:
    here = [Path(getattr(sys, "_MEIPASS", "")) / "fpcalc", Path(sys.executable).parent / "fpcalc",
            Path(__file__).resolve().parent.parent / "packaging" / "bin" / "fpcalc"]
    for p in here:
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
    return shutil.which("fpcalc")


def fingerprint(path: str | Path) -> tuple[float, str]:
    exe = fpcalc_path()
    if not exe:
        raise NoFpcalc(T("fpcalc not found"))
    out = subprocess.run([exe, "-json", str(path)], capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        err = (out.stderr or "fpcalc: error").strip()
        if "Empty fingerprint" in err:
            raise RuntimeError(T("audio too short or too quiet to recognize"))
        raise RuntimeError(err[:200])
    j = json.loads(out.stdout)
    return float(j["duration"]), j["fingerprint"]


def identify(s: requests.Session, path: str | Path, key: str) -> Candidate | None:
    """The MusicBrainz recording that sounds like this file, or None."""
    if not key:
        raise NoKey(T("the AcoustID key is missing"))
    duration, fp = fingerprint(path)
    _wait("acoustid", 0.34)             # AcoustID: 3 requests per second
    r = s.post(ACOUSTID, timeout=TIMEOUT, headers={"User-Agent": HEADERS["User-Agent"]},
               data={"client": key, "duration": int(duration), "fingerprint": fp, "meta": "recordingids"})
    r.raise_for_status()
    j = r.json()
    if j.get("status") != "ok":
        msg = (j.get("error") or {}).get("message", "error")
        raise RuntimeError(f"AcoustID: {msg}")
    best = max(j.get("results") or [], key=lambda x: x.get("score", 0), default=None)
    if not best or best.get("score", 0) < 0.6 or not best.get("recordings"):
        return None
    c = recording(s, best["recordings"][0]["id"])
    c.score = round(float(best["score"]), 3)
    return add_label(s, c)
