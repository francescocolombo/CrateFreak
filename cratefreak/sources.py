"""Cover (and basic metadata) lookup on the stores:
Beatport, Traxsource, Bandcamp, Juno Download.

Each source returns Candidates. Nothing is written to files here: the user picks a
candidate in the preview, and only then is the image downloaded and embedded.
The sites change their pages from time to time; each parser is isolated so one
broken site never blocks the others.
"""
from __future__ import annotations

import io
import json
import re
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
from urllib.parse import urlencode, urljoin

import requests
from bs4 import BeautifulSoup

from .i18n import T

import logging

log = logging.getLogger("cratefreak.sources")

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.5 Safari/605.1.15")
TIMEOUT = 12


@dataclass
class Candidate:
    source: str
    artist: str
    title: str
    mix: str = ""
    album: str = ""
    label: str = ""
    year: str = ""
    genre: str = ""
    bpm: str = ""
    key: str = ""
    remixer: str = ""
    catalog: str = ""
    isrc: str = ""
    track_id: str = ""          # id on the store (kept in the file to match again for sure)
    duration: float = 0.0       # seconds, 0 = unknown
    url: str = ""               # page on the store
    thumb: str = ""             # small image for the list
    cover: str = ""             # best known full image (may need resolve())
    score: float = 0.0
    needs_resolve: bool = False
    extra: dict = field(default_factory=dict)   # source-specific (MusicBrainz: release, artists)

    def to_dict(self):
        return asdict(self)


def _session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9",
                      "Accept": "text/html,application/json;q=0.9,*/*;q=0.8"})
    return s


SEARCH_PAGES = {
    "Beatport": "https://www.beatport.com/search/tracks?q={q}",
    "Traxsource": "https://www.traxsource.com/search/tracks?term={q}",
    "Bandcamp": "https://bandcamp.com/search?q={q}&item_type=t",
    "Juno": "https://www.junodownload.com/search/?q%5Ball%5D%5B%5D={q}",
}


def search_links(q: str) -> dict[str, str]:
    """Store search pages, for the user to open in their own browser."""
    from urllib.parse import quote_plus
    return {k: v.format(q=quote_plus(q)) for k, v in SEARCH_PAGES.items()}


def _explain(e: Exception) -> str:
    code = getattr(getattr(e, "response", None), "status_code", None)
    if code in (403, 429, 503):
        return T("the site does not accept automatic searches: open it in the browser")
    if isinstance(e, requests.Timeout):
        return T("the site does not respond")
    return f"{type(e).__name__}: {e}"[:200]


def _txt(el) -> str:
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip() if el else ""


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\((original|extended)( mix)?\)", " ", s)
    s = s.replace("&", " and ").replace(" feat. ", " ").replace(" ft. ", " ")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def query_for(artist: str, title: str) -> str:
    t = re.sub(r"\s*[\(\[](original|extended)( mix)?[\)\]]", "", title or "", flags=re.I)
    return f"{artist} {t}".strip()


def score(c: Candidate, artist: str, title: str) -> float:
    want_a, want_t = norm(artist), norm(title)
    got_t = norm(f"{c.title} {c.mix}") if c.mix else norm(c.title)
    a = SequenceMatcher(None, want_a, norm(c.artist)).ratio() if want_a else 0.5
    t = max(SequenceMatcher(None, want_t, got_t).ratio(),
            SequenceMatcher(None, want_t, norm(c.title)).ratio()) if want_t else 0.5
    return round(0.45 * a + 0.55 * t, 3)


# ------------------------------------------------------------------ Beatport

def _bp_size(uri: str, px: int = 1400) -> str:
    uri = uri.replace("{w}", str(px)).replace("{h}", str(px)).replace("{x}", str(px)).replace("{y}", str(px))
    return re.sub(r"/image_size/\d+x\d+/", f"/image_size/{px}x{px}/", uri)


# Beatport sits behind Cloudflare, which answers the app's own requests with 403 and its
# "Just a moment..." check (seen on a real Mac; other taggers
# making the same request fail the same way). A real browser passes the check: the app installs here a
# function that loads a page in a hidden WebKit window and gives back its HTML.
BROWSER_FETCH = None            # callable(url, site) -> html, or None outside the app window


class NeedsUser(Exception):
    """The store's page wants a person (Cloudflare's check): the automatic search stops and the
    user goes on by hand in the store window."""
_blocked: set[str] = set()      # sites Cloudflare refused once: straight to the browser


def _cloudflare(e: Exception) -> bool:
    r = getattr(e, "response", None)
    return r is not None and r.status_code in (403, 503) and (
        "cloudflare" in (r.headers.get("server") or "").lower() or "cf-mitigated" in r.headers)


def _store_html(s: requests.Session, site: str, url: str, browser: bool) -> str:
    """The page's HTML: asked directly, or in the hidden window once Cloudflare said no."""
    browser = browser and BROWSER_FETCH is not None
    if not (site in _blocked and browser):
        try:
            r = s.get(url, timeout=TIMEOUT)
            r.raise_for_status()
            return r.text
        except requests.HTTPError as e:
            if not (browser and _cloudflare(e)):
                raise
            _blocked.add(site)
            log.info("%s behind Cloudflare: searching in the hidden window", site)
    return BROWSER_FETCH(url, site)


def beatport(s: requests.Session, q: str, browser: bool = False) -> list[Candidate]:
    """browser: if Cloudflare refuses, search in the hidden window. Only for "Cerca su Beatport",
    which the user starts: never for the covers looked up on their own when a folder opens."""
    if not q.strip():
        return []
    html = _store_html(s, "beatport", "https://www.beatport.com/search/tracks?" + urlencode({"q": q, "per-page": 25}),
                       browser)
    soup = BeautifulSoup(html, "html.parser")
    tag = soup.find("script", id="__NEXT_DATA__")
    if not tag:
        raise RuntimeError(T("the Beatport page has changed (no __NEXT_DATA__)"))
    data = json.loads(tag.string or tag.get_text())
    queries = data["props"]["pageProps"]["dehydratedState"]["queries"]
    items = []
    for qd in queries:
        d = (qd.get("state") or {}).get("data") or {}
        if isinstance(d, dict) and isinstance(d.get("data"), list):
            items = d["data"]
            break
    out = []
    for it in items:
        rel = it.get("release") or {}
        img = rel.get("release_image_uri") or ((rel.get("image") or {}).get("dynamic_uri")) or ""
        artists = ", ".join(a.get("artist_name") or a.get("name", "") for a in (it.get("artists") or [])
                            if (a.get("artist_type_name") or "Artist") != "Remixer")
        genre = it.get("genre") or []
        remixers = ", ".join(a.get("artist_name") or a.get("name", "") for a in
                             (it.get("remixers") or [a for a in (it.get("artists") or [])
                                                     if a.get("artist_type_name") == "Remixer"]))
        ms = it.get("length_ms") or it.get("length") or 0
        if isinstance(ms, str):
            mm = re.fullmatch(r"(\d+):(\d{2})", ms.strip())
            ms = (int(mm.group(1)) * 60 + int(mm.group(2))) * 1000 if mm else 0
        out.append(Candidate(
            source="Beatport",
            remixer=remixers,
            catalog=it.get("catalog_number") or rel.get("catalog_number") or "",
            isrc=it.get("isrc") or "",
            track_id=str(it.get("track_id") or it.get("id") or ""),
            duration=(ms or 0) / 1000,
            artist=artists,
            title=it.get("track_name") or it.get("name", ""),
            mix=it.get("mix_name") or "",
            album=rel.get("release_name") or "",
            label=((it.get("label") or {}).get("label_name")) or "",
            year=(it.get("publish_date") or it.get("release_date") or "")[:10],
            genre=(genre[0].get("genre_name") if genre and isinstance(genre, list) else ""),
            bpm=str(it.get("bpm") or ""),
            key=it.get("key_name") or "",
            url=f"https://www.beatport.com/track/x/{it.get('track_id')}" if it.get("track_id") else "",
            thumb=_bp_size(img, 250) if img else "",
            cover=_bp_size(img, 1400) if img else "",
        ))
    return out


# ------------------------------------------------------------------ Traxsource

def traxsource(s: requests.Session, q: str, browser: bool = False) -> list[Candidate]:
    if not q.strip():
        return []
    html = _store_html(s, "traxsource", "https://www.traxsource.com/search/tracks?" + urlencode({"term": q}), browser)
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for row in soup.select("div.trk-row")[:25]:
        a = row.select_one("div.title a")
        if not a:
            continue
        version = row.select_one("div.title span.version")
        mix = _txt(version)
        title = _txt(a)
        if mix and title.endswith(mix):
            title = title[: -len(mix)].strip()
        img = row.select_one("div.thumb img")
        thumb = (img.get("data-src") or img.get("src") or "") if img else ""
        rel = row.select_one("div.ttl-info a, div.thumb a")
        kb = _txt(row.select_one("div.key-bpm"))
        key, bpm = "", ""
        m = re.match(r"(.+?)\s*(\d{2,3})$", kb)
        if m:
            key, bpm = m.group(1).strip(), m.group(2)
        tid = re.search(r"/track/(\d+)", a.get("href", ""))
        dur = re.search(r"\((\d+):(\d{2})\)", _txt(row.select_one("div.title")))
        out.append(Candidate(
            source="Traxsource",
            track_id=tid.group(1) if tid else "",
            duration=int(dur.group(1)) * 60 + int(dur.group(2)) if dur else 0.0,
            artist=", ".join(_txt(x) for x in row.select("div.artists a")),
            title=title, mix=mix.strip("() "),
            label=_txt(row.select_one("div.label")),
            year=_txt(row.select_one("div.r-date")).replace("Pre-order for ", "")[:10],
            genre=_txt(row.select_one("div.genre")),
            bpm=bpm, key=key,
            url=urljoin("https://www.traxsource.com", a.get("href", "")),
            thumb=urljoin("https://www.traxsource.com", thumb) if thumb else "",
            cover=urljoin("https://www.traxsource.com", (rel.get("href") if rel else "") or a.get("href", "")),
            needs_resolve=True,
        ))
    return out


def _traxsource_resolve(s: requests.Session, page_url: str) -> str:
    r = s.get(page_url, timeout=TIMEOUT)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    # track page links to the release; the release page has the big image
    rel = soup.select_one("div.ttl-info a[href^='/title/'], a[href^='/title/']")
    if rel and "/title/" not in page_url:
        return _traxsource_resolve(s, urljoin("https://www.traxsource.com", rel["href"]))
    img = soup.select_one("div.t-image img") or soup.find("meta", property="og:image")
    src = (img.get("src") or img.get("content") or "") if img else ""
    if not src:
        raise RuntimeError(T("{source} cover not found", source="Traxsource"))
    return urljoin("https://www.traxsource.com", src)


# ------------------------------------------------------------------ Bandcamp

def _bc_size(url: str, code: int = 10) -> str:
    # f4.bcbits.com/img/a123456789_16.jpg : _10 = 1200px, _0 = original
    return re.sub(r"_(\d+)\.(jpg|png)$", f"_{code}.jpg", url)


def bandcamp(s: requests.Session, q: str) -> list[Candidate]:
    r = s.post("https://bandcamp.com/api/bcsearch_public_api/1/autocomplete_elastic",
               json={"fan_id": None, "full_page": False, "search_filter": "t", "search_text": q},
               timeout=TIMEOUT)
    r.raise_for_status()
    results = ((r.json().get("auto") or {}).get("results")) or []
    out = []
    for it in results[:20]:
        # album art lives at a<art_id>_<size>.jpg (the "img" field is a different id space)
        img = f"https://f4.bcbits.com/img/a{it['art_id']}_10.jpg" if it.get("art_id") else ""
        out.append(Candidate(
            source="Bandcamp",
            artist=it.get("band_name", ""),
            title=it.get("name", ""),
            album=it.get("album_name") or "",
            url=it.get("item_url_path") or it.get("item_url_root") or "",
            thumb=_bc_size(img, 3) if img else (it.get("img") or ""),
            cover=img,
            needs_resolve=not img,
        ))
    return out


def _bandcamp_resolve(s: requests.Session, page_url: str) -> str:
    r = s.get(page_url, timeout=TIMEOUT)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    ld = soup.find("script", type="application/ld+json")
    if ld:
        img = json.loads(ld.string or ld.get_text()).get("image")
        if isinstance(img, list):
            img = img[0]
        if img:
            return _bc_size(img, 10)
    og = soup.find("meta", property="og:image")
    if og and og.get("content"):
        return _bc_size(og["content"], 10)
    raise RuntimeError(T("{source} cover not found", source="Bandcamp"))


# ------------------------------------------------------------------ Juno

def juno(s: requests.Session, q: str) -> list[Candidate]:
    r = s.get("https://www.junodownload.com/search/",
              params={"q[all][]": q, "solrorder": "relevancy", "items_per_page": 25},
              headers={"Referer": "https://www.junodownload.com/"}, timeout=TIMEOUT)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    out = []
    for item in soup.select("div.jd-listing-item")[:25]:
        a = item.select_one("a.juno-title")
        if not a:
            continue
        img = item.select_one("img.li-img")
        small = (img.get("data-src") or img.get("src") or "") if img else ""
        big = ""
        if small and "/" in small:
            stem = small.rsplit("/", 1)[-1].rsplit(".", 1)[0]
            big = f"https://imagescdn.junodownload.com/full/{stem}-BIG.jpg"
        info = [_txt(x) for x in item.select("div.col.text-right div.text-sm")]
        year = genre = ""
        if info:
            parts = [p.strip() for p in re.split(r"\s{2,}|\n|<br>", info[0]) if p.strip()]
            m = re.search(r"\b(19|20)\d{2}\b", info[0])
            year = m.group(0) if m else ""
            genre = parts[-1] if len(parts) > 1 else ""
        out.append(Candidate(
            source="Juno",
            artist=_txt(item.select_one("div.juno-artist")),
            title=_txt(a), album=_txt(a),
            label=_txt(item.select_one("a.juno-label")),
            year=year, genre=genre,
            url=urljoin("https://www.junodownload.com", a.get("href", "")),
            thumb=small, cover=big or small,
        ))
    return out


SOURCES = {"Beatport": beatport, "Traxsource": traxsource, "Bandcamp": bandcamp, "Juno": juno}


@dataclass
class SearchResult:
    candidates: list[Candidate] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)
    links: dict[str, str] = field(default_factory=dict)


def search(artist: str, title: str, sources: list[str] | None = None, limit: int = 24) -> SearchResult:
    """Query every source in parallel, rank by similarity to artist/title."""
    q = query_for(artist, title)
    names = sources or list(SOURCES)
    res = SearchResult(links=search_links(q))
    s = _session()

    def run(name):
        try:
            return name, SOURCES[name](s, q), None
        except Exception as e:
            log.warning("search %s failed: %r", name, e)
            return name, [], _explain(e)

    with ThreadPoolExecutor(max_workers=max(1, len(names))) as ex:
        for name, cands, err in ex.map(run, names):
            if err:
                res.errors[name] = err
            elif not cands:
                res.errors[name] = T("no results")
            for c in cands:
                c.score = score(c, artist, title)
                res.candidates.append(c)
    res.candidates.sort(key=lambda c: c.score, reverse=True)
    res.candidates = res.candidates[:limit]
    return res


# ------------------------------------------------------------------ automatic covers
# Apple (iTunes Search API) and Deezer publish free search APIs meant for apps:
# no key, no scraping. Labels deliver the same artwork to every shop, so the cover
# found there is normally the one Beatport & co. show.

CATALOG_HEADERS = {"User-Agent": "CrateFreak/1.0 (cover lookup)", "Accept": "application/json"}


def _strip_mix(title: str) -> str:
    return re.sub(r"\s*[\(\[](original|extended|radio)( mix| edit)?[\)\]]", "", title or "", flags=re.I).strip()


def apple(s: requests.Session, artist: str, title: str) -> list[Candidate]:
    r = s.get("https://itunes.apple.com/search", headers=CATALOG_HEADERS, timeout=TIMEOUT,
              params={"term": query_for(artist, title), "media": "music", "entity": "song", "limit": 15})
    r.raise_for_status()
    out = []
    for x in r.json().get("results", []):
        art = x.get("artworkUrl100") or ""
        if art:
            out.append(Candidate("Apple Music", x.get("artistName", ""), x.get("trackName", ""),
                                 track_id=str(x.get("trackId") or ""),
                                 duration=(x.get("trackTimeMillis") or 0) / 1000,
                                 album=x.get("collectionName", ""), genre=x.get("primaryGenreName", ""),
                                 year=(x.get("releaseDate") or "")[:4], url=x.get("trackViewUrl", ""),
                                 thumb=art, cover=re.sub(r"/\d+x\d+bb\.", "/1000x1000bb.", art)))
    return out


def deezer(s: requests.Session, artist: str, title: str) -> list[Candidate]:
    def ask(q):
        r = s.get("https://api.deezer.com/search", headers=CATALOG_HEADERS, timeout=TIMEOUT,
                  params={"q": q, "limit": 15})
        r.raise_for_status()
        j = r.json()
        if j.get("error"):          # Deezer answers 200 with {"error": ...} when over its quota
            raise RateLimited(str(j["error"]))
        return j.get("data") or []
    t = _strip_mix(title)
    data = ask(f'artist:"{artist}" track:"{t}"') if artist and t else []
    data = data or ask(query_for(artist, title))
    out = []
    for x in data:
        al = x.get("album") or {}
        if al.get("cover_xl"):
            out.append(Candidate("Deezer", (x.get("artist") or {}).get("name", ""), x.get("title", ""),
                                 album=al.get("title", ""), url=x.get("link", ""),
                                 thumb=al.get("cover_medium", ""), cover=al["cover_xl"]))
    return out


_store_s: requests.Session | None = None


def _store_session() -> requests.Session:
    """One browser-like session for the store pages (Beatport...), reused between lookups."""
    global _store_s
    if _store_s is None:
        _store_s = _session()
    return _store_s


def beatport_catalog(s: requests.Session, artist: str, title: str) -> list[Candidate]:
    """Beatport search as a catalog: same answer as the manual search, artist + title."""
    return beatport(_store_session(), query_for(artist, title))


def musicbrainz_catalog(s: requests.Session, artist: str, title: str) -> list[Candidate]:
    from . import musicbrainz
    return musicbrainz.catalog(s, artist, title)


# Search order: Beatport first, then Apple Music, then Deezer, for covers and data;
# MusicBrainz (Cover Art Archive) last, from 0.5.0
CATALOGS = {"Beatport": beatport_catalog, "Apple Music": apple, "Deezer": deezer,
            "MusicBrainz": musicbrainz_catalog}


# ------------------------------------------------------------------ store metadata
# "Cerca dati online": BPM, key, label, catalogue number... for the selected tracks.
# Beatport and Traxsource have DJ data (BPM, key); Deezer's public API is the fallback for
# label, year, genre and ISRC. A match must be close on artist AND title; the mix
# ("Extended Mix") and the duration break ties. Nothing is written: the values land in
# the preview, and only in empty fields.

META_MIN = 0.82


def _deezer_meta(s: requests.Session, artist: str, title: str) -> list[Candidate]:
    cands = deezer(s, artist, title)
    for c in cands[:5]:
        m = re.search(r"/track/(\d+)", c.url)
        if not m or match(c, artist, title) < META_MIN:
            continue
        t = _deezer_get(s, f"track/{m.group(1)}")
        return [_deezer_detail(s, c, t)] if t else []       # one detailed answer is enough
    return []


def _deezer_get(s: requests.Session, path: str) -> dict | None:
    """A Deezer API object; None when Deezer has no such thing ("no data")."""
    r = s.get(f"https://api.deezer.com/{path}", headers=CATALOG_HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    t = r.json()
    err = t.get("error")
    if err:
        if isinstance(err, dict) and err.get("code") == 800:      # "no data": not found
            return None
        raise RateLimited(str(err))
    return t


def _deezer_detail(s: requests.Session, c: Candidate, t: dict) -> Candidate:
    """Fill the candidate with the track's details, plus label and genre from its album."""
    al = t.get("album") or {}
    label = genre = ""
    if al.get("id"):
        ra = s.get(f"https://api.deezer.com/album/{al['id']}", headers=CATALOG_HEADERS, timeout=TIMEOUT)
        if ra.ok and not ra.json().get("error"):
            a = ra.json()
            label = a.get("label") or ""
            genre = ((a.get("genres") or {}).get("data") or [{}])[0].get("name", "")
    c.track_id, c.isrc, c.label, c.genre = str(t.get("id", "")), t.get("isrc") or "", label, genre
    c.year = (t.get("release_date") or "")[:10]
    c.bpm = str(int(t["bpm"])) if t.get("bpm") else ""
    c.duration = float(t.get("duration") or 0)
    return c


def _deezer_from_isrc(s: requests.Session, isrc: str) -> list[Candidate]:
    t = _deezer_get(s, f"track/isrc:{isrc}")
    if not t or not t.get("id"):
        return []
    al = t.get("album") or {}
    c = Candidate("Deezer", (t.get("artist") or {}).get("name", ""), t.get("title", ""),
                  album=al.get("title", ""), url=t.get("link", ""),
                  thumb=al.get("cover_medium", ""), cover=al.get("cover_xl", ""))
    return [_deezer_detail(s, c, t)]


def _beatport_from_isrc(s: requests.Session, isrc: str) -> list[Candidate]:
    return beatport(_store_session(), isrc, browser=True)


def _musicbrainz_from_isrc(s: requests.Session, isrc: str) -> list[Candidate]:
    from . import musicbrainz
    return musicbrainz.by_isrc(s, isrc)


def clean_isrc(value: str) -> str:
    """The ISRC as the catalogues write it (12 characters, no dashes), or "" if it is not one."""
    v = re.sub(r"[\s-]", "", value or "").upper()
    return v if re.fullmatch(r"[A-Z]{2}[A-Z0-9]{3}\d{7}", v) else ""


# Asked first when the file has an ISRC, as OneTagger does: an exact code, nothing to guess.
# Apple Music's public search has no ISRC lookup.
ISRC_LOOKUP = {"Beatport": _beatport_from_isrc, "Deezer": _deezer_from_isrc,
               "MusicBrainz": _musicbrainz_from_isrc}


def _apple_meta(s: requests.Session, artist: str, title: str) -> list[Candidate]:
    return apple(s, artist, title)


def _beatport_meta(s: requests.Session, artist: str, title: str) -> list[Candidate]:
    return beatport(_store_session(), query_for(artist, title), browser=True)


# Asked in this order; the first good match gives its values, the next ones only fill
# what is still missing (Apple Music has no BPM, key or label; Deezer adds label and ISRC).
def _musicbrainz_meta(s: requests.Session, artist: str, title: str) -> list[Candidate]:
    from . import musicbrainz
    return musicbrainz.meta(s, artist, title)


META_CHAIN = [("Beatport", _beatport_meta), ("Apple Music", _apple_meta), ("Deezer", _deezer_meta),
              ("MusicBrainz", _musicbrainz_meta)]
META_FIELDS = ("album", "remixer", "label", "genre", "year", "bpm", "key", "catalog", "isrc")


def _mix_of(title: str) -> str:
    m = re.search(r"[\(\[]([^\)\]]*(?:mix|edit|remix|dub|version|rework|vip)[^\)\]]*)[\)\]]\s*$", title or "", re.I)
    return norm(m.group(1)) if m else ""


def meta_score(c: Candidate, artist: str, title: str, duration: float = 0) -> float:
    """0..1: artist and title must both match; same mix and close duration add a little."""
    base = match_mix(c, artist, title)
    want_mix = _mix_of(title)
    if want_mix and c.mix:
        base += 0.05 if norm(c.mix) == want_mix else -0.05
    elif not want_mix and c.mix and norm(c.mix) in ("original mix", "original"):
        base += 0.01
    if duration and c.duration:
        base += 0.04 if abs(duration - c.duration) <= 3 else (-0.04 if abs(duration - c.duration) > 20 else 0)
    return round(base, 3)


# ------------------------------------------------------------------ one source for the metadata
# The user picks ONE source, in "Update data from…", each time
# and every field of the track comes from it, never a mix. Beatport answers the app's requests
# with Cloudflare's check: its pages are then read in a hidden window (see BROWSER_FETCH).
# Traxsource left out: its data could not be taken reliably; it stays
# among the sites for covers
META_SOURCES = {"beatport": "Beatport", "apple": "Apple Music", "deezer": "Deezer"}
PICK_SOURCES: tuple[str, ...] = ()           # only opened in a window: the user picks the track
# Searched by the app on every track; their window
# opens only for the tracks the search could not find.
AUTO_PICK_SOURCES = ("beatport",)
DEFAULT_META_SOURCE = "beatport"


def _next_data(html: str) -> dict:
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        raise RuntimeError(T("the Beatport page has changed (no __NEXT_DATA__)"))
    return json.loads(m.group(1))


def beatport_track(t: dict, url: str = "") -> dict:
    """meta_of() dict, plus the cover address, from a Beatport track page's track object."""
    people = t.get("artists") or []
    names = lambda kind: ", ".join(a.get("name", "") for a in people if (a.get("type") or "Artist") == kind)
    rel = t.get("release") or {}
    img = rel.get("image_url") or ""
    remixers = ", ".join(a.get("name", "") for a in (t.get("remixers") or [])) or names("Remixer")
    c = Candidate(source="Beatport", artist=names("Artist"), title=t.get("track_name") or t.get("name") or "",
                  mix=t.get("mix_name") or "", album=rel.get("name") or "",
                  label=((t.get("label") or rel.get("label") or {}).get("name")) or "",
                  year=(rel.get("release_date") or t.get("publish_date") or "")[:10],
                  genre=((t.get("genre") or {}).get("name")) or "",
                  bpm=str(t.get("bpm") or ""), key=t.get("key") if isinstance(t.get("key"), str) else ((t.get("key") or {}).get("name") or ""),
                  remixer=remixers, catalog=rel.get("catalog_number") or t.get("catalog_number") or "",
                  isrc=t.get("isrc") or "", track_id=str(t.get("track_id") or t.get("id") or ""),
                  duration=(t.get("track_length_ms") or t.get("length_ms") or 0) / 1000, url=url,
                  cover=img.replace("{w}x{h}", "1400x1400"))
    m = meta_of(c)
    m["cover"] = c.cover
    return m


def beatport_page_meta(html: str, url: str) -> dict:
    """The track shown on a Beatport track page (its HTML, as the app window loaded it)."""
    tid = (re.search(r"/track/[^/]+/(\d+)", url) or [None, ""])[1]
    pp = (_next_data(html).get("props") or {}).get("pageProps") or {}
    found = []
    if isinstance(pp.get("track"), dict):
        found.append(pp["track"])
    for q in ((pp.get("dehydratedState") or {}).get("queries") or []):
        d = (q.get("state") or {}).get("data")
        if isinstance(d, dict) and ("track_name" in d or "bpm" in d):
            found.append(d)
    for t in found:
        if not tid or str(t.get("track_id") or t.get("id")) == tid:
            return beatport_track(t, url)
    raise RuntimeError(T("open a track's page on Beatport, then press again"))


PAGE_META = {"beatport": beatport_page_meta}


def find_meta(artist: str, title: str, duration: float = 0, store_id: str = "",
              session: requests.Session | None = None, only: str = "",
              isrc: str = "") -> tuple[dict | None, dict[str, str]]:
    """Store data for a track: (meta_of() dict or None, {store: error}).

    Beatport, then Apple Music, then Deezer. The first good match is the track; the
    others, when they find the same track, only fill fields still empty (ISRC from
    Deezer...). store_id ("beatport:123") saved in the file wins over any similarity,
    and so does the file's ISRC, looked up first where the store can."""
    s = session or requests.Session()
    errors: dict[str, str] = {}
    want_src, _, want_id = (store_id or "").partition(":")
    isrc = clean_isrc(isrc)
    found: dict | None = None
    for name, fn in META_CHAIN:
        if only and name != only:
            continue
        if _paused.get(name, 0) > time.monotonic():
            errors[name] = T("paused: too many requests")
            continue
        best = None
        if isrc and name in ISRC_LOOKUP:
            try:
                best = next((c for c in ISRC_LOOKUP[name](s, isrc) if clean_isrc(c.isrc) == isrc), None)
            except NeedsUser:
                raise
            except Exception as e:      # the search by artist and title below may still work
                if _limited(e):
                    _paused[name] = time.monotonic() + PAUSE
                log.info("find_meta %s by ISRC failed: %r", name, e)
            if best:
                best.score = 1.0
                best.extra["by_isrc"] = True
        try:
            cands = [] if best else fn(s, artist, title)
        except NeedsUser:
            raise
        except Exception as e:
            if _limited(e):
                _paused[name] = time.monotonic() + PAUSE
            errors[name] = _explain(e)
            log.info("find_meta %s failed: %r", name, e)
            continue
        if best is None and want_id and name.lower() == want_src.lower():
            best = next((c for c in cands if c.track_id == want_id), None)
            if best:
                best.score = 1.0
        if best is None:
            for c in cands:
                c.score = meta_score(c, artist, title, duration)
            best = max(cands, key=lambda c: c.score, default=None)
            if best and best.score < META_MIN:
                best = None
        if best is None:
            continue
        m = meta_of(best)
        if found is None:
            found = m
            found["field_src"] = {k: name for k, v in m["fields"].items() if v}
        else:
            if m.get("mb_artists") and not found.get("mb_artists"):
                found["mb_artists"] = m["mb_artists"]
            for k, v in m["fields"].items():
                if v and not found["fields"].get(k):
                    found["fields"][k] = v
                    found["field_src"][k] = name
        if all(found["fields"].get(k) for k in ("bpm", "key", "label", "genre", "year", "isrc")):
            break
    return found, errors


def meta_of(c: Candidate) -> dict:
    """What the plan needs from a store match."""
    m = {"source": c.source, "id": c.track_id, "artist": c.artist, "title": c.title, "mix": c.mix,
         "url": c.url, "score": c.score,
         "fields": {"album": c.album, "remixer": c.remixer, "label": c.label, "genre": c.genre,
                    "year": c.year[:4], "bpm": c.bpm, "key": c.key, "catalog": c.catalog, "isrc": c.isrc}}
    if c.extra.get("artists"):
        m["mb_artists"] = c.extra["artists"]          # canonical names for the suggestions
    if c.extra.get("by_isrc"):
        m["by_isrc"] = True                           # found by the file's ISRC, not by similarity
    if c.cover and not c.needs_resolve:
        m["cover"] = c.cover
    return m
MATCH_MIN = 0.8


def match(c: Candidate, artist: str, title: str) -> float:
    """Both artist and title must match: the lower of the two similarities (0..1)."""
    wa, wt = norm(artist), norm(_strip_mix(title))
    ga, gt = norm(c.artist), norm(_strip_mix(c.title))
    if not wa or not wt or not ga or not gt:
        return 0.0
    a = 1.0 if (wa in ga or ga in wa) else SequenceMatcher(None, wa, ga).ratio()
    t = 1.0 if wt == gt or same_title(title, c.title) else SequenceMatcher(None, wt, gt).ratio()
    return min(a, t)


# Title cleaning in steps, as OneTagger does: the two titles are compared after each step,
# and being equal at any step is a sure match. Each step only takes away what never tells
# two tracks apart (case, "The", "Original Mix", the featured artist, punctuation); the mix
# name ("Dub", "Extended") stays, so a dub never passes for the original.
_TITLE_STEPS = (
    lambda t: re.sub(r"\s+", " ", t.lower().replace("-", " ")).strip(),
    lambda t: re.sub(r"^(a|an|the) ", "", t),
    lambda t: re.sub(r"\s*[\(\[]?original( (mix|version|edit))?[\)\]]?\s*$", "", t).strip(),
    lambda t: re.sub(r"\s*[\(\[]?\b(feat|ft|featuring)\b\.?\s[^\(\)\[\]]*[\)\]]?", " ", t).strip(),
    norm,
)


def title_steps(title: str) -> list[str]:
    out, t = [], title or ""
    for step in _TITLE_STEPS:
        t = step(t)
        out.append(t)
    return out


def same_title(a: str, b: str) -> bool:
    """True when the two titles are equal after the same cleaning step."""
    return any(x and x == y for x, y in zip(title_steps(a), title_steps(b)))


def match_mix(c: Candidate, artist: str, title: str) -> float:
    """match(), also trying the store's title with its mix: "Hey Hey" + "Dub Mix"."""
    from dataclasses import replace
    return max(match(c, artist, title),
               match(replace(c, title=f"{c.title} ({c.mix})"), artist, title) if c.mix else 0)


class RateLimited(Exception):
    pass


class Unavailable(Exception):
    """No catalog could be asked: `wait` seconds until one is free again, 0 = offline."""
    def __init__(self, wait: float = 0):
        super().__init__(wait)
        self.wait = wait


PAUSE = 60                      # seconds a catalog rests after saying "too many requests"
MIN_SIDE = 500                  # a found cover smaller than this is not worth proposing
_paused: dict[str, float] = {}


def _limited(e: Exception) -> bool:
    r = getattr(e, "response", None)
    return isinstance(e, RateLimited) or (r is not None and r.status_code in (403, 429))


def _side(data: bytes) -> int:
    from PIL import Image
    try:
        with Image.open(io.BytesIO(data)) as im:
            return min(im.size)
    except Exception:
        return 0


def find_cover(artist: str, title: str, session: requests.Session | None = None
               ) -> tuple[bytes, str] | None:
    """First good match on Apple Music, then Deezer: (image bytes, "Apple Music: Artist – Title").
    None = no match. Raises Unavailable when no catalog could be asked (offline / rate limited)."""
    if not (artist or "").strip() or not (title or "").strip():
        return None                 # nothing to search with (it used to ask Beatport for "")
    s = session or requests.Session()
    asked = False
    for name, fn in CATALOGS.items():
        if _paused.get(f"cover {name}", 0) > time.monotonic():
            continue
        try:
            cands = fn(s, artist, title)
        except Exception as e:  # offline, rate limit...: try the next catalog
            if _limited(e):     # its own pause: "Cerca su Beatport" must not wait for it
                _paused[f"cover {name}"] = time.monotonic() + PAUSE
            log.info("find_cover %s failed: %r", name, e)
            continue
        asked = True
        best = max(cands, key=lambda c: match_mix(c, artist, title), default=None)
        if best and match_mix(best, artist, title) >= MATCH_MIN:
            try:
                r = s.get(best.cover, headers=CATALOG_HEADERS, timeout=TIMEOUT)
                r.raise_for_status()
                if _side(r.content) >= MIN_SIDE:
                    return r.content, f"{name}: {best.artist} – {best.title}"
            except Exception as e:
                log.info("find_cover download %s failed: %r", name, e)
    if not asked:
        now = time.monotonic()
        waits = [t - now for t in _paused.values() if t > now]
        raise Unavailable(min(waits) if waits else 0)
    return None


def resolve_cover_url(c: Candidate) -> str:
    if not c.needs_resolve:
        return c.cover
    s = _session()
    if c.source == "Traxsource":
        return _traxsource_resolve(s, c.cover or c.url)
    if c.source == "Bandcamp":
        return _bandcamp_resolve(s, c.url)
    return c.cover


def download_image(url: str, referer: str = "") -> bytes:
    s = _session()
    r = s.get(url, headers={"Referer": referer} if referer else {}, timeout=TIMEOUT)
    r.raise_for_status()
    if not r.headers.get("content-type", "image").startswith("image") and r.content[:3] != b"\xff\xd8\xff":
        raise RuntimeError(T("not an image: {type}", type=r.headers.get('content-type')))
    return r.content
