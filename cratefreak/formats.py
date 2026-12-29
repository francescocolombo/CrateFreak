"""Format back-ends: read a file into a neutral TagState and write one back.

ID3 family (MP3, AIFF, WAV) and FLAC (Vorbis comments + PICTURE blocks).
Everything is stored in the file itself. Nothing is written anywhere else.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path

import mutagen
from mutagen.aiff import AIFF
from mutagen.flac import FLAC, Picture
from mutagen.id3 import (
    APIC, COMM, GRP1, ID3, TALB, TBPM, TCON, TDRC, TIT1, TIT2, TKEY, TPE1,
    TPE2, TPE4, TPUB, TRCK, TSRC, TXXX, Encoding, PictureType,
)
from mutagen.id3._frames import PairedTextFrame, TextFrame
from mutagen.mp3 import MP3
from mutagen.wave import WAVE
from PIL import Image

from .i18n import N_, T

AUDIO_EXT = {".mp3", ".aif", ".aiff", ".wav", ".flac"}

# Canonical fields, in display order.
FIELDS = [
    "artist", "title", "remixer", "album", "album_artist", "label", "genre",
    "year", "track", "bpm", "key", "catalog", "isrc", "grouping", "comment", "store_id",
]
# English; T() them where they are shown
FIELD_LABELS = {
    "artist": N_("Artist"), "title": N_("Title"), "remixer": "Remixer",
    "album": "Album", "album_artist": N_("Album artist"), "label": N_("Label"),
    "genre": N_("Genre"), "year": N_("Year"), "track": N_("Track"), "bpm": "BPM",
    "key": "Key", "catalog": N_("Catalog"), "isrc": "ISRC", "grouping": "Grouping",
    "comment": N_("Comment"), "store_id": N_("Store ID"),
}

# ID3: canonical field -> frame classes written. Grouping goes to both TIT1
# (Traktor, older iTunes, most taggers) and GRP1 (Apple Music since 12.5.2), with
# the same value, so every app shows the same grouping.
ID3_FRAMES = {
    "title": [TIT2], "artist": [TPE1], "remixer": [TPE4], "album": [TALB],
    "album_artist": [TPE2], "label": [TPUB], "genre": [TCON], "year": [TDRC],
    "track": [TRCK], "bpm": [TBPM], "key": [TKEY], "isrc": [TSRC], "grouping": [TIT1, GRP1],
}
# Fields kept in user text frames (TXXX:<description>): description written, then the
# other spellings read and merged into it. Picard / MusicBrainz use CATALOGNUMBER.
ID3_TXXX = {
    "catalog": ("CATALOGNUMBER", ["CATALOG NUMBER", "CATALOG", "CATALOG #", "CATALOGNO", "LABELNO"]),
    "store_id": ("STORE_TRACK_ID", []),
}
# COMM frames kept untouched: technical data written by iTunes / LAME.
ID3_TECH_COMMENTS = ("iTunNORM", "iTunSMPB", "iTunPGAP", "iTunes_CDDB")

# FLAC: canonical field -> (key written, aliases read and then removed).
VORBIS = {
    "title": ("TITLE", []), "artist": ("ARTIST", []), "remixer": ("REMIXER", ["MIXARTIST"]),
    "album": ("ALBUM", []), "album_artist": ("ALBUMARTIST", ["ALBUM ARTIST", "ALBUM_ARTIST"]),
    "label": ("LABEL", ["ORGANIZATION", "PUBLISHER"]), "genre": ("GENRE", []),
    "year": ("DATE", ["YEAR"]), "track": ("TRACKNUMBER", []), "bpm": ("BPM", ["TBPM"]),
    "key": ("INITIALKEY", ["KEY"]), "grouping": ("GROUPING", ["CONTENTGROUP"]),
    "catalog": ("CATALOGNUMBER", ["CATALOG", "CATALOG #", "LABELNO"]), "isrc": ("ISRC", []),
    "store_id": ("STORE_TRACK_ID", []),
    "comment": ("COMMENT", ["DESCRIPTION"]),
}


HEAD_BYTES = 16384               # start of an embedded image kept in memory: enough for its size


class CoverChanged(Exception):
    """The file changed since it was read: its cover is no longer the one in the preview."""


@dataclass
class Cover:
    mime: str
    width: int
    height: int
    size_bytes: int
    kind: str                     # "front", "back", "other"
    _data: bytes | None = field(default=None, repr=False)
    # embedded in a file: (path, picture number, mtime_ns, size). The bytes are read again
    # from the file when needed (thumbnail, Applica), so a big folder does not keep every
    # cover in memory; only the first HEAD_BYTES stay, for the size of the image
    source: tuple | None = field(default=None, repr=False, compare=False)
    head: bytes = field(default=b"", repr=False, compare=False)

    @property
    def data(self) -> bytes:
        if self._data is not None:
            return self._data
        path, index, mtime_ns, size = self.source
        st = Path(path).stat()
        if (st.st_mtime_ns, st.st_size) != (mtime_ns, size):
            raise CoverChanged(T("{name} changed after the preview: read the folder again", name=Path(path).name))
        return _picture_bytes(Path(path))[index]

    def detach(self, path: Path, index: int, st) -> "Cover":
        """Forget the bytes, keep where to read them again."""
        if self._data is not None:
            self.head = self._data[:HEAD_BYTES]
            self.source = (str(path), index, st.st_mtime_ns, st.st_size)
            self._data = None
        return self


@dataclass
class Extra:
    """A tag item outside the canonical fields (kept unless a rule removes it)."""
    key: str                      # back-end key (ID3 HashKey or Vorbis key)
    label: str                    # human readable
    value: str
    text: str = ""                # the value as you would type it (editable items only)
    editable: bool = False        # plain text (ID3 text frames, Vorbis): can be changed, not just emptied


@dataclass
class TagState:
    path: Path
    fmt: str                      # "mp3", "aiff", "wav", "flac"
    fields: dict[str, str]        # canonical fields as the main apps would read them
    raw_values: dict[str, list[str]]  # every value found per field (duplicates/aliases)
    covers: list[Cover]
    extras: list[Extra]
    tag_version: str | None       # "ID3v2.3", "ID3v2.4", "Vorbis", None
    has_id3v1: bool
    duration: float
    mtime_ns: int
    size: int
    # fields whose value sits in an alias / is missing from one of the places the
    # apps read it (FLAC ORGANIZATION instead of LABEL, grouping only in TIT1...)
    misplaced: set[str] = field(default_factory=set)
    # changes at every write, even when a program puts the old modification date back
    ctime_ns: int = 0

    def same_file(self, st) -> bool:
        """Whether the file is still the one read, from its stat()."""
        return (st.st_mtime_ns, st.st_size, st.st_ctime_ns) == (self.mtime_ns, self.size, self.ctime_ns)


def image_info(data: bytes, kind="front", mime_hint="") -> Cover:
    try:
        with Image.open(io.BytesIO(data)) as im:
            w, h = im.size
            fmt = (im.format or "").lower()
    except Exception:
        w = h = 0
        fmt = ""
    mime = {"jpeg": "image/jpeg", "png": "image/png", "gif": "image/gif",
            "webp": "image/webp"}.get(fmt, mime_hint or "?")
    return Cover(mime, w, h, len(data), kind, data)


def _picture_bytes(path: Path) -> list[bytes]:
    """The embedded pictures of a file, in the order read() lists them."""
    fmt = _fmt_of(path)
    if fmt == "flac":
        return [p.data for p in FLAC(path).pictures]
    tags = _audio_id3(path, fmt).tags
    return [a.data for a in tags.getall("APIC")]


def _fmt_of(path: Path) -> str:
    ext = path.suffix.lower()
    return {".mp3": "mp3", ".aif": "aiff", ".aiff": "aiff", ".wav": "wav", ".flac": "flac"}[ext]


def _has_id3v1(path: Path) -> bool:
    with open(path, "rb") as f:
        try:
            f.seek(-128, io.SEEK_END)
        except OSError:
            return False
        return f.read(3) == b"TAG"


# ------------------------------------------------------------------ reading

def read(path: str | Path) -> TagState:
    path = Path(path)
    st = path.stat()
    fmt = _fmt_of(path)
    if fmt == "flac":
        return _read_flac(path, st)
    return _read_id3(path, fmt, st)


def _audio_id3(path: Path, fmt: str):
    cls = {"mp3": MP3, "aiff": AIFF, "wav": WAVE}[fmt]
    audio = cls(path)
    if audio.tags is None:
        audio.add_tags()
    return audio


def _frame_texts(frame) -> list[str]:
    return [str(t) for t in getattr(frame, "text", [])]


def _read_id3(path: Path, fmt: str, st) -> TagState:
    audio = _audio_id3(path, fmt)
    id3: ID3 = audio.tags
    ver = f"ID3v2.{id3.version[1]}" if id3.version and id3.version[0] == 2 and id3.size else None

    raw: dict[str, list[str]] = {}
    known: set[str] = set()
    misplaced: set[str] = set()
    for name, classes in ID3_FRAMES.items():
        vals = []
        for cls in classes:
            frames = id3.getall(cls.__name__)
            for fr in frames:
                vals += _frame_texts(fr)
                known.add(fr.HashKey)
        raw[name] = vals
        if any(vals) and not all(id3.getall(c.__name__) for c in classes):
            misplaced.add(name)
    txxx = {fr.desc.upper(): fr for fr in id3.getall("TXXX")}
    for name, (main, aliases) in ID3_TXXX.items():
        vals = []
        for d in [main] + aliases:
            fr = txxx.get(d)
            if fr is not None:
                vals += _frame_texts(fr)
                known.add(fr.HashKey)
                if d != main and any(_frame_texts(fr)):
                    misplaced.add(name)
        raw[name] = vals
    comments = []
    for fr in id3.getall("COMM"):
        if fr.desc == "":
            known.add(fr.HashKey)
            comments += [str(t) for t in fr.text]
    raw["comment"] = comments

    # What apps actually show: the first value of the primary frame.
    fields = {}
    for name in FIELDS:
        if name == "comment":
            plain = [fr for fr in id3.getall("COMM") if fr.desc == ""]
            fields[name] = str(plain[0].text[0]) if plain and plain[0].text else ""
        elif name in ID3_TXXX:
            fields[name] = next((v for v in raw[name] if v), "")
        else:
            prim = id3.getall(ID3_FRAMES[name][0].__name__)
            texts = _frame_texts(prim[0]) if prim else []
            fields[name] = texts[0] if texts else ""

    covers = []
    for a in id3.getall("APIC"):
        kind = "front" if a.type == PictureType.COVER_FRONT else (
            "back" if a.type == PictureType.COVER_BACK else "other")
        covers.append(image_info(a.data, kind, a.mime))
        known.add(a.HashKey)

    extras = []
    for key, fr in id3.items():
        if key in known or key.startswith("COMM") and fr.desc.startswith(ID3_TECH_COMMENTS):
            continue
        try:
            val = fr._pprint()
        except Exception:
            val = repr(fr)[:200]
        text = isinstance(fr, TextFrame) and not isinstance(fr, PairedTextFrame)
        extras.append(Extra(key, key, str(val)[:300], " / ".join(map(str, fr.text)) if text else "", text))

    covers = [c.detach(path, i, st) for i, c in enumerate(covers)]
    return TagState(path, fmt, fields, raw, covers, extras, ver,
                    fmt == "mp3" and _has_id3v1(path), audio.info.length,
                    st.st_mtime_ns, st.st_size, misplaced, st.st_ctime_ns)


def _read_flac(path: Path, st) -> TagState:
    audio = FLAC(path)
    vc = audio.tags or {}
    items: dict[str, list[str]] = {}
    for k, v in (list(audio.tags) if audio.tags else []):
        items.setdefault(k.upper(), []).append(v)

    raw, fields, known, misplaced = {}, {}, set(), set()
    for name, (main, aliases) in VORBIS.items():
        vals = []
        for k in [main] + aliases:
            vals += items.get(k, [])
            known.add(k)
        raw[name] = vals
        fields[name] = vals[0] if vals else ""
        if any(items.get(k) for k in aliases):
            misplaced.add(name)

    covers = [image_info(p.data, "front" if p.type == 3 else ("back" if p.type == 4 else "other"), p.mime)
              for p in audio.pictures]
    covers = [c.detach(path, i, st) for i, c in enumerate(covers)]
    extras = [Extra(k, k, " / ".join(v)[:300], " / ".join(v), True) for k, v in items.items() if k not in known]
    return TagState(path, "flac", fields, raw, covers, extras, "Vorbis" if vc else None,
                    False, audio.info.length, st.st_mtime_ns, st.st_size, misplaced, st.st_ctime_ns)


# ------------------------------------------------------------------ writing

def _enc(text: str) -> int:
    """Latin-1 when possible (widest compatibility), UTF-16 otherwise."""
    try:
        text.encode("latin-1")
        return Encoding.LATIN1
    except UnicodeEncodeError:
        return Encoding.UTF16


def write(path: Path, fields: dict[str, str], remove: list[str],
          cover_jpeg: bytes | None, cover_action: str, touch=None,
          id3_version: int = 3, strip_v1: bool = True, set_extra: dict | None = None) -> None:
    """Write the target state.

    fields:       canonical field values ("" = no field)
    touch:        names of the fields to rewrite (None = all). Untouched fields
                  stay exactly as they are in the file, duplicates included.
    remove:       extra keys to delete
    set_extra:    {extra key: new text} for extra items changed by hand
    cover_action: "keep" | "replace" (cover_jpeg used) | "remove"
    id3_version:  3 or 4 (MP3/AIFF/WAV)
    strip_v1:     remove the old ID3v1 tag (MP3)
    """
    fmt = _fmt_of(path)
    names = set(FIELDS) if touch is None else set(touch)
    if fmt == "flac":
        _write_flac(path, fields, names, remove, cover_jpeg, cover_action, set_extra or {})
    else:
        _write_id3(path, fmt, fields, names, remove, cover_jpeg, cover_action,
                   id3_version, strip_v1, set_extra or {})


def _write_id3(path, fmt, fields, names, remove, cover_jpeg, cover_action,
               id3_version=3, strip_v1=True, set_extra=None):
    audio = _audio_id3(path, fmt)
    id3: ID3 = audio.tags
    for name, classes in ID3_FRAMES.items():
        if name not in names:
            continue
        val = fields.get(name, "")
        for cls in classes:
            id3.delall(cls.__name__)
            if val:
                id3.add(cls(encoding=_enc(val), text=[val]))
    for name, (main, aliases) in ID3_TXXX.items():
        if name not in names:
            continue
        for fr in list(id3.getall("TXXX")):
            if fr.desc.upper() in [main] + aliases:
                id3.delall(fr.HashKey)
        if fields.get(name):
            id3.add(TXXX(encoding=_enc(fields[name]), desc=main, text=[fields[name]]))
    if "comment" in names:
        # only the main comment (no description); secondary ones go via `remove`
        for fr in list(id3.getall("COMM")):
            if fr.desc == "":
                id3.delall(fr.HashKey)
        if fields.get("comment"):
            c = fields["comment"]
            id3.add(COMM(encoding=_enc(c), lang="eng", desc="", text=[c]))
    for key in remove:
        id3.delall(key)
    for key, val in (set_extra or {}).items():
        fr = id3.get(key)
        if isinstance(fr, TextFrame):
            fr.encoding, fr.text = _enc(val), [val]
    if cover_action in ("replace", "remove"):
        id3.delall("APIC")
    if cover_action == "replace" and cover_jpeg:
        id3.add(APIC(encoding=Encoding.LATIN1, mime="image/jpeg",
                     type=PictureType.COVER_FRONT, desc="", data=cover_jpeg))
    kw = dict(v2_version=4 if id3_version == 4 else 3, padding=lambda info: 2048)
    if kw["v2_version"] == 3:
        kw["v23_sep"] = "/"
    if fmt == "mp3":
        kw["v1"] = 0 if strip_v1 else 1    # 0 removes ID3v1, 1 keeps it as it is
    audio.save(**kw)


def _write_flac(path, fields, names, remove, cover_jpeg, cover_action, set_extra=None):
    audio = FLAC(path)
    if audio.tags is None:
        audio.add_tags()
    vc = audio.tags
    for name, (main, aliases) in VORBIS.items():
        if name not in names:
            continue
        for k in [main] + aliases:
            if k in vc:
                del vc[k]
        if fields.get(name):
            vc[main] = [fields[name]]
    for key in remove:
        if key in vc:
            del vc[key]
    for key, val in (set_extra or {}).items():
        vc[key] = [val]
    if cover_action in ("replace", "remove"):
        if "METADATA_BLOCK_PICTURE" in vc:
            del vc["METADATA_BLOCK_PICTURE"]
        audio.clear_pictures()
    if cover_action == "replace" and cover_jpeg:
        pic = Picture()
        pic.type, pic.mime, pic.desc, pic.data = 3, "image/jpeg", "", cover_jpeg
        with Image.open(io.BytesIO(cover_jpeg)) as im:
            pic.width, pic.height = im.size
        pic.depth = 24
        audio.add_picture(pic)
    audio.save()
