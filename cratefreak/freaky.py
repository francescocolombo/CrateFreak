"""Freaky: simple commands in English or Italian turned into tag edits ("remove the year and
the bpm", "set genre to Techno", "togli l'anno e i bpm", "metti genere Techno"), whatever the
interface language. Nothing is written here: the edits go into the preview like the
ones made by hand, and the files change only with Applica.

Rules understand the usual phrasings, offline and instantly. When they do not, and the Mac
has Apple's on-device model (macOS 26, Apple Intelligence on), the small native helper
`freaky` (packaging/freaky/main.swift) is asked to read the command instead."""
import difflib
import json
import os
import platform
import re
import subprocess
import sys
from pathlib import Path

from .formats import FIELD_LABELS
from .i18n import N_, T, Tn

# English and Italian words for each field, longest first when matching
SYNONYMS = {
    "album_artist": ["artista dell'album", "artista album", "album artist", "artista del disco", "album artists"],
    "artist": ["artisti", "artista", "artist", "artists", "autore", "autori"],
    "title": ["titoli", "titolo", "title", "titles", "nome del brano", "nome brano", "track name", "song name"],
    "remixer": ["remixer", "remixers", "remixatore", "remix di", "remixed by"],
    "album": ["album", "albums", "disco", "ep", "release"],
    "label": ["etichette", "etichetta", "label", "labels", "casa discografica", "record label"],
    "genre": ["generi", "genere", "genre", "genres", "stile", "style"],
    "year": ["anni", "anno", "year", "years", "data di uscita", "data", "release date", "date"],
    "track": ["numero di traccia", "numero traccia", "numeri di traccia", "track number", "track numbers",
              "n. traccia", "track no"],
    "bpm": ["bpm", "tempo", "battiti"],
    "key": ["tonalità", "tonalita", "chiave", "key", "keys", "chiavi"],
    "catalog": ["numero di catalogo", "catalogo", "catalog", "catalogue", "catalog number", "cat"],
    "isrc": ["isrc"],
    "grouping": ["raggruppamento", "grouping", "gruppo", "group"],
    "comment": ["commenti", "commento", "comment", "comments", "note", "notes"],
    "cover": ["copertine", "copertina", "cover", "covers", "artwork", "immagine", "immagini", "foto",
              "image", "picture"],
}
FIELDS = [k for k in SYNONYMS if k != "cover"]      # the cover is not a tag field: only "remove"
LABELS = {**FIELD_LABELS, "cover": N_("Cover")}

CLEAR = ("togli", "toglie", "rimuov", "svuot", "cancell", "elimin", "lev", "azzer", "pulisc",
         "pulisci", "remove", "clear", "delete", "vuot", "erase", "wipe", "empty", "strip", "drop")
SET = ("mett", "impost", "scriv", "cambi", "sett", "assegn", "aggiung", "inseris", "sostitu",
       "set", "usa ", "dai ", "put", "change", "make", "write", "add", "assign", "replace", "use ")
ALL = re.compile(r"\btutt[ei]\s+(?:i\s+|le\s+|gli\s+)?(?:tracce|brani|file|canzoni|pezzi)\b(?!\s+selezionat)"
                 r"|\b(?:all|every)\s+(?:the\s+|of\s+the\s+)?(?:tracks?|songs?|files?)\b(?!\s+selected)", re.I)
ALL_FIELDS = re.compile(r"\btutt[io]\b\s*(?:i\s+)?(?:campi|tag|dati)\b|\ball\s+(?:the\s+)?(?:fields|tags|data)\b"
                        r"|\beverything\b", re.I)
_ARTICLE = r"(?:(?:il|lo|la|i|gli|le|un|una|del|dello|della|dei|degli|delle|al|alla|ai|agli|alle|the|a|an)\s+|l'|dell'|all')"
_SCOPE = re.compile(r"\s*\b(?:a|ai|agli|alle|su|sui|sugli|sulle|in|per|da|di|dai|dagli|dalle|nei|negli|nelle)\s+(?:tutt[ei]\s+)?"
                    r"(?:(?:i|le|gli|questi|queste|quest[ei])\s+)?(?:tracce|traccia|brani|brano|file|canzoni|pezzi|selezionat[ie])"
                    r"(?:\s+selezionat[ie])?\b"
                    r"|\s*\b(?:to|on|for|in|from|of)\s+(?:all\s+|every\s+)?(?:(?:the|these|this|those|of\s+the)\s+)?"
                    r"(?:selected\s+)?(?:tracks?|songs?|files?|selection)(?:\s+selected)?\b", re.I)


class NotUnderstood(Exception):
    pass


def _field_at(text: str) -> tuple[str, int, int] | None:
    """The first field named in text: (field, start, end). Small typos are forgiven."""
    best = None
    for field, words in SYNONYMS.items():
        for w in sorted(words, key=len, reverse=True):
            m = re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", text, re.I)
            if m and (best is None or m.start() < best[1] or (m.start() == best[1] and m.end() > best[2])):
                best = (field, m.start(), m.end())
    if best:
        return best
    # "etichtta", "comento": the closest field word, for words of 5 letters or more
    vocab = {w: f for f, ws in SYNONYMS.items() for w in ws if " " not in w and len(w) >= 5}
    for m in re.finditer(r"[\wàèéìòù]{5,}", text, re.I):
        close = difflib.get_close_matches(m.group(0).lower(), vocab, n=1, cutoff=0.8)
        if close and not _verb_at(m.group(0)):
            return vocab[close[0]], m.start(), m.end()
    return None


_CLEAR_RE = re.compile(r"(?<!\w)(?:" + "|".join(CLEAR) + r")\w*|(?<!\w)lascia\w*\s+vuot\w*", re.I)
_SET_RE = re.compile(r"(?<!\w)(?:" + "|".join(v.strip() for v in SET) + r")\w*", re.I)
_EMPTY_RE = re.compile(r"(?<!\w)(?:senza|niente|nessun\w*|vuot\w*|via|no|without|none|nothing|empty|blank)(?!\w)", re.I)


def _verb_at(clause: str) -> tuple[str, int, int] | None:
    """The first verb anywhere in the clause ("puoi togliere l'anno?"): (op, start, end)."""
    hits = [(m.start(), "clear", m.end()) for m in _CLEAR_RE.finditer(clause)]
    hits += [(m.start(), "set", m.end()) for m in _SET_RE.finditer(clause)]
    if not hits:
        return None
    start, op, end = min(hits)
    return op, start, end


def _verb(clause: str) -> str | None:
    v = _verb_at(clause)
    return v[0] if v else None


def _protect(text: str) -> tuple[str, list[str]]:
    quoted = []

    def keep(m):
        quoted.append(m.group(2))
        return f"\x00{len(quoted) - 1}\x00"
    return re.sub(r"([\"“«'‘])(.+?)([\"”»'’])(?=\W|$)", lambda m: keep(m) if len(m.group(2)) > 1 and m.group(1) != "'" else m.group(0), text), quoted


def _restore(s: str, quoted: list[str]) -> str:
    return re.sub(r"\x00(\d+)\x00", lambda m: quoted[int(m.group(1))], s)


def parse(text: str) -> dict:
    """{"actions": [{"op": "clear"|"set", "field": ..., "value": ...}], "all": bool}"""
    raw = " ".join((text or "").split())
    if not raw:
        raise NotUnderstood("")
    everything = bool(ALL.search(raw))
    body, quoted = _protect(raw)
    body = " ".join(_SCOPE.sub(" ", body).split()).strip(" .!?,")   # "a tutte le tracce", anywhere
    parts = re.split(r"(,|;|\s+e\s+|\s+ed\s+|\s+poi\s+|\s+and\s+|\s+then\s+)", body)
    actions, op = [], None
    for i in range(0, len(parts), 2):
        c, sep = parts[i].strip(), (parts[i - 1] if i else "")
        if not c:
            continue
        verb = _verb_at(c)
        found = _field_at(c)
        if not verb and actions and actions[-1]["op"] == "set" and not found:
            # "metti genere Drum e Bass": the " e " was part of the value
            actions[-1]["value"] += (sep if sep.strip() in (",", ";") else f" {sep.strip()} ") + _restore(c, quoted)
            actions[-1]["value"] = " ".join(actions[-1]["value"].split())
            continue
        if verb and found and verb[1] > found[1]:
            # "anno lo togli", "bpm: cancella": the verb after the field still counts
            pass
        if not verb and found:
            rest = (c[:found[1]] + " " + c[found[2]:]).strip()
            if _EMPTY_RE.search(rest) or not rest:
                # "senza anno", "bpm vuoto", or just "e i bpm" after a "togli"
                verb = ("clear", 0, 0) if (_EMPTY_RE.search(rest) or op != "set") else None
            elif op is None or op == "set":
                verb = ("set", 0, 0)        # "anno 2024", "genere: Techno"
        op = verb[0] if verb else op
        if not op:
            raise NotUnderstood(c)
        if op == "clear" and ALL_FIELDS.search(c):
            actions += [{"op": "clear", "field": f, "value": ""} for f in FIELDS]
            continue
        if not found:
            raise NotUnderstood(c)
        field, start, end = found
        if op == "clear":
            actions.append({"op": "clear", "field": field, "value": ""})
            continue
        # set: "metti genere Techno", "imposta l'anno a 2024", "metti Techno come genere"
        after = re.sub(r"^\s*(?:a|in|con|=|:|come|su|uguale a|al valore|è|e'|to|as|with|equal to|=)\s*", "", c[end:]).strip()
        vend = verb[2] if verb and verb[2] <= start else 0
        before = re.sub(r"^\s*" + _ARTICLE + "?", "", c[vend:start]).strip()
        before = re.sub(r"\s*\b(?:come|nel|nella|nello|nell'|sul|sulla|sull'|in|a|il|lo|la|l'|as|the|to|in|on)\s*$", "", before).strip()
        value = after or before
        value = _restore(value, quoted).strip(" .?!\"“”«»'")
        if not value:
            raise NotUnderstood(c)
        actions.append({"op": "set", "field": field, "value": value})
    if not actions:
        raise NotUnderstood(raw)
    seen, out = set(), []
    for a in actions:                       # last word on a field wins
        if a["field"] not in seen:
            seen.add(a["field"])
            out.append(a)
        else:
            out = [x for x in out if x["field"] != a["field"]] + [a]
    return {"actions": out, "all": everything}


# ---------------------------------------------------------------- Apple's on-device model

def helper_path() -> str | None:
    here = [Path(getattr(sys, "_MEIPASS", "")) / "freaky", Path(sys.executable).parent / "freaky",
            Path(__file__).resolve().parent.parent / "packaging" / "bin" / "freaky"]
    for p in here:
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
    return None


def _macos_major() -> int:
    try:
        return int(platform.mac_ver()[0].split(".")[0])
    except ValueError:
        return 0


_status_cache: dict = {}


def model_status() -> str:
    """"ok", or why the model cannot be used (shown in the Freaky window)."""
    if "s" in _status_cache:
        return _status_cache["s"]
    exe = helper_path()
    if sys.platform != "darwin" or _macos_major() < 26:
        s = T("needs macOS 26")
    elif not exe:
        s = T("assistant not included")
    else:
        try:
            out = subprocess.run([exe, "--check"], capture_output=True, text=True, timeout=10)
            s = (out.stdout.strip() or T("not available"))
        except (OSError, subprocess.TimeoutExpired):
            s = T("not available")
    if s != "ok" and ("pronto" in s or "ready" in s):       # still downloading: ask again next time
        return s
    _status_cache["s"] = s
    return s


def ask_model(text: str) -> dict:
    exe = helper_path()
    req = {"text": text, "fields": [{"key": k, "label": FIELD_LABELS[k], "words": SYNONYMS[k]} for k in FIELDS]}
    out = subprocess.run([exe], input=json.dumps(req), capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise NotUnderstood((out.stderr or "").strip() or T("the model did not answer"))
    got = json.loads(out.stdout)
    actions = []
    for a in got.get("actions", []):
        f, op = a.get("field"), a.get("op")
        if f not in FIELDS or op not in ("clear", "set"):
            continue
        value = "" if op == "clear" else str(a.get("value") or "").strip()
        if op == "set" and not value:
            continue
        actions.append({"op": op, "field": f, "value": value})
    if not actions:
        raise NotUnderstood(text)
    return {"actions": actions, "all": bool(got.get("allTracks")) or bool(ALL.search(text))}


COVER = re.compile(r"copertin|cover|artwork|immagin|image|picture", re.I)


def understand(text: str) -> dict:
    """Rules first; Apple's model only for what the rules do not get."""
    try:
        got = parse(text)
        if any(a["field"] == "cover" and a["op"] == "set" for a in got["actions"]):
            raise NotUnderstood("cover")            # a new cover is chosen by clicking the cover
        return {**got, "engine": "rules"}
    except NotUnderstood as ex:
        if str(ex) == "cover" or model_status() != "ok":
            raise
        return {**ask_model(text), "engine": "model"}


def summary(actions: list[dict], n: int) -> str:
    cleared = [T(LABELS[a["field"]]) for a in actions if a["op"] == "clear" and a["field"] != "cover"]
    parts = [T("remove the cover")] if any(a["field"] == "cover" for a in actions) else []
    if len([a for a in actions if a["op"] == "clear" and a["field"] != "cover"]) == len(FIELDS):
        parts.append(T("clear all fields"))
    elif cleared:
        parts.append(T("clear {fields}", fields=_join(cleared)))
    for a in actions:
        if a["op"] == "set":
            parts.append(T("set {field} to “{value}”", field=T(LABELS[a["field"]]), value=a["value"]))
    what = ", ".join(parts)
    return Tn(n, "{what} on {n} track.", "{what} on {n} tracks.", what=f"{what[:1].upper()}{what[1:]}")


def _join(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else T("{list} and {last}", list=", ".join(xs[:-1]), last=xs[-1])
