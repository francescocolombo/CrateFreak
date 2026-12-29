# cratefreak

Mac app (Apple Silicon) that fixes tags and covers directly inside audio files
(MP3, AIFF, WAV, FLAC) and looks up data and covers on Beatport, Apple Music, Deezer and MusicBrainz.
Called Music Manager up to 0.1.14. `README.md` presents the app, `docs/guide.md` is the user guide,
`CONTRIBUTING.md` is for developers; each has an Italian twin (`*.it.md`): keep both in sync. This repository is public: no personal data,
secrets or private notes in files or commits.

## Conventions

- **Engineering work is in English**: code, identifiers, comments, docstrings, commit messages,
  branch names, PR titles and descriptions, and developer docs (this file included).
- **Commits and PR titles follow [Conventional Commits](https://www.conventionalcommits.org/)**:
  `type(scope): summary` in the imperative, lowercase, no trailing period, about 72 characters max.
  Types: `feat`, `fix`, `refactor`, `perf`, `style`, `test`, `docs`, `build`, `ci`, `chore`.
  Common scopes: `ui`, `core`, `rules`, `formats`, `sources`, `musicbrainz`, `freaky`, `dupes`,
  `organize`, `history`, `updater`, `changelog`, `release`.
- **PR descriptions**: `## Summary`, `## Changes`, `## Testing`. Say what was not tested and why.
- **Branches**: `type/short-description` (e.g. `feat/inline-search`) unless the tooling assigns one.
- **The name is always lowercase, `cratefreak`**, in every text people read, also at the start of a sentence, as in
  the logo. `CrateFreak` stays only in technical names (`CrateFreak.app`, downloads, settings and backup
  folders): changing those would break updates or lose settings.
- **One payoff everywhere**: "All your tracks, fixed." / "Tutti i tuoi brani, sistemati." (app introduction, Settings → About, README,
  release pages, link preview, posts). Never write another tagline under the logo.
- **The app is bilingual, English (default) and Italian**. User-facing
  text is written in English in the code, wrapped in `T()` / `Tn()` / `N_()`, and translated in
  `cratefreak/locales/it.json`. Every new or changed string needs its Italian entry: the tests fail
  otherwise (`python -m cratefreak.i18n` lists what is missing). See *Translations* in `CONTRIBUTING.md`.
- **The language follows the Mac** (Italian Mac → Italian, anything else → English); Settings →
  Language can force one; `CRATEFREAK_LANG=en|it` overrides both (tests run in English).
- **Release notes and README are in both languages**: `CHANGES` in `cratefreak/changelog.py` holds
  `(English, Italian)` pairs; the README, guide and CONTRIBUTING have an Italian `*.it.md` twin.
- File name tokens and Freaky commands accept English and Italian (`{artist}` = `{artista}`).

## Architecture

- **Python 3.10+**, not Electron: a small HTTP server on 127.0.0.1 (`cratefreak/app.py`)
  plus a native window via **pywebview**; without pywebview it opens in the browser.
- **UI**: `cratefreak/ui/` (`index.html`, `app.css`, `app.js`, `i18n.js`), built with the `@ui-sdk/web`
  web components vendored in `cratefreak/ui/vendor/`. Use those, no other component library, and follow
  *Interface rules* in `CONTRIBUTING.md`.
  `onboarding.js` / `onboarding.css` are the introduction of the first start: example tracks only, nothing is written.
  `i18n.js` loads the catalog from `/api/i18n` and translates the static English HTML at load.
- **Logic**:
  - `formats.py` per-format read/write (mutagen)
  - `rules.py` cleanup rules and preview
  - `core.py` scan, proposal, apply
  - `sources.py` stores and covers; `musicbrainz.py` MusicBrainz and AcoustID
  - `freaky.py` natural-language commands; `dupes.py` duplicates; `organize.py` file naming
  - `history.py` undo last Apply; `updater.py` updates; `changelog.py` What's new card
  - `i18n.py` languages, `T()`/`Tn()`, completeness check; `tokens.py` file-name tokens in both languages;
    `locales/it.json` the Italian catalog
- **Packaging**: `packaging/CrateFreak.spec` (PyInstaller), layered icon `packaging/CrateFreak.icon`,
  `packaging/freaky/main.swift` (bridge to Apple's on-device model, macOS 26).
- User data: `~/Library/Application Support/CrateFreak/` (settings.json, vocabulary.json),
  backups in `~/Music/CrateFreak Backup/<date>/`.

## Commands

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m cratefreak                 # window
python -m cratefreak ~/Music/Promo   # open a folder
python -m cratefreak --browser       # in the browser
pip install pytest && python -m pytest -q tests   # needs ffmpeg
```

Benchmarks (`tools/bench/`, read only, on a synthetic library; never on real music):

```bash
pip install numpy                                              # dev only
python tools/bench/make_library.py /tmp/bench/lib 4000 --unique-covers
HOME=/tmp/bench/home python tools/bench/bench_backend.py /tmp/bench/lib
HOME=/tmp/bench/home python -m cratefreak --serve --port=8765 /tmp/bench/lib &
node tools/bench/bench_ui.js                                   # needs Playwright
```

Changes in `cratefreak/ui/`: reload the window. Changes to `.py` files: restart the app.

## Invariants

- The audio file is the single source of truth: no database, XML or external mapping.
- Files are written only on a confirmed **Applica**, and only what the preview shows.
- Never touch DJ software data: Serato (`GEOB`), Traktor (`PRIV:TRAKTOR4`),
  Mixed In Key key (`TXXX:INITIALKEY`), or the audio itself.
- Store data fills empty fields only, and only when artist and title match.
- Running from source uses the same settings and backups as the installed app:
  test Applica on a folder of copies.

## Release

- Before every release add the version **at the top** of `CHANGES` in `cratefreak/changelog.py`:
  the workflow fails without it. Each line is an `(English, Italian)` pair, short and professional.
  New feature: "Name: what it does." / "Nome: cosa fa." Fix: "Fixed: …" / "Corretto: …".
  UI-only work: the `UI` line.
- The release page is made from the same lines by `tools/release_notes.py` (English, then Italian):
  never write it by hand. What the app is and why lives in the README.
- Publish from GitHub, *Actions → Release app → Run workflow* with the version number, or push a tag `vX.Y.Z`.
  The workflow runs the tests, compiles the icon, builds the arm64 app and publishes it in the
  releases of this repository, with the tag on the commit it was built from.
  The app is GPL-3.0-or-later (mutagen is GPL): `tools/licenses.py` collects the license texts it ships.
- The app looks for updates in the releases of `francescocolombo/cratefreak`: renaming the repository or
  making it private stops the updates.
- Apple Silicon only since 0.5.0. Each release also carries the same app as
  `MusicManager-mac-arm64.zip`, its old name.

## Definition of done

1. `python -m pytest -q tests` passes (it includes the translation check).
2. If the user will notice the change: entry in `changelog.py` and README or guide updated, in both languages.
3. For UI work: open it and actually look at it, in English and in Italian, including with a narrow list.
