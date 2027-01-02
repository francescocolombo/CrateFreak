# Developing cratefreak

**English** · [Italiano](CONTRIBUTING.it.md)

## Run from source

Needs Python 3.10 or newer (the one in macOS is too old): `brew install python@3.12 chromaprint`
(chromaprint provides `fpcalc`, for Recognize by sound).

```bash
git clone https://github.com/francescocolombo/cratefreak.git
cd cratefreak
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m cratefreak                 # opens the window (title "cratefreak 0.0.0-dev")
python -m cratefreak ~/Music/Promo   # opens a folder right away
python -m cratefreak --browser       # in the browser instead of the window
CRATEFREAK_LANG=it python -m cratefreak   # in Italian, whatever the Mac and Settings say
```

- **Interface changes** (`cratefreak/ui/`: `index.html`, `app.css`, `app.js`): save the file and
  reload, no restart needed. In the window: right-click → *Reload* (there is also *Inspect Element*);
  in the browser ⌘R.
- **Python changes** (`cratefreak/*.py`, `cratefreak/locales/*.json`): close and run
  `python -m cratefreak` again.
- To update the code: `git pull`. For the next release, add the notes in
  `cratefreak/changelog.py`, in English and Italian (the workflow stops if the version is missing).
- From source it uses the same settings and backup folder as the installed app, and Apply really
  writes to the files: try it on a folder of copies.
- From source neither the introduction nor the What's new card opens by itself. Launch with
  `CRATEFREAK_SHOW_INTRO=1` or `CRATEFREAK_SHOW_NEWS=1` before `python -m cratefreak` to see them as on a first
  start or after an update; the introduction is also in Settings → *About*.

## Test

```bash
pip install pytest
python -m pytest -q tests    # needs ffmpeg
```

To measure performance on a made-up library (never on real music) use the tools in
`tools/bench/`: see `CLAUDE.md`.

## Code

`cratefreak/formats.py` (read/write per format), `cratefreak/rules.py` (rules and preview),
`cratefreak/core.py` (scan, proposal, apply), `cratefreak/sources.py` (stores and covers),
`cratefreak/app.py` + `cratefreak/ui/` (interface). The interface uses the `@ui-sdk/web` web
components (copied into `cratefreak/ui/vendor/`).

### Interface rules

The components are used as the [UI SDK](https://www.npmjs.com/package/@ui-sdk/web) docs say, and the glass in
`app.css` follows the layout rules of [liquid-glass](https://github.com/bilalgursen/liquid-glass). That kit is
made for React, so the app applies its rules, not its code.

- **Glass** only on controls and on what floats (dock, dialogs, menus, toasts). Panels, rows and notes are plain,
  and there is never glass on top of glass.
- **One height per row** (32 px), at least 8 px between separate buttons. Actions on the same thing share one
  piece of glass: a `ui-toolbar`, which is a single tab stop.
- **Icon buttons** have an `aria-label` and the shared tooltip `#tip`. The tooltip trigger goes *outside* the
  component wrapper: `<ui-tooltip-trigger for="tip" payload="Text"><ui-button><button>…`. The × that closes
  something keeps a plain `title`, otherwise Esc would close the tooltip first.
- **Disabled** is set on the wrapper (`<ui-button disabled>`, `setEnabled()` in `app.js`), never faked with opacity.
  With `focusable-when-disabled` the button can still be reached and its tooltip says why it is off.
- **Questions** that need an answer are a `ui-alert-dialog`; everything else is a `ui-dialog`.
- **Fields** are a `ui-field` with its label and description.
- **Dark mode** starts from a near black, `#0E0E10`, never from pure black. What is closer to you is
  lighter: window `#0E0E10`, menus and dialogs `#1E1E21`, hover and tracks `#27272B`. Use the tokens in `app.css`, not
  fixed colors, and keep text at 4.5:1 or more on all three levels (7:1 for body text on the window) and control borders at 3:1.
- **Motion** follows [Emil Kowalski's rules](https://github.com/emilkowalski/skills): first ask if it needs to move at
  all, and the more often something is seen, the less it moves. The record of the logo (`logo.js`) turns in two
  places only: at the top left while a search goes on in the background, and in the window that writes the files (the
  introduction, `onboarding.js`, shows the same record at the foot of its card). It
  turns at a constant speed and gets upright when the work is done; after an error a warning takes its place. Anything
  else that needs a sign of progress has a bar or a Lucide icon, such as the arrow of the Beatport window. With *Reduce
  motion* they fade instead of moving.

To update UI SDK, replace `web/`, `web.js` and `web.css` in `cratefreak/ui/vendor/ui-sdk/` with the ones in `browser/`
of the npm package, and `LICENSE` with its own; change `VERSION`, then look at the whole app again.

## Publish a version

1. Add the version at the top of `cratefreak/changelog.py`, in English and Italian. The same lines fill the
   *What's new* card and the release page; `python tools/release_notes.py 0.6.1` prints the page.
2. On GitHub, *Actions → Release app → Run workflow* and type the number (e.g. `0.6.1`), or push a tag `v0.6.1`.
   The workflow runs the tests, builds the app for Apple silicon and publishes it in the
   [releases](https://github.com/francescocolombo/cratefreak/releases) of this repository, tagging its source. No secret is needed.
   The compiled icon is taken from the latest release and compiled again only when `packaging/CrateFreak.icon`,
   `packaging/freaky` or `packaging/compile_icon.sh` changed since then.

## Translations

English is the source language: every user-facing text is written in English in the code and
the English text is the key of its Italian translation in `cratefreak/locales/it.json`
(like gettext or Apple's String Catalogs). One catalog serves the Python side and the interface.

- Python: `from .i18n import T, Tn, N_`. `T("Cover from {source}", source=name)`;
  `Tn(n, "{n} track", "{n} tracks")` for plurals; `N_("…")` marks a string in a module-level
  table, translated with `T()` where it is shown.
- JavaScript (`cratefreak/ui/app.js`): `import { T, Tn } from "./i18n.js"`, same calls.
  Write the English text as one `"…"` literal so the check can find it.
- `index.html`: plain English text (and `title`, `aria-label`, `placeholder`), translated when
  the page loads.
- Plural entries in `it.json` are keyed by the English plural and hold `{"one": …, "other": …}`.
- `python -m cratefreak.i18n` lists missing or unused translations, placeholders that differ and
  missing plural forms; the tests run the same check, so a new string without its Italian
  translation fails the build.
- The release notes in `cratefreak/changelog.py` are `(English, Italian)` pairs.
- File name tokens: canonical English names in `cratefreak/tokens.py`, with Italian aliases.
