"""Cleaning rules: turn a TagState into a proposed Plan. Nothing is written here.

Every proposed change carries a short reason, shown in the preview in the interface language.
"""
from __future__ import annotations

import hashlib
import io
import re
import threading
import unicodedata
from collections import Counter, OrderedDict, defaultdict
from dataclasses import dataclass, field

from PIL import Image

from . import keys, tokens
from .formats import FIELD_LABELS, FIELDS, TagState, image_info
from .i18n import N_, T

COVER_MAX = 1000
COVER_MIN = 500
JPEG_QUALITY = 90

URL_RE = re.compile(
    r"(https?://\S+|www\.\S+|\b[\w-]+\.(?:com|net|org|info|ru|to|cc|io|fm|biz|co\.uk|de|it)\b\S*)",
    re.I)
# Comments that are only store / promo / rip boilerplate.
JUNK_COMMENT_RE = re.compile(
    r"^\s*(?:"
    r"(?:downloaded|purchased|bought|ripped|uploaded|encoded|tagged)\b.*"
    r"|(?:visit|get it|buy|out now|free download|promo(?: only)?|for promotional use)\b.*"
    r"|.*\b(?:beatport|traxsource|juno(?:download)?|bandcamp|zippyshare|soulseek|"
    r"djcity|bpm supreme|zipdj|promo ?only|amazon|itunes|7digital|"
    r"mp3tag|ripped by)\b.*"
    r"|[0-9a-f]{8}(?: [0-9a-f]{8})+"   # iTunes-style hex garbage
    r")\s*$", re.I)
# Bracketed junk inside titles/artists: "[www.site.com]", "(promo)", "- Free Download".
BRACKET_JUNK_RE = re.compile(
    r"\s*[\[(](?:[^\])]*(?:www\.|https?://|\.com|\.net|\.ru)[^\])]*|promo|free download|"
    r"exclusive|out now|full version|preview)[\])]\s*", re.I)
TRAILING_JUNK_RE = re.compile(r"\s+-\s+(?:free download|out now|www\.\S+)\s*$", re.I)
INVISIBLE_RE = re.compile(r"[​-‏‪-‮⁠﻿\x00-\x1f]")

# Extra tag items always removed (store links, Windows Media leftovers...).
JUNK_ID3_PREFIXES = ("WXXX", "WCOM", "WCOP", "WOAF", "WOAR", "WOAS", "WORS", "WPAY", "WPUB",
                     "TENC", "TSSE", "TOWN", "TRSN", "TRSO", "TOFN")
JUNK_PRIV_OWNERS = ("WM/", "www.amazon", "AverageLevel", "PeakValue", "PRIV:google",
                    "XMP", "ZuneAlbum", "ZuneMedia", "PromoOnly")
JUNK_VORBIS = {"ENCODER", "ENCODED-BY", "ENCODEDBY", "ENCODING", "WWW", "URL", "PURCHASEURL",
               "SOURCE", "SOURCEMEDIA", "RIPPER", "COMMENTS", "UPLOADER", "LOGFILE", "TOOL"}
# Never touched: DJ software data (cue points, beatgrids, analysis).
PROTECTED = ("GEOB", "PRIV:TRAKTOR", "TXXX:SERATO", "TXXX:Serato", "TXXX:rekordbox",
             "TXXX:INITIALKEY", "TXXX:initialkey", "TXXX:EnergyLevel", "TXXX:ENERGYLEVEL",
             "SERATO", "TRAKTOR", "REKORDBOX")


# What every "Applica" fixes. Each rule can be switched off in the settings.
# (key, title, description) — shown in that order in the settings dialog, translated there.
RULES = [
    ("id3v23", N_("ID3v2.3 tags, no ID3v1"),
     N_("MP3, AIFF and WAV: the format that Apple Music, Traktor and the others all read the same way. "
        "The old ID3v1 goes: some apps read it instead of the right one.")),
    ("clean_text", N_("Clean up the text"),
     N_("Double spaces, invisible characters, promo text, links and fake values like “Unknown Artist”; "
        "store comments. Also fixes BPM, track number, year and genre.")),
    ("junk_fields", N_("Clean up the tag"),
     N_("One value per field, where every app reads it; store links, encoder and Windows Media data go. "
        "Traktor, Serato and rekordbox cues and beatgrids always stay.")),
    ("cover", N_("Fix the cover"),
     N_("A single cover, JPEG, 1000 pixels at most. Never enlarged.")),
    ("find_cover", N_("Find missing covers automatically"),
     N_("When you open a folder, for tracks with no cover or a small one: it looks for one on the stores and "
        "suggests it in the track sheet.")),
    ("artist_in_title", N_("Remove the artist repeated in the title"),
     N_("When the Title is “Artist - Title”.")),
    ("align_album_artist", N_("Align Album artist with Artist"),
     N_("If it is empty or different. Compilations (Various Artists) stay as they are.")),
    ("harmonize", N_("Make tracks consistent"),
     N_("The same artist, label or genre written in different ways (capitals, accents, & or and) "
        "becomes the same everywhere.")),
    ("from_filename", N_("Fill in Artist and Title from the file name"),
     N_("Only if they are empty and the file is named like “01 - Artist - Title”.")),
    ("mix_in_title", N_("Version in the title"),
     N_("When you take data from a store, adds the version the store gives to the title, e.g. “Title (Extended Mix)”: "
        "so in your DJ software you can tell Original, Extended and Radio Edit apart. Only if the title has no "
        "brackets yet.")),
    ("backup", N_("Keep a copy of the originals"),
     N_("Before writing, copies the files to the backup folder. Also needed to undo an Apply (⌘Z) after it "
        "was written.")),
    ("rename_file", N_("Rename the file"),
     N_("The name follows the pattern below. Afterwards Traktor and Apple Music no longer find the file: in "
        "Traktor use “Check Consistency” → “Relocate”, in Apple Music add the folder again.")),
]
# Settings, in groups (each rule in exactly one)
RULE_GROUPS = [
    ("tag", N_("Tags and key"), ["id3v23", "junk_fields"]),
    ("text", N_("Text"), ["clean_text", "artist_in_title",
                          "align_album_artist", "harmonize", "from_filename"]),
    ("cover", N_("Covers"), ["cover", "find_cover"]),
    ("store", N_("Online stores"), ["mix_in_title"]),
    ("file", N_("File name"), ["rename_file"]),
    ("backup", N_("Backup"), ["backup"]),
]
DEFAULT_NAME_PATTERN = "{artist} - {title}"
RULE_KEYS = [k for k, _, _ in RULES]
# Off by default: Album artist, and renaming, because a DJ library looks for its tracks under the old names
RULE_DEFAULTS = {k: k not in ("align_album_artist", "rename_file") for k in RULE_KEYS}
# one switch in Impostazioni, more than one job: they go on and off together
LINKED = {"id3v23": ("strip_id3v1",), "junk_fields": ("dedupe",), "clean_text": ("remove_links", "clean_comments")}


STORE_FIELDS = ("album", "remixer", "label", "genre", "year", "bpm", "key", "catalog", "isrc")


def name_pattern(options: dict | None) -> str:
    p = ((options or {}).get("name_pattern") or "").strip()
    return p if "{" in p else DEFAULT_NAME_PATTERN


def edit_action(origin: str, value: str = "x") -> tuple[str, str]:
    """(action shown, source) of an edit that was not typed: "freaky", "filename", "store:<name>"."""
    if origin == "freaky":
        return ("Freaky" if value else T("Freaky: clear field")), "freaky"
    if origin == "filename":
        return T("From the file name"), "filename"
    if origin.startswith("store:"):
        return T("From {source}", source=origin[6:]), origin[6:]
    return origin, "auto"


def key_notation(options: dict | None) -> str:
    n = (options or {}).get("key_notation", keys.DEFAULT_NOTATION)
    return n if n in keys.NOTATIONS else keys.DEFAULT_NOTATION


def active_rules(auto_clean: bool = True, options: dict | None = None) -> set[str]:
    """Rules that apply: none with auto-clean off, else those not switched off."""
    if not auto_clean:
        return set()
    options = options or {}
    rules = options.get("rules", options)
    on = {k for k in RULE_KEYS if rules.get(k, RULE_DEFAULTS[k])}
    return on | {x for k in on for x in LINKED.get(k, ())}


CATEGORIES = {"cover": N_("Cover"), "tag": N_("ID tag"), "meta": N_("Metadata"), "file": N_("File name")}   # display order


@dataclass
class Change:
    what: str              # label shown in preview
    before: str
    after: str
    action: str            # what is done, short: "Remove link", "Convert to ID3v2.3"
    category: str = "meta"  # "cover" | "tag" | "meta"
    key: str = ""          # stable id, used to leave it out: "field:album", "id3v23", "extra:WXXX:"
    manual: bool = False   # typed or chosen by the user ("Annulla modifiche manuali" undoes it)
    excluded: bool = False  # automatic change the user chose not to apply
    pending: bool = False   # a problem that needs the user (no cover): nothing to write yet
    source: str = "auto"    # who proposed it: "auto", "freaky", "filename" or a store's name


@dataclass
class Plan:
    state: TagState
    target: dict[str, str]
    remove: list[str]
    cover_action: str            # "keep" | "replace" | "remove"
    _cover_jpeg: bytes | None = field(default=None, repr=False)
    changes: list[Change] = field(default_factory=list)
    touch: set[str] = field(default_factory=set)   # fields rewritten in the file
    id3_version: int = 3
    strip_v1: bool = True
    rename_to: str | None = None     # new file name (same folder), None = keep the name
    set_extra: dict[str, str] = field(default_factory=dict)   # extra items changed by hand
    # the embedded cover to convert: done on first use (Applica, the "Dopo" picture), not for
    # every file at every preview rebuild; the preview already shows the size it will have
    cover_from: "Cover | None" = field(default=None, repr=False)

    @property
    def cover_jpeg(self) -> bytes | None:
        """The JPEG that Applica writes (cover_action "replace")."""
        if self._cover_jpeg is None and self.cover_from is not None:
            self._cover_jpeg = normalize_cover(self.cover_from.data)
        return self._cover_jpeg

    @property
    def active(self) -> list[Change]:
        """What Applica writes."""
        return [c for c in self.changes if not c.excluded and not c.pending]

    @property
    def todo(self) -> list[Change]:
        """Everything still to fix: what will be written plus problems waiting for the user."""
        return [c for c in self.changes if not c.excluded]

    @property
    def categories(self) -> list[str]:
        cats = {c.category for c in self.todo}
        return [T(CATEGORIES[k]) for k in CATEGORIES if k in cats]

    @property
    def empty(self) -> bool:
        return not self.active


# ------------------------------------------------------------- text helpers

def clean_text(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "")
    s = INVISIBLE_RE.sub("", s)
    s = s.replace(" ", " ")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def clean_title_like(s: str) -> str:
    s = clean_text(s)
    s = BRACKET_JUNK_RE.sub(" ", s)
    s = TRAILING_JUNK_RE.sub("", s)
    return re.sub(r"\s+", " ", s).strip(" -")


def clean_comment(s: str) -> str:
    s = clean_text(s)
    if not s or JUNK_COMMENT_RE.match(s) or URL_RE.fullmatch(s):
        return ""
    s = URL_RE.sub("", s)
    return re.sub(r"\s+", " ", s).strip(" -|,;")


def clean_bpm(s: str) -> str:
    s = clean_text(s).replace(",", ".")
    try:
        f = float(s)
    except ValueError:
        return s
    return str(int(f)) if f == int(f) else s


def clean_track(s: str) -> str:
    s = clean_text(s)
    m = re.fullmatch(r"0*(\d+)(?:\s*/\s*0*(\d+))?", s)
    if not m:
        return s
    return m.group(1) + (f"/{m.group(2)}" if m.group(2) else "")


def clean_year(s: str) -> str:
    s = clean_text(s)
    m = re.match(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?", s)
    return m.group(0) if m else s


def clean_genre(s: str) -> str:
    """ID3v1 numeric references like "(17)" or "17" -> genre name."""
    from mutagen.id3 import TCON
    s = clean_text(s)
    if re.fullmatch(r"\(?\d+\)?.*|\(RX\)|\(CR\)", s):
        names = TCON(encoding=0, text=[s]).genres
        return ", ".join(names) if names else s
    return s


PLACEHOLDER_RE = re.compile(
    r"^(?:unknown(?: (?:album|artist|label|genre))?|untitled|no ?name|n/?a|none|null|-+|\?+|"
    r"promo(?: only)?|free download|various|track ?\d*|audio ?track|sconosciuto|senza titolo)$", re.I)
VA_RE = re.compile(r"^(?:various(?: artists)?|va|v\.a\.|artisti vari|compilation)$", re.I)
TEXT_FIELDS_SMART = ("title", "artist", "remixer", "album", "album_artist", "label", "genre", "grouping")


def smart_clean(name: str, value: str, on: set[str] | None = None) -> tuple[str, str]:
    """(new value, reason) — reason is "" when nothing changed.

    on: active rules (None = all).
    """
    on = active_rules() if on is None else on
    cur = value or ""
    new, reason = cur, ""
    if name == "comment":
        if "clean_comments" in on:
            new = clean_comment(cur)
            reason = (T("Remove promo") if not new else T("Remove link")) if new != cur else ""
        return new, reason
    if "clean_text" in on:
        if name == "year" and re.fullmatch(r"0+", clean_text(cur)):
            return "", T("Remove invalid year")
        new = clean_field(name, cur)
        reason = T("Clean up text") if new != cur else ""
    if "remove_links" in on and name in TEXT_FIELDS_SMART and new:
        if URL_RE.fullmatch(new.strip()):
            return "", T("Remove link")
        if URL_RE.search(new):
            new = URL_RE.sub(" ", new)
            new = re.sub(r"[\[(]\s*[\])]", " ", new)          # brackets left empty
            new = re.sub(r"\s+", " ", new).strip(" -|/:[(")
            reason = T("Remove link")
        if name in ("album", "album_artist", "label", "genre", "artist", "remixer") \
                and PLACEHOLDER_RE.fullmatch(new.strip()):
            return "", T("Remove fake value")
    return new, reason


def clean_field(name: str, value: str) -> str:
    if name == "comment":
        return clean_comment(value)
    if name in ("title", "artist", "remixer", "album", "album_artist"):
        return clean_title_like(value)
    if name == "bpm":
        return clean_bpm(value)
    if name == "track":
        return clean_track(value)
    if name == "year":
        return clean_year(value)
    if name == "genre":
        return clean_genre(value)
    if name == "isrc":
        return re.sub(r"[\s-]", "", clean_text(value)).upper()
    return clean_text(value)


def _is_protected(key: str) -> bool:
    return key.startswith(PROTECTED) or key.upper().startswith(tuple(p.upper() for p in PROTECTED))


def _is_junk_extra(state: TagState, key: str, value: str) -> tuple[str, str] | None:
    """Return (rule, reason) if this extra item should go, else None."""
    if _is_protected(key):
        return None
    if state.fmt == "flac":
        if key == "METADATA_BLOCK_PICTURE":
            return "cover", T("Remove duplicate cover")
        if key in JUNK_VORBIS:
            return "junk_fields", T("Remove field")
        if URL_RE.search(value):
            return "junk_fields", T("Remove field")
        return None
    if key.startswith("COMM"):
        return "clean_comments", T("Remove comment")
    if key.startswith(JUNK_ID3_PREFIXES):
        return "junk_fields", T("Remove field")
    if key.startswith("PRIV") and any(o.lower() in key.lower() for o in JUNK_PRIV_OWNERS):
        return "junk_fields", T("Remove field")
    if key.startswith("TXXX") and URL_RE.search(value):
        return "junk_fields", T("Remove field")
    return None


# ------------------------------------------------------------- covers

_COVER_CACHE: "OrderedDict[tuple, bytes]" = OrderedDict()
_COVER_CACHE_MAX = 400          # ~ the covers of a big folder; each is a few hundred KB at most
_cover_lock = threading.Lock()


def normalize_cover(data: bytes, max_side: int = COVER_MAX) -> bytes:
    """Any image -> RGB baseline JPEG, longest side <= max_side (never upscaled).
    The preview is rebuilt at every change, so the same image is converted only once."""
    k = (hashlib.blake2b(data, digest_size=16).digest(), max_side)
    with _cover_lock:
        hit = _COVER_CACHE.get(k)
        if hit is not None:
            _COVER_CACHE.move_to_end(k)
            return hit
    with Image.open(io.BytesIO(data)) as im:
        if im.format == "JPEG" and max(im.size) > max_side * 2:
            im.draft("RGB", (max_side, max_side))       # decode a JPEG already scaled down: much faster
        im = im.convert("RGB")
        if max(im.size) > max_side:
            # reducing_gap: a fast box reduction first, then Lanczos; same result to the eye
            im.thumbnail((max_side, max_side), Image.LANCZOS, reducing_gap=3.0)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=JPEG_QUALITY, optimize=True, progressive=False)
        out = buf.getvalue()
    with _cover_lock:
        _COVER_CACHE[k] = out
        while len(_COVER_CACHE) > _COVER_CACHE_MAX:
            _COVER_CACHE.popitem(last=False)
    return out


def normalized_size(data: bytes, max_side: int = COVER_MAX) -> tuple[int, int]:
    """Width and height normalize_cover() gives this image, read from its header only
    (the start of the file is enough): the same draft and thumbnail steps, on an empty
    1-bit image instead of the pixels."""
    with Image.open(io.BytesIO(data)) as im:
        if im.format == "JPEG" and max(im.size) > max_side * 2:
            im.draft("RGB", (max_side, max_side))       # only changes the size it will decode to
        size = im.size
    if max(size) <= max_side:
        return size
    probe = Image.new("1", size)
    probe.thumbnail((max_side, max_side), Image.LANCZOS, reducing_gap=3.0)
    return probe.size


def _fit_size(cover) -> tuple[int, int]:
    """normalized_size() of an embedded cover, from the start of the image kept in memory
    (the whole image is read again from the file only if its header is longer than that)."""
    if cover.head:
        try:
            return normalized_size(cover.head)
        except Exception:
            pass
    return normalized_size(cover.data)


def _cover_desc(c) -> str:
    return f"{c.width}×{c.height} · {c.mime.split('/')[-1].upper()}"     # size · format


# ------------------------------------------------------------- file names

# the {fields} of a file name: English or Italian spelling (see tokens.py); {skip} reads nothing
NAME_TOKENS = ("artist", "title", "remixer", "album", "label", "year", "track", "bpm", "key",
               "catalog", "genre", "skip")


def _name_token(tok: str, fill: bool = False) -> str | None:
    """The field a {token} of a file name stands for; ValueError for anything else."""
    canon = tokens.canonical(tok)
    if canon not in NAME_TOKENS or (fill and canon == "skip"):
        allowed = [t for t in NAME_TOKENS if not fill or t != "skip"]
        raise ValueError(T("{token} is not a field: use {fields}", token="{%s}" % tok.strip(),
                           fields=tokens.braced(allowed)))
    return tokens.FIELDS[canon]

TRACKNO_RE = re.compile(r"^\s*(\d{1,3})\s*[-._)]\s*(?=\S)")


def _name_text(stem: str) -> str:
    """File name as text: underscores as spaces when the name has no spaces."""
    if "_" in stem and " " not in stem.strip():
        stem = stem.replace("_", " ")
    return re.sub(r"\s+", " ", stem).strip()


def nice_case(v: str) -> str:
    """all-lowercase names from promo files -> Capitalised Words; anything else unchanged."""
    if v != v.lower() or not re.search(r"[a-z]", v):
        return v
    return re.sub(r"(^|[\s(\[/-])([a-z])", lambda m: m.group(1) + m.group(2).upper(), v)


def parse_filename(stem: str, template: str) -> dict[str, str] | None:
    """Values read from the file name with a template like "{track} - {artist} - {title}".
    None when the name does not fit the template."""
    parts = re.split(r"(\{[^{}]+\})", template.strip())
    rx, names = "", []
    for i, part in enumerate(parts):
        m = re.fullmatch(r"\{([^{}]+)\}", part)
        if m:
            name = _name_token(m.group(1))
            grp = f"g{i}"
            names.append((grp, name))
            rx += f"(?P<{grp}>.+?)" if any(re.fullmatch(r"\{[^{}]+\}", p) for p in parts[i + 1:]) else f"(?P<{grp}>.+)"
        elif part.strip():      # separator: spaces around it are optional ("a - b" = "a-b")
            rx += r"\s*" + r"\s*".join(re.escape(w) for w in part.split()) + r"\s*"
        elif part:
            rx += r"\s+"
    m = re.fullmatch(r"\s*" + rx + r"\s*", _name_text(stem), re.I)
    if not m:
        return None
    out = {}
    for grp, name in names:
        v = clean_text(m.group(grp))
        if name and v:
            out[name] = clean_track(v) if name == "track" else nice_case(v)
    return out


FILENAME_BAD = re.compile(r'[/:\\\x00-\x1f"*?<>|]')


NAME_BYTES = 240             # disks take 255 bytes per name: room for " (2)" too


def fit_name(stem: str, suffix: str) -> str:
    """The name cut to what a disk accepts. Counted in bytes: a Japanese letter takes 3."""
    cut = stem[:180].encode("utf-8")[: NAME_BYTES - len(suffix.encode("utf-8"))]
    return cut.decode("utf-8", "ignore").rstrip()


def render_name(pattern: str, fields: dict[str, str], suffix: str) -> str | None:
    """File name from the tags: "{artist} - {title}" -> "Kerri Chandler - Rain.mp3".
    None when a field of the pattern is empty (the name stays as it is)."""
    out, missing = [], False
    for part in re.split(r"(\{[^{}]+\})", pattern):
        m = re.fullmatch(r"\{([^{}]+)\}", part)
        if not m:
            out.append(part)
            continue
        name = _name_token(m.group(1), fill=True)
        if name is None:
            continue
        v = clean_text(fields.get(name, ""))
        if name == "track":
            n = re.match(r"\d+", v)
            v = f"{int(n.group(0)):02d}" if n else ""
        if not v:
            missing = True
        out.append(FILENAME_BAD.sub("-", v))
    if missing:
        return None
    stem = re.sub(r"\s+", " ", "".join(out)).strip(" .-")
    stem = fit_name(stem.lstrip("."), suffix)
    return f"{stem}{suffix}" if stem else None


def guess_from_filename(stem: str) -> dict[str, str]:
    """Artist and title from names like "01 - Artist - Title" or "artist-title_(extended_mix)"."""
    text = _name_text(stem)
    text = TRACKNO_RE.sub("", text)
    if " - " in text:
        a, t = text.split(" - ", 1)
    elif text.count("-") == 1:
        a, t = text.split("-")
    else:
        return {}
    a, t = clean_title_like(a), clean_title_like(t)
    return {"artist": nice_case(a), "title": nice_case(t)} if a and t else {}


# ------------------------------------------------------------- planning

def issues(state: TagState) -> list[str]:
    """Problems shown in the track list, before any plan."""
    out = []
    if state.tag_version is None:
        out.append(T("no tag"))
    elif state.tag_version == "ID3v2.4":
        out.append("ID3v2.4")
    if state.has_id3v1:
        out.append("ID3v1")
    if not state.covers:
        out.append(T("no cover"))
    else:
        if len(state.covers) > 1:
            out.append(T("{n} covers", n=len(state.covers)))
        c = state.covers[0]
        if c.mime != "image/jpeg":
            out.append(T("{format} cover", format=c.mime.split('/')[-1].upper()))
        side = max(c.width, c.height)
        if side < COVER_MIN:
            out.append(T("small cover {size}px", size=c.width))
        elif side > COVER_MAX:
            out.append(T("large cover {size}px", size=c.width))
    for name, vals in state.raw_values.items():
        if len({v for v in vals if v}) > 1:
            out.append(T("duplicate {field}", field=T(FIELD_LABELS[name])))
    for f in ("artist", "title"):
        if not state.fields.get(f):
            out.append(T("empty {field}", field=T(FIELD_LABELS[f])))
    return out


def _has_good_cover(state: TagState) -> bool:
    return any(c.width and min(c.width, c.height) >= COVER_MIN for c in state.covers)


def _cover_fix(state: TagState, front) -> str:
    """One short action: the most important one (the new value shows the rest: JPEG, size)."""
    if len(state.covers) > 1:
        return T("Keep only the front cover")
    if front.kind != "front":
        return T("Set as front cover")
    if front.mime != "image/jpeg":
        return T("Convert to JPEG")
    if max(front.width, front.height) > COVER_MAX:
        return T("Shrink to {size}px", size=COVER_MAX)
    return T("Convert to JPEG")


def build_plan(state: TagState, edits: dict[str, str] | None = None,
               new_cover: bytes | None = None, auto_clean: bool = True,
               harmonized: dict[str, tuple[str, str]] | None = None,
               options: dict | None = None, skips: set[str] | None = None,
               found_cover: tuple[bytes, str] | None = None,
               store: dict | None = None, edit_actions: dict[str, str] | None = None) -> Plan:
    """Propose the target state for one file.

    edits:       values typed by the user (win over every rule)
    new_cover:   raw bytes of a cover chosen by the user (fetched or dropped)
    harmonized:  {field: (value, action)} from cross-track harmonisation
    options:     {"rules": {rule: bool}} — rules switched off are skipped
    skips:       keys of automatic changes the user left out for this file
    found_cover: (normalized JPEG, source) of a cover found automatically
    store:       track found on a store: {"source", "id", "artist", "title", "mix", "fields"}
    edit_actions: {field: origin} for edits that did not come from typing: "freaky", "filename",
                 "store:<name>" (see edit_action)

    Only the active changes are written: fields not listed are left in the file
    exactly as they are.
    """
    edits = edits or {}
    harmonized = harmonized or {}
    skips = skips or set()
    on = active_rules(auto_clean, options)
    changes: list[Change] = []
    target: dict[str, str] = {}
    actions: dict[str, str] = {}
    origin: dict[str, str] = {}                     # field -> who proposed it (Change.source)
    left_out: dict[str, tuple[str, str, str]] = {}  # field -> (value, action, source) the user left out

    def put(name: str, val: str, action: str, source: str = "auto"):
        cur = state.fields.get(name, "")
        if f"field:{name}" in skips and name not in edits and val != cur:
            left_out[name] = (val, action, source)
            target[name], actions[name], origin[name] = cur, "", "auto"
        else:
            left_out.pop(name, None)
            target[name], actions[name], origin[name] = val, action, source

    for name in FIELDS:
        cur = state.fields.get(name, "")
        val, action = smart_clean(name, cur, on)
        if not val and "dedupe" in on:
            # field empty in the main slot but present in a duplicate/alias
            alt = next((a for a in (smart_clean(name, v, on)[0] for v in state.raw_values.get(name, []))
                        if a), "")
            if alt and alt != cur:
                val, action = alt, T("Recover from duplicate")
        if "harmonize" in on and name in harmonized and harmonized[name][0] != val:
            val, action = harmonized[name]
        source = "auto"
        if name in edits:
            val = clean_text(edits[name])
            how = (edit_actions or {}).get(name)
            action, source = edit_action(how, val) if how else (T("Manual edit") if val else T("Clear field"), "auto")
        put(name, val, action, source)

    # Promo files with empty tags: artist and title from the file name
    if "from_filename" in on and not (target.get("artist") and target.get("title")):
        g = guess_from_filename(state.path.stem)
        for name in ("artist", "title"):
            if g.get(name) and not target.get(name) and name not in edits:
                put(name, g[name], *edit_action("filename"))

    # Track found on a store (searched on request, never by itself): only the empty fields are
    # filled. A track the user picked on the store page ("Use this track's data") gives
    # every field it has. Each value can be kept as it was from the sheet.
    if store:
        src = store.get("source") or T("store")
        sf = store.get("fields") or {}
        for name in ("artist", "title") + STORE_FIELDS:
            v = clean_field(name, sf.get(name) or store.get(name) or "")
            # a track recognized by its sound beats a guess from the file name
            guessed = store.get("recognized") and name in ("artist", "title") and origin.get(name) == "filename"
            if v and (not target.get(name) or guessed or store.get("picked")) and name not in edits:
                put(name, v, *edit_action(f"store:{(store.get('field_src') or {}).get(name, src)}"))
        mix = clean_text(store.get("mix", ""))
        t = target.get("title", "")
        if "mix_in_title" in on and mix and t and "title" not in edits and not re.search(r"[(\[]", t) \
                and name_key(t) == name_key(store.get("title", "")):
            put("title", f"{t} ({mix})", T("Mix from {source}", source=src), src)
    # (the store ID is no longer written: one already in the file is still read by the search)

    # Key in the notation chosen in Impostazioni (Mixed In Key's own field is never touched)
    notation = key_notation(options)
    if notation in keys.SHORT and "key" not in edits and target.get("key"):
        conv = keys.convert(target["key"], notation)
        if conv != target["key"]:
            came = target["key"] != state.fields.get("key", "") and actions.get("key")
            if came:
                put("key", conv, actions["key"], origin.get("key", "auto"))
            else:
                put("key", conv, T("Convert to {notation}", notation=T(keys.SHORT[notation])))

    a, t = target.get("artist", ""), target.get("title", "")
    # "Artist - Title" written in the title field
    if "artist_in_title" in on and a and "title" not in edits and t.lower().startswith(a.lower() + " - "):
        put("title", t[len(a) + 3:].strip(), T("Remove artist from title"))
    # Album artist aligned with artist (compilations "Various Artists" left alone)
    if "align_album_artist" in on and "album_artist" not in edits and a:
        aa = target.get("album_artist", "")
        if not aa:
            put("album_artist", a, T("Copy from Artist"))
        elif aa != a and not VA_RE.fullmatch(aa) and aa.lower() not in a.lower():
            put("album_artist", a, T("Align with Artist"))

    touch: set[str] = set()
    for name in FIELDS:
        cur, val, key, label = state.fields.get(name, ""), target[name], f"field:{name}", T(FIELD_LABELS[name])
        dups = len({v for v in state.raw_values.get(name, []) if v}) > 1
        if val != cur:
            touch.add(name)
            changes.append(Change(label, cur, val, actions[name] or T("Clean up text"), "meta", key,
                                  manual=name in edits, source=origin.get(name, "auto")))
        elif name in left_out:
            changes.append(Change(label, cur, left_out[name][0], left_out[name][1], "meta", key,
                                  excluded=True, source=left_out[name][2]))
        elif "dedupe" in on and (dups or (name in state.misplaced and val)):
            ch = Change(label, " | ".join(state.raw_values[name]) if dups else val, val,
                        T("Merge duplicates") if dups else T("Move to the standard field"), "meta", key,
                        excluded=key in skips)
            if not ch.excluded:
                touch.add(name)
            changes.append(ch)

    remove, set_extra = [], {}
    for ex in state.extras:
        key = f"extra:{ex.key}"
        if key in edits:                # changed or emptied by hand in "Other fields"
            val = clean_text(edits[key])
            if not val:
                changes.append(Change(T("Field {name}", name=ex.label), ex.value, "—", T("Cleared by hand"), "meta",
                                      key, manual=True))
                remove.append(ex.key)
            elif ex.editable and val != ex.text:
                changes.append(Change(T("Field {name}", name=ex.label), ex.text, val, T("Changed by hand"), "meta",
                                      key, manual=True))
                set_extra[ex.key] = val
            continue
        junk = _is_junk_extra(state, ex.key, ex.value)
        if junk and junk[0] in on:
            key = f"extra:{ex.key}"
            ch = Change(T("Field {name}", name=ex.label), ex.value, "—", junk[1],
                        "cover" if junk[0] == "cover" else "meta", key, excluded=key in skips)
            if not ch.excluded:
                remove.append(ex.key)
            changes.append(ch)

    cover_action, cover_jpeg, cover_from = "keep", None, None
    before = " + ".join(_cover_desc(c) for c in state.covers) if state.covers else T("none")
    if found_cover is not None and _has_good_cover(state):
        found_cover = None              # the file already has a good cover (e.g. the found one, written)
    cover = T("Cover")
    replace = T("Replace cover") if state.covers else T("Add cover")
    if new_cover == b"":                # removed by hand (Freaky: "remove the cover")
        if state.covers:
            cover_action = "remove"
            changes.append(Change(cover, before, T("none"), T("Remove cover"), "cover",
                                  "cover:remove", manual=True))
    elif new_cover is not None:
        cover_jpeg, cover_action = normalize_cover(new_cover), "replace"
        # from a store ("From Beatport"): shown with the store's chip, like its data
        how = (edit_actions or {}).get("cover", "")
        action, source = edit_action(how) if how else (replace, "auto")
        changes.append(Change(cover, before, _cover_desc(image_info(cover_jpeg)), action,
                              "cover", "cover:new", manual=not how, source=source))
    elif found_cover is not None and "cover:found" not in skips:
        cover_jpeg, cover_action = found_cover[0], "replace"     # already normalized by the finder
        changes.append(Change(cover, before, f"{found_cover[1].split(':')[0]} · {_cover_desc(image_info(cover_jpeg))}",
                              replace, "cover", "cover:found"))
    else:
        if found_cover is not None:
            changes.append(Change(cover, before, T("found on {source}", source=found_cover[1].split(':')[0]),
                                  replace, "cover", "cover:found", excluded=True))
        front = next((c for c in state.covers if c.kind == "front"), state.covers[0]) if state.covers else None
        if "cover" in on and front and front.width:
            side = max(front.width, front.height)
            needs = (len(state.covers) > 1 or front.mime != "image/jpeg" or side > COVER_MAX
                     or front.kind != "front")
            if needs:
                ch = Change(cover, before, f"JPEG, max {COVER_MAX}px", _cover_fix(state, front),
                            "cover", "cover", excluded="cover" in skips)
                if not ch.excluded:
                    cover_from, cover_action = front, "replace"
                    w, h = _fit_size(front)
                    ch.after = f"{w}×{h} · JPEG"
                changes.append(ch)
            if side < COVER_MIN:
                changes.append(Change(cover, before, "", T("Find a larger cover"), "cover",
                                      "cover:small", pending=True, excluded="cover:small" in skips))
        elif "cover" in on and not state.covers:
            changes.append(Change(cover, T("none"), "", T("Find a cover"), "cover",
                                  "cover:missing", pending=True, excluded="cover:missing" in skips))

    id3_version = 4 if state.tag_version == "ID3v2.4" else 3
    if state.fmt != "flac" and state.tag_version != "ID3v2.3" and "id3v23" in on:
        ch = Change(T("Tag version"), state.tag_version or T("none"), "ID3v2.3", T("Convert to ID3v2.3"),
                    "tag", "id3v23", excluded="id3v23" in skips)
        if not ch.excluded:
            id3_version = 3
        changes.append(ch)
    strip_v1 = "strip_id3v1" in on
    if state.has_id3v1 and strip_v1:
        ch = Change("ID3v1", T("present"), T("removed"), T("Remove ID3v1"), "tag", "id3v1",
                    excluded="id3v1" in skips)
        strip_v1 = not ch.excluded
        changes.append(ch)

    rename_to = None
    typed = clean_text(edits.get("filename", "")) if "filename" in edits else ""
    if typed:
        # file name written by hand (any name, the extension stays the file's own)
        stem = typed[: -len(state.path.suffix)] if typed.lower().endswith(state.path.suffix.lower()) else typed
        stem = fit_name(FILENAME_BAD.sub("-", stem).strip(" .").lstrip("."), state.path.suffix)
        new = f"{stem}{state.path.suffix}" if stem else state.path.name
        if new != state.path.name:
            changes.append(Change(T("File name"), state.path.name, new, T("Renamed by hand"), "file", "file:rename",
                                  manual=True))
            rename_to = new
    elif "rename_file" in on:
        new = render_name(name_pattern(options), target, state.path.suffix)
        if new and new != state.path.name:
            ch = Change(T("File name"), state.path.name, new, T("Rename file"), "file", "file:rename",
                        excluded="file:rename" in skips)
            rename_to = None if ch.excluded else new
            changes.append(ch)

    order = list(CATEGORIES)
    changes.sort(key=lambda c: order.index(c.category))
    return Plan(state, target, remove, cover_action, cover_jpeg, changes,
                touch, id3_version, strip_v1, rename_to, set_extra, cover_from)


def name_key(s: str) -> str:
    """The same for two spellings of one name: case, accents on Latin letters, punctuation and
    "&" / "and" do not count. Letters of every alphabet do: dropping them would make all the
    names in Cyrillic or Japanese equal. A name of symbols only ("!!!") is its own key.
    normKey in ui/app.js does the same."""
    k = unicodedata.normalize("NFKD", s or "").lower().replace("&", " and ")
    k = unicodedata.normalize("NFC", re.sub(r"([a-z])[\u0300-\u036f]+", r"\1", k))
    return "".join(c for c in k if unicodedata.category(c)[0] in "LNM") or (s or "").strip()


# ------------------------------------------------------------- harmonisation

HARMONIZE_FIELDS = ("artist", "album_artist", "remixer", "label", "genre")


def harmonize(states: list[TagState], on: set[str] | None = None
              ) -> dict[str, dict[str, tuple[str, str]]]:
    """Find spellings of the same artist/label/genre that differ only by case,
    accents, punctuation or '&'/'and', and propose the most common one.

    Returns {str(path): {field: (value, reason)}}.
    """
    out: dict[str, dict[str, tuple[str, str]]] = defaultdict(dict)
    for name in HARMONIZE_FIELDS:
        # runs at every preview rebuild: each distinct value is cleaned once, and each group
        # keeps its own tracks, so the cost grows with the tracks and not with tracks x groups
        cleaned: dict[str, tuple[str, str]] = {}            # value in the file -> (cleaned, group)
        groups: dict[str, list[tuple[TagState, str]]] = defaultdict(list)
        for s in states:
            raw = s.fields.get(name, "")
            if raw not in cleaned:
                v = smart_clean(name, raw, on)[0]
                cleaned[raw] = (v, name_key(v))
            v, key = cleaned[raw]
            if v:
                groups[key].append((s, v))
        for members in groups.values():
            counter = Counter(v for _, v in members)
            if len(counter) < 2:
                continue
            # most common; on a tie prefer the one with more capitals ("DJ Koze" > "Dj koze")
            best = max(counter, key=lambda v: (counter[v], sum(ch.isupper() for ch in v)))
            for s, v in members:
                if v != best:
                    out[str(s.path)][name] = (best, T("Make spelling consistent"))
    return out
