"""Interface languages: English (the default and the source language) and Italian.

Every user-facing string is written in English in the code and wrapped in ``T()``; the
English text is also the key of its translation in ``locales/<lang>.json`` (the same idea as
gettext and Apple's String Catalogs). A missing translation falls back to English, and the
tests fail when a string has no Italian translation or a translation is left unused.

    T("Track updated")                              -> "Brano aggiornato"
    T("Data from {source}", source="Beatport")      -> "Dati da Beatport"
    Tn(3, "{n} track", "{n} tracks")                -> "3 brani"

Plurals: the catalog entry is keyed by the English plural form and holds ``{"one", "other"}``.
Placeholders are ``{name}``; braces that are not a given parameter are left as they are, so
file-name patterns like ``{artist} - {title}`` can be shown inside a translated text.

The browser side (``ui/app.js``) gets the same catalog from ``/api/i18n`` and has the same
``T()`` and ``Tn()``; the static text of ``ui/index.html`` is in English and translated when
the page loads. ``N_()`` marks a string that is translated later (module-level tables).

The language follows the Mac's (Italian Mac -> Italian, anything else -> English) unless
Settings force one; ``CRATEFREAK_LANG`` overrides both (tests, screenshots).
"""
from __future__ import annotations

import json
import locale
import os
import re
import subprocess
import sys
from pathlib import Path

LANGUAGES = {"en": "English", "it": "Italiano"}
DEFAULT = "en"
AUTO = "auto"
LOCALES = Path(__file__).resolve().parent / "locales"

_PARAM = re.compile(r"\{(\w+)\}")
_catalogs: dict[str, dict] = {}
_lang = DEFAULT


def N_(text: str) -> str:
    """Mark a string for translation without translating it now (``T()`` it where it is shown)."""
    return text


def catalog(lang: str) -> dict:
    if lang == DEFAULT:
        return {}
    if lang not in _catalogs:
        try:
            _catalogs[lang] = json.loads((LOCALES / f"{lang}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _catalogs[lang] = {}
    return _catalogs[lang]


def system_language() -> str:
    """The first language of the Mac (System Settings → General → Language & Region)."""
    langs: list[str] = []
    if sys.platform == "darwin":
        try:
            out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"],
                                 capture_output=True, text=True, timeout=2).stdout
            langs = re.findall(r'"?([A-Za-z]{2,3}(?:[-_][\w-]+)?)"?\s*[,)]', out)
        except (OSError, subprocess.TimeoutExpired):
            pass
    if not langs:
        for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
            if os.environ.get(var):
                langs.append(os.environ[var])
                break
        else:
            langs.append(locale.getlocale()[0] or "")
    return match(langs[0] if langs else "")


def match(tag: str) -> str:
    """"it-IT", "it_CH.UTF-8" -> "it"; anything without a translation -> English."""
    code = re.split(r"[-_.@]", (tag or "").strip().lower())[0]
    return code if code in LANGUAGES else DEFAULT


def resolve(preference: str | None) -> str:
    if os.environ.get("CRATEFREAK_LANG"):
        return match(os.environ["CRATEFREAK_LANG"])
    if preference in LANGUAGES:
        return preference
    return system_language()


def set_language(preference: str | None) -> str:
    """Use the language chosen in Settings ("auto", "en", "it"); returns the one in use."""
    global _lang
    _lang = resolve(preference)
    return _lang


def current() -> str:
    return _lang


def fill(text: str, params: dict) -> str:
    if not params:
        return text
    return _PARAM.sub(lambda m: str(params[m.group(1)]) if m.group(1) in params else m.group(0), text)


def T(text: str, **params) -> str:
    """The text in the current language, with its {placeholders} filled."""
    got = catalog(_lang).get(text, text)
    return fill(got if isinstance(got, str) else text, params)


def Tn(n: int, one: str, other: str, **params) -> str:
    """Plural: ``one`` for 1, ``other`` otherwise; ``{n}`` is the number."""
    got = catalog(_lang).get(other)
    if isinstance(got, dict):
        form = got.get("one" if n == 1 else "other") or (one if n == 1 else other)
    else:
        form = one if n == 1 else other
    return fill(form, {"n": n, **params})


def messages(lang: str | None = None) -> dict:
    """What the page needs: the language in use and its catalog."""
    lang = lang or _lang
    return {"lang": lang, "languages": LANGUAGES, "messages": catalog(lang)}


# ------------------------------------------------------------------ completeness check

ROOT = Path(__file__).resolve().parent
_LIT = r'"(?:[^"\\\n]|\\.)*"'
_STR = r"((?:" + _LIT + r"\s*)+)"          # Python joins adjacent literals: "a " "b" is one string
_CALLS = [re.compile(r"(?<![\w.])(?:T|N_)\(\s*" + _STR),
          re.compile(r"(?<![\w.])Tn\((?:[^,()]|\([^()]*\))+,\s*" + _STR + r",\s*" + _STR)]


def _unquote(s: str) -> str:
    return "".join(json.loads(x) for x in re.findall(_LIT, s))


def _from_calls(text: str, calls) -> tuple[set[str], dict[str, str]]:
    single, plural = set(), {}
    for rx in calls:
        for m in rx.finditer(text):
            if len(m.groups()) == 2:
                plural[_unquote(m.group(2))] = _unquote(m.group(1))
            else:
                single.add(_unquote(m.group(1)))
    return single - set(plural), plural


def html_strings(html: str) -> set[str]:
    """Text nodes and translatable attributes of the static page, as the page translates them."""
    from html.parser import HTMLParser

    out: set[str] = set()

    class P(HTMLParser):
        skip = 0

        def handle_starttag(self, tag, attrs):
            if tag in ("script", "style", "code", "template"):
                self.skip += tag != "template"
            for k, v in attrs:
                if k in ("title", "aria-label", "placeholder", "payload") and v and v.strip() and not _is_code(v):
                    out.add(" ".join(v.split()))

        def handle_endtag(self, tag):
            if tag in ("script", "style", "code"):
                self.skip = max(0, self.skip - 1)

        def handle_data(self, data):
            s = " ".join(data.split())
            if s and not self.skip and not _is_code(s):
                out.add(s)

    P(convert_charrefs=True).feed(html)
    return out


def _is_code(s: str) -> bool:
    """Brand names, symbols and patterns that read the same in every language."""
    s = s.strip()
    return (not re.search(r"[^\W\d_]{2,}", s) or s in _UNTRANSLATED
            or bool(re.fullmatch(r"(\{\w+\}[\s./-]*)+", s)) or s.startswith(("http", "{")))


# names and labels that stay as they are in every language
_UNTRANSLATED = {"cratefreak", "Beatport", "Traxsource", "Bandcamp", "Juno", "Apple Music", "Deezer",
                 "AcoustID", "MusicBrainz", "Online", "Offline", "Freaky", "Changelog", "BPM", "Key",
                 "ISRC", "Remixer", "Album", "Grouping", "File", "acoustid.org", "https://…jpg"}


def used_strings() -> tuple[set[str], dict[str, str]]:
    """Every string the app translates: (plain strings, {plural "other" form: "one" form})."""
    single, plural = set(), {}
    for f in sorted(ROOT.glob("*.py")):
        if f.name == "i18n.py":         # its docstring examples
            continue
        s, p = _from_calls(f.read_text(encoding="utf-8"), _CALLS)
        single |= s
        plural.update(p)
    for f in sorted((ROOT / "ui").glob("*.js")):
        if f.name == "i18n.js":
            continue
        s, p = _from_calls(f.read_text(encoding="utf-8"), _CALLS)
        single |= s
        plural.update(p)
    single |= html_strings((ROOT / "ui" / "index.html").read_text(encoding="utf-8"))
    return single - set(plural), plural


def check(lang: str = "it") -> list[str]:
    """Problems of a catalog: missing, unused, placeholders that differ, plurals without forms."""
    cat = json.loads((LOCALES / f"{lang}.json").read_text(encoding="utf-8"))
    single, plural = used_strings()
    problems = []
    for s in sorted(single):
        if s not in cat:
            problems.append(f"missing: {s!r}")
        elif not isinstance(cat[s], str):
            problems.append(f"not a plain string: {s!r}")
        elif set(_PARAM.findall(cat[s])) != set(_PARAM.findall(s)):
            problems.append(f"placeholders differ: {s!r} -> {cat[s]!r}")
    for other, one in sorted(plural.items()):
        got = cat.get(other)
        if not isinstance(got, dict) or not got.get("one") or not got.get("other"):
            problems.append(f"missing plural: {other!r} ({one!r})")
            continue
        for form, en in (("one", one), ("other", other)):
            if not set(_PARAM.findall(got[form])) <= set(_PARAM.findall(en)) | {"n"}:
                problems.append(f"placeholders differ: {en!r} -> {got[form]!r}")
    for k in sorted(set(cat) - single - set(plural)):
        problems.append(f"unused: {k!r}")
    return problems


if __name__ == "__main__":         # python -m cratefreak.i18n [lang]: list what to translate
    found = check(sys.argv[1] if len(sys.argv) > 1 else "it")
    print("\n".join(found) or "ok")
    sys.exit(1 if found else 0)
