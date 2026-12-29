<p align="center">
  <img src="docs/images/logo.svg" alt="cratefreak" width="440">
</p>

<p align="center">
  <strong>All your tracks, fixed.</strong><br>
  A Mac app for people obsessed with a tidy music library. It cleans up names, tags and covers
  inside the audio files, so your library is in order wherever you open it.
</p>

<p align="center">
  <a href="https://github.com/francescocolombo/cratefreak/releases/latest"><strong>Download the latest version</strong></a>
  · <a href="#install">Install</a>
  · <a href="https://github.com/francescocolombo/cratefreak/releases">What's new</a><br>
  <sub>Free and open source · Mac with Apple silicon · MP3, AIFF, WAV, FLAC</sub>
</p>

<p align="center"><strong>English</strong> · <a href="README.it.md">Italiano</a></p>

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/cratefreak-en-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/cratefreak-en-light.png">
  <img src="docs/images/cratefreak-en-light.png" alt="cratefreak: the track list on the left with what needs fixing in each track; on the right, one track with its values before and after">
</picture>
</p>

Some people can live with a missing cover. We can't.

I've lost count of the hours I've spent tidying my music. I fixed titles, albums and years by hand, one track at a time, and kept wishing there was an app for it. There wasn't, so I made one.

cratefreak is for anyone who can't stand a messy library. It tidies up the names, finds the album, year and cover when they are missing, and throws out whatever has nothing to do with the track. I'm a DJ too, so it gets along with Traktor, Serato and rekordbox.

## What it sets out to do

**Put your music library in order, down to the last cover.**

Every track should carry its own information, written the right way, and nothing that doesn't belong there. cratefreak has three goals:

1. **Make the whole library speak one language.** One spelling for each artist and label, one cover per track, one key notation, file names that follow one pattern.
2. **Tidy up once.** The information is written inside the audio file, in the fields and formats music programs commonly read. Change program, computer or USB stick, and it comes along.
3. **Leave the last word to you.** You see every change before it is written, and you can undo it.

There is no cratefreak library to maintain and nothing to export: the file is the only copy that counts.

## One track, before and after

| | Before | After |
|---|---|---|
| **File name** | `01_low_tide_ext_FINAL.mp3` | `Nora Vale - Low Tide (Extended Mix).mp3` |
| **Title** | `Low Tide  (Extended Mix) [www.promo-pool.net]` | `Low Tide (Extended Mix)` |
| **Label** | `harbour wax` | `Harbour Wax` |
| **Genre** | `deep house` | `Deep House` |
| **BPM** | `122.00` | `122` |
| **Key** | `Am` | `8A` |
| **Comment** | `Purchased at www.promo-pool.net` | *empty* |
| **Cover** | PNG, 1400 × 1400 | JPEG, 1000 × 1000 |

<sub>A made-up track, cleaned with the default settings plus *Rename the file*, and no online search. Label and genre take the spelling most used in the folder.</sub>

## Why it exists

A music library grows for years, one file at a time, and every file brings its own mess:

- **Files arrive untidy.** Store links in the comments, a website in the title, covers that are missing, tiny or enormous.
- **The same name is written in many ways.** One label spelled three ways becomes three labels, and its tracks end up scattered.
- **What you fix in one program can stay there.** If the correction only reaches that program's library, you start again when you change.

And then there is the pleasure of order. If you can't stand one crooked sleeve on the record shelf, your digital crate deserves the same care. That is the *freak* in cratefreak.

**It is for you if** you have years of files from stores, promos and rips, if you want a new folder clean before you import it, or if you simply notice when one cover is missing.

**And if you DJ,** order is part of the job: you have to find the right track in seconds, and you rarely play on the same software forever. Traktor at home, rekordbox in the club, Serato on a friend's controller: each reads tags its own way, but the information is already in the file.

## How it works

1. **Choose a folder.** cratefreak reads it and shows what could be better in each track. Nothing is changed.
2. **Check the preview.** Every field shows its value before and after. Edit it, or keep the original.
3. **Press Apply and confirm.** Only what you saw in the preview is written, and only to the tracks you selected.

Your files are safe along the way:

- **Backup first.** The originals are copied to `~/Music/CrateFreak Backup` before writing (you can turn this off), and ⌘Z brings them back.
- **DJ data is left alone.** Cue points, loops and beatgrids that Serato and Traktor save in the file are not touched. Neither is the audio.
- **Your music stays on your Mac.** No account, no upload of your files. Looking up covers and data sends only what identifies the track, such as artist and title, or an audio fingerprint if you use recognition by sound.

## What you can do with it

- **Clean the tags:** promo text, store links, fake values, duplicate fields and leftovers from other programs go away.
- **Complete them:** label, genre, year, BPM, key and more from Beatport, Apple Music or Deezer, depending on what each one offers.
- **Fix the covers:** missing or small ones are looked up on Beatport, Apple Music, Deezer and MusicBrainz, or you pick one from Beatport, Traxsource, Bandcamp or Juno Download.
- **Recognize unknown tracks:** from the file name, or by their sound (needs a free AcoustID key).
- **Rename and organize:** your own file name pattern, and folders by genre, artist, label, year or key.
- **Find duplicates:** compare format, length and size, and choose which copy to keep.
- **Ask in plain words:** with *Freaky* you write "remove the year and the bpm" and the change is prepared for all the selected tracks.

It works with **MP3, AIFF, WAV and FLAC**, in English and Italian, and is built for folders with thousands of tracks. Every rule, source and setting is in the [user guide](docs/guide.md).

## What it does not do

- It does not convert cue points, loops, beatgrids or playlists from one DJ program to another.
- It does not analyze the audio to calculate BPM and key: it takes them from the stores or from what is already in the file.
- It cannot make every program show every field. Some programs ignore some tags, and support for tags in WAV files varies the most: AIFF is a safer choice for uncompressed audio.

## Install

You need a Mac with **Apple silicon** (M1 or later).

1. Download `CrateFreak-mac-arm64.zip` from the [latest release](https://github.com/francescocolombo/cratefreak/releases/latest), open it and move **cratefreak** to the Applications folder.
2. Open it. macOS shows a warning, because the app is not notarized by Apple yet.
3. Go to **System Settings → Privacy & Security**, scroll down, click **Open Anyway** and confirm. This is needed only the first time ([Apple's guide](https://support.apple.com/en-us/102445)).

After that the app tells you when there is a new version and updates with one click.

## Already have these tracks in another program?

> [!IMPORTANT]
> A program looks for your files under the name they had when you imported them. cratefreak renames files only if you turn on *Rename the file* in Settings → File, off by default from 0.6.6: with it on, relocate the tracks in that program after Apply. New music is best cleaned **before** you import it.

Many programs, DJ software above all, also remember the tags they read the first time, so ask them to read the file again. The guide has the steps for [Traktor, Serato, rekordbox and Apple Music](docs/guide.md#after-apply).

## Questions and feedback

Found a problem or missing something? Use *Report a problem* in Settings → About, or [open an issue](https://github.com/francescocolombo/cratefreak/issues), with the app version, the file format and the program you play your music with. English and Italian are both fine.

The app is written in Python. To run it from source, change it or publish a version, see [CONTRIBUTING.md](CONTRIBUTING.md).

## Credits

Thank you to **Matthew Tronca** and **FCMT** for their help with cratefreak.

## License

cratefreak is free software under the [GNU General Public License](LICENSE), version 3 or later. It uses
[mutagen](https://mutagen.readthedocs.io) (GPL 2 or later) to read and write tags. The licenses of all the
libraries included are in Settings → About. The cratefreak name and logo are not covered by the license.

cratefreak is not affiliated with, sponsored or endorsed by Apple, Beatport, Deezer, Traxsource, Bandcamp, Juno Download, MusicBrainz, AcoustID, Native Instruments, Serato or AlphaTheta. Their names belong to their respective owners and are used only to indicate compatibility or the source of data. Apple Music and Mac are trademarks of Apple Inc.

Data and images come from third-party services and remain the property of their respective owners. cratefreak does not host them and does not guarantee their accuracy. You are responsible for complying with each service's terms and with the rights in your files.
