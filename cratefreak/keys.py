"""Musical key: read any common notation, write the one chosen in Impostazioni.

Notations: Camelot (8A), Open Key (1m, as in Traktor), musical (Am, the ID3 standard).
"""
from __future__ import annotations

import re

from .i18n import N_

NOTATIONS = {                       # English; translated where they are shown
    "camelot": "Camelot (8A, 5B)",
    "openkey": "Open Key (1m, 6d)",
    "musical": N_("Musical (Am, C#)"),
    "none": N_("Don't convert"),
}
DEFAULT_NOTATION = "camelot"
SHORT = {"camelot": "Camelot", "openkey": "Open Key", "musical": N_("musical notation")}

# pitch class (C = 0) of the tonic -> Camelot number, for minor and major keys
_MINOR = {8: 1, 3: 2, 10: 3, 5: 4, 0: 5, 7: 6, 2: 7, 9: 8, 4: 9, 11: 10, 6: 11, 1: 12}
_MAJOR = {11: 1, 6: 2, 1: 3, 8: 4, 3: 5, 10: 6, 5: 7, 0: 8, 7: 9, 2: 10, 9: 11, 4: 12}
# names used on the Camelot wheel (flats where DJs and stores use them)
_MINOR_NAME = {1: "Abm", 2: "Ebm", 3: "Bbm", 4: "Fm", 5: "Cm", 6: "Gm", 7: "Dm", 8: "Am",
               9: "Em", 10: "Bm", 11: "F#m", 12: "Dbm"}
_MAJOR_NAME = {1: "B", 2: "F#", 3: "Db", 4: "Ab", 5: "Eb", 6: "Bb", 7: "F", 8: "C",
               9: "G", 10: "D", 11: "A", 12: "E"}
_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

_CAMELOT_RE = re.compile(r"^0?(1[0-2]|[1-9])\s*([AB])$", re.I)
_OPEN_RE = re.compile(r"^0?(1[0-2]|[1-9])\s*([md])$", re.I)
_MUSICAL_RE = re.compile(
    r"^([A-G])\s*([#♯b♭]?)\s*(m|min|minor|moll|maj|major|dur)?$", re.I)


def parse(value: str) -> tuple[int, str] | None:
    """(Camelot number 1-12, "A" minor | "B" major), or None if not a key."""
    s = (value or "").strip().replace("♯", "#").replace("♭", "b")
    s = re.sub(r"\s+", " ", s)
    if not s:
        return None
    m = _CAMELOT_RE.match(s)
    if m:
        return int(m.group(1)), m.group(2).upper()
    m = _OPEN_RE.match(s)
    if m:
        n = (int(m.group(1)) + 6) % 12 + 1          # Open Key 1 = Camelot 8
        return n, "A" if m.group(2).lower() == "m" else "B"
    m = _MUSICAL_RE.match(s)
    if not m:
        return None
    letter, acc, mode = m.group(1).upper(), m.group(2), (m.group(3) or "")
    # "bm" = B minor, but "Bb" = B flat: a lowercase b right after the letter is a flat
    pc = (_PC[letter] + (1 if acc == "#" else -1 if acc.lower() == "b" else 0)) % 12
    minor = mode.lower() in ("m", "min", "minor", "moll") and mode != "M"
    return (_MINOR[pc], "A") if minor else (_MAJOR[pc], "B")


def format_key(k: tuple[int, str], notation: str) -> str:
    n, mode = k
    if notation == "camelot":
        return f"{n}{mode}"
    if notation == "openkey":
        return f"{(n - 8) % 12 + 1}{'m' if mode == 'A' else 'd'}"
    return (_MINOR_NAME if mode == "A" else _MAJOR_NAME)[n]


def convert(value: str, notation: str) -> str:
    """The key in `notation`; the value as it is when it is not a key or notation is "none"."""
    if notation not in SHORT:
        return value
    k = parse(value)
    if not k:
        return value
    if notation == "musical":
        short = re.fullmatch(r"([A-G])([#b]?)(m?)", value.strip().replace("♯", "#").replace("♭", "b"))
        if short:
            return short.group(0)          # already short: G#m stays G#m (not Abm)
        m = _MUSICAL_RE.match(value.strip().replace("♯", "#").replace("♭", "b"))
        if m:                              # "G# Minor" -> "G#m", keeping its sharp or flat
            return m.group(1).upper() + m.group(2) + ("m" if k[1] == "A" else "")
    return format_key(k, notation)
