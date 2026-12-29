"""The {fields} of file-name and folder patterns, in English and in Italian.

Patterns are the user's own text, saved as typed, so both spellings always work whatever the
interface language: "{artist} - {title}" and "{artista} - {titolo}" are the same pattern.
``localize()`` shows a pattern with the tokens of the language in use.
"""
from __future__ import annotations

import re

from . import i18n

# canonical (English) token -> what it reads: a tag field, a value made from the file, or nothing
FIELDS = {"artist": "artist", "title": "title", "remixer": "remixer", "album": "album",
          "label": "label", "year": "year", "track": "track", "bpm": "bpm", "key": "key",
          "catalog": "catalog", "genre": "genre", "initial": "_initial", "format": "_format",
          "skip": None}
# the token in each language (the canonical one is the English one)
NAMES = {"it": {"artist": "artista", "title": "titolo", "label": "etichetta", "year": "anno",
                "track": "traccia", "catalog": "catalogo", "genre": "genere",
                "initial": "iniziale", "format": "formato", "skip": "ignora"}}
_ALIASES = {alias: tok for names in NAMES.values() for tok, alias in names.items()}
_TOKEN = re.compile(r"\{([^{}]*)\}")


def canonical(tok: str) -> str | None:
    """"artista", "Artist " -> "artist"; None when it is not a token."""
    tok = tok.strip().lower()
    tok = _ALIASES.get(tok, tok)
    return tok if tok in FIELDS else None


def name(tok: str, lang: str | None = None) -> str:
    """The canonical token as written in a language ("genre" -> "genere" in Italian)."""
    return NAMES.get(lang or i18n.current(), {}).get(tok, tok)


def braced(toks, lang: str | None = None) -> str:
    return " ".join("{%s}" % name(t, lang) for t in toks)


def localize(pattern: str, lang: str | None = None) -> str:
    """The pattern with its known tokens in the language of the interface."""
    def sub(m):
        tok = canonical(m.group(1))
        return "{%s}" % name(tok, lang) if tok else m.group(0)
    return _TOKEN.sub(sub, pattern or "")


def aliases() -> dict[str, str]:
    """Every spelling -> canonical token, for the page."""
    return {**{t: t for t in FIELDS}, **_ALIASES}
