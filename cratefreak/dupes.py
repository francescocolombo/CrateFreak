"""Duplicate tracks: the same song present more than once in the folder.

Two files are the same track when artist and title match once normalised (case, accents,
"feat." credits, "Original Mix") and their lengths differ by a few seconds at most.
Another mix ("Extended Mix", "Dub", "Remix") is a different track and is kept apart."""
import re
import unicodedata

MAX_GAP = 3.0                       # seconds between the two lengths
_FEAT = re.compile(r"\s*[\(\[]?\b(feat|ft|featuring)\b\.?.*?([\)\]]|$)", re.I)
_ORIGINAL = re.compile(r"\s*[\(\[]\s*original( mix)?\s*[\)\]]", re.I)


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = _ORIGINAL.sub("", s)
    s = _FEAT.sub(" ", s)
    s = s.replace("&", " and ")
    s = re.sub(r"[^\w]+", " ", s)
    return " ".join(s.split())


def groups(items: list[tuple[str, str, str, float]]) -> list[list[str]]:
    """items: (path, artist, title, seconds). Returns groups of paths (2 or more each),
    in the order the first track of each group appears."""
    by_key: dict[tuple[str, str], list[tuple[str, float]]] = {}
    for path, artist, title, secs in items:
        a, t = norm(artist), norm(title)
        if not a or not t:
            continue                # without artist and title we cannot tell
        by_key.setdefault((a, t), []).append((path, secs or 0.0))
    out = []
    for tracks in by_key.values():
        if len(tracks) < 2:
            continue
        # split by length: a track belongs to a group if it is close to one of its tracks
        bunches: list[list[tuple[str, float]]] = []
        for p, secs in sorted(tracks, key=lambda x: x[1]):
            if bunches and (not secs or not bunches[-1][-1][1] or secs - bunches[-1][-1][1] <= MAX_GAP):
                bunches[-1].append((p, secs))
            else:
                bunches.append([(p, secs)])
        out += [[p for p, _ in b] for b in bunches if len(b) > 1]
    order = {p: i for i, (p, *_rest) in enumerate(items)}
    for g in out:
        g.sort(key=order.get)
    return sorted(out, key=lambda g: order[g[0]])
