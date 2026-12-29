# cratefreak user guide

**English** · [Italiano](guide.it.md)

## The first start

A short introduction shows how the app works, on made-up tracks: open a folder, check the changes, find a missing cover,
apply and undo, organize into folders. No file is touched, and only the key notation you pick there is saved.
**Skip** closes it; **Settings → About → Take the tour** opens it again.

## Clean and apply

Choose a folder, or drag it onto the empty window: the **Optimization** column and the **To optimize** filter tell what needs fixing in
each track. The track sheet shows every field with the value it will have after Apply, the value it
has now and the reason for the change, split into **Cover**, **ID tag**, **Metadata** and **File name**.
Click a value to edit it, or keep the original. Fields that are not listed as changes stay as they are.

In **Settings** you choose which rules to use: the ones turned off do not show in the preview and are
not written. The choice is saved in `~/Library/Application Support/CrateFreak/settings.json`.

| What | Result |
|---|---|
| Tag version (MP3/AIFF/WAV) | ID3v2.3, read the same way by Apple Music, Traktor and the others |
| ID3v1 (MP3) | removed |
| Cover | one only, JPEG, longest side 1000px at most (never enlarged), type "front" |
| Missing covers | for tracks with no cover (or a cover under 500px) it searches Beatport, Apple Music, Deezer and MusicBrainz, in this order, in the background, and suggests it in the preview only if artist and title match. If none is found "Find a cover" stays: you pick one from the stores |
| Comments | one only; promo/link comments ("Purchased at…", URLs…) and secondary comments removed |
| Duplicate fields | one value per field (e.g. FLAC `ORGANIZATION` + `LABEL` → `LABEL`, `DESCRIPTION` → `COMMENT`) |
| Grouping | written both to `TIT1` (Traktor and others) and `GRP1` (Apple Music), with the same value |
| Text | double spaces, invisible characters, `[www.site.com]` and the like removed; BPM `124.00` → `124` |
| Artist in the title | `Artist - Title` in the Title field → the title only |
| Album artist | off by default: empty or different → same as Artist (compilations stay as they are) |
| Consistency across tracks | the same artists/labels/genres written differently (capitals, accents, `&`/`and`) → the most used spelling |
| Useless fields | store links (`WXXX`, `WOAF`…), Windows Media/Amazon data, encoder |
| Key | in the notation chosen in Settings: Camelot (`8A`), Open Key (`1m`), musical (`Am`) or don't convert. The Mixed In Key field (`TXXX:INITIALKEY`) stays as it is |
| File name | empty Artist and Title → taken from names like `01 - Artist - Title` |
| Rename the file | off by default (on if you already used the app before 0.6.6). When on, the file becomes `Artist - Title.mp3` (pattern can be changed in Settings → File name). If a field of the pattern is empty the file stays as it is; if the name already exists ` (2)` is added. The confirmation before Apply says how many files get a new name. Traktor and Apple Music look for the old name: in Traktor *Check Consistency* → *Relocate*, in Apple Music add the folder again |
| **Never touched** | DJ software data: Serato (`GEOB`) and Traktor (`PRIV:TRAKTOR4`) cue points and beatgrids, Mixed In Key key, the audio |

## Fill in missing data

**Update data from…**, under the waveform, asks one source at a time for the selected tracks:

| Source | What it gives |
|---|---|
| Beatport | data and cover, including BPM, key, label and catalog number; the cover also replaces the one in the file. Tracks it cannot find can be picked by hand on the site |
| Apple Music | album, genre, year |
| Deezer | label, ISRC, sometimes BPM |
| Recognize by sound | artist, title and data from MusicBrainz, through the AcoustID fingerprint. It needs a free key in Settings → Online stores: create one at https://acoustid.org/new-application |
| From the file name | a template like `{track} - {artist} - {title}` fills the fields, offline |

- Data goes **only into empty fields**, and only when artist and title match; mix and length decide between
  versions, and an ISRC in the file is looked up first. A track you pick by hand replaces the values.
- If the title has no version, the store's one is added: `Title (Extended Mix)` (can be turned off).
- Covers can also be picked by hand from Beatport, Traxsource, Bandcamp and Juno Download.

## Edit faster

- **Freaky**: write what to change in the selected tracks, for example "remove the year and bpm" or "set
  genre to Techno" (Italian works too: "togli l'anno e i bpm"). Common commands work offline; for freer
  sentences it uses Apple's on-device model (macOS 26 with Apple Intelligence on).
- **Suggestions while you type**: values already in the library (`hou` → `House`); a different spelling of
  a known value becomes the one already used. They are kept in `vocabulary.json`, next to the settings.
- **Undo and Redo**: ⌘Z and ⇧⌘Z for every action, Apply included. Files changed afterwards by another app
  stay as they are.
- **Listening**: space bar for play/pause, ← → for 10 seconds back/forward.

## Organize and find duplicates

- **Rename the file** with the pattern `{artist} - {title}`. Fields: `{artist} {title} {remixer} {album}
  {label} {year} {track} {bpm} {key} {catalog} {genre}`, or their Italian names.
- **Organize** copies or moves the selected tracks into folders by genre, artist, label, year or key, with a
  preview. No file is ever overwritten.
- **Duplicates**: same artist and title (without "feat." and "Original Mix") and almost the same length. The
  filter shows up only when there are some; the track sheet shows the copies so you choose which one to keep.

## After Apply

DJ programs remember what they read the first time. For tracks already in their library:

- **Traktor**: select the tracks → right-click → *Reload Metadata from File*. If the file was renamed:
  *Check Consistency* → *Relocate*.
- **Serato DJ**: *Files* panel → *Re-scan File Info*, or drag only some tracks onto the button.
- **rekordbox**: right-click the tracks → *Reload Tag* (it replaces the information edited in rekordbox).
- **Apple Music**: rereads the tags when you open *Get Info* or play the track. If the file was renamed, add
  the folder again.
- Support for tags in WAV files varies from program to program: AIFF is a safer choice.

## Language

The app is in **English** and **Italian** and follows the language of the Mac: Italian on an Italian Mac,
English with any other. **Settings → Language** can force one. File name patterns and Freaky commands work
in both.

## Install and update

The app needs a Mac with Apple silicon (M1 or later). It is not notarized by Apple: the
first time, open it, then go to **System Settings → Privacy & Security → Open Anyway**. At launch it checks
the public repository for a new version and updates with one click; a small *What's new* card then shows what
changed. Up to 0.1.14 it was called Music Manager.
