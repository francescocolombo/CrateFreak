"""Print the text of a release page, in English and Italian, from cratefreak/changelog.py.

    python tools/release_notes.py 0.6.1
    python tools/release_notes.py 0.4.3 CrateFreak-mac-arm64.zip CrateFreak-mac-x86_64.zip

The release workflow publishes this text with the app. The changes come
from CHANGES, the same lines as the What's new window: write them once, there.

The file names after the version are the ones attached to an existing release: with them the page
also fits the old releases, which had an Intel app, another app name or no changelog entry
(see .github/workflows/release-pages.yml)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cratefreak import changelog  # noqa: E402

HOME = "https://github.com/francescocolombo/cratefreak#readme"

PAGE = """\
**All your tracks, fixed.** cratefreak is a Mac app for people obsessed with a tidy music library: it cleans up names, tags and covers inside the audio files, so your library is in order wherever you open it. [What it does and why]({home})

{en}

## Download

1. {get_en}
2. The first time, open the app, then go to **System Settings → Privacy & Security** and click **Open Anyway**: the app is not notarized by Apple yet.

Already using cratefreak? The app offers the update by itself at launch.

---

## Italiano

**Tutti i tuoi brani, sistemati.** cratefreak è un'app per Mac, per maniaci della libreria musicale in ordine: sistema nomi, tag e copertine dentro i file audio, così la tua libreria è a posto ovunque la apri. [Cosa fa e perché]({home})

{it}

### Download

1. {get_it}
2. La prima volta apri l'app, poi vai in **Impostazioni di Sistema → Privacy e sicurezza** e fai clic su **Apri comunque**: l'app non è ancora autenticata da Apple.

Usi già cratefreak? È l'app a proporti l'aggiornamento all'avvio.

---

<sub>{note}</sub>
"""


# (English, Italian)
GET = ("Download **{arm}** below, open it and move cratefreak to the Applications folder. You need a Mac with Apple silicon (M1 or later).",
       "Scarica **{arm}** qui sotto, aprilo e sposta cratefreak nella cartella Applicazioni. Serve un Mac con chip Apple (M1 o successivo).")
GET_INTEL = ("Download **{arm}** (Macs with Apple silicon, M1 or later) or **{intel}** (Intel Macs) below, open it and move the app to the Applications folder.",
             "Scarica **{arm}** (Mac con chip Apple, M1 o successivo) o **{intel}** (Mac Intel) qui sotto, aprilo e sposta l'app nella cartella Applicazioni.")
NOTE = ("MusicManager-mac-arm64.zip is the same app under its old name.",
        "MusicManager-mac-arm64.zip è la stessa app con il vecchio nome.")
NOTE_INTEL = ("The MusicManager-mac files are the same app under its old name: versions up to 0.1.14 need them to update.",
              "I file MusicManager-mac sono la stessa app con il vecchio nome: servono alle versioni fino alla 0.1.14 per aggiornarsi.")
NOTE_OLD_NAME = ("cratefreak was called {name} in this version.", "In questa versione cratefreak si chiamava {name}.")
EARLY = ("Early version, kept for reference.", "Una delle prime versioni, conservata come riferimento.")
OLD_NAMES = {"MusicManager": "Music Manager", "TagTool": "TagTool"}


def release_notes(version: str, assets: list[str] | None = None) -> str:
    """The Markdown of the release page. assets: the files of a release already published.
    KeyError if the version is not in the changelog, unless it is an old release (with assets)."""
    lines = dict(changelog.CHANGES).get(version)
    if lines is None and not assets:
        raise KeyError(version)
    if lines:
        news = [f"{title}\n\n" + "\n".join(f"- {line[lang]}" for line in lines)
                for lang, title in enumerate(("## What's new", "### Novità"))]
    else:
        news = list(EARLY)

    names = assets or ["CrateFreak-mac-arm64.zip"]
    app = next(a for a in ("CrateFreak", "MusicManager", "TagTool") if f"{a}-mac-arm64.zip" in names)
    arm, intel = f"{app}-mac-arm64.zip", f"{app}-mac-x86_64.zip"
    get = [t.format(arm=arm, intel=intel) for t in (GET_INTEL if intel in names else GET)]
    note = NOTE_OLD_NAME if app in OLD_NAMES else NOTE_INTEL if intel in names else NOTE
    return PAGE.format(home=HOME, en=news[0], it=news[1], get_en=get[0], get_it=get[1],
                       note=" · ".join(note).format(name=OLD_NAMES.get(app, "")))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python tools/release_notes.py VERSION [ATTACHED_FILE ...]")
    try:
        print(release_notes(sys.argv[1], sys.argv[2:]), end="")
    except KeyError:
        sys.exit(f"Version {sys.argv[1]} is missing from cratefreak/changelog.py")
