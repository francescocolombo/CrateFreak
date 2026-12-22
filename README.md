<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
    <img src="docs/images/logo-light.svg" alt="CrateFreak" width="360">
  </picture>
</p>

<p align="center">
  <strong>Your tracks, tagged once, ready for any DJ software.</strong><br>
  A Mac app for DJs and collectors that cleans up tags and covers directly inside the audio files.
</p>

<p align="center">
  <a href="https://github.com/francescocolombo/crate-freak-releases/releases/latest"><strong>Download the latest version</strong></a>
  · <a href="#install">Install</a>
  · <a href="https://github.com/francescocolombo/crate-freak-releases/releases">What's new</a>
</p>

<p align="center"><strong>English</strong> · <a href="README.it.md">Italiano</a></p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/cratefreak-en-dark.png">
  <img src="docs/images/cratefreak-en-light.png" alt="CrateFreak: the track list on the left with what needs fixing in each track; on the right, one track with its values before and after">
</picture>

## The problem

A DJ rarely plays on the same software forever. You prepare at home with Traktor, a club has a rekordbox setup, a friend's controller runs Serato. The music is the same, but the information about it is not:

- **Every program has its own habits.** Each one decides which tags to read, how to show them and what to keep in its own library. The key can be `8A`, `1m` or `Am`; the grouping can sit in one of two different fields; an old tag left in the file can win over the right one.
- **What you fix in one program can stay there.** If a correction only reaches that program's library, you start again when you change software.
- **Files arrive untidy.** Store links in the comments, `[www.some-site.com]` in the title, the same label spelled three ways, covers that are missing, tiny or enormous.

The result is a collection that looks different depending on where you open it, and tracks you can't find when you need them.

## The idea behind CrateFreak

**The information belongs in the track, not in the software you play it with.**

CrateFreak was made by a DJ who wanted exactly that: a file that already carries the right artist, title, label, genre, year, BPM, key and cover, in the fields and formats DJ programs commonly read. There is no CrateFreak library to maintain and nothing to export. Copy the file to another computer or a USB stick, open it in another program, and its tags travel with it.

It is also for the pleasure of order. If you are the kind of person who can't stand one crooked sleeve in the record bag, a digital crate deserves the same care: one spelling for each artist, one cover for each track, every file name in line. That is the *freak* in CrateFreak.

## Who it is for

- **DJs who use more than one program**, or want to be free to change.
- **Collectors** with years of files from different stores, promos and rips.
- **Anyone preparing a new folder of music** who wants it clean before importing it.

## What it does

| | |
|---|---|
| **Cleans the tags** | Removes promo text, store links, fake values, duplicate fields and leftovers from other programs. MP3, AIFF and WAV tags become ID3v2.3, a widely supported version. |
| **Makes the collection consistent** | The same artist, label or genre written in different ways becomes one. Keys use one notation: Camelot, Open Key or musical. |
| **Fixes the covers** | One JPEG cover per track, 1000 pixels at most. Missing or small covers are looked up on Apple Music and Deezer, or you pick one from Beatport, Traxsource, Bandcamp or Juno Download. |
| **Fills in what is missing** | Label, genre, year, BPM, key, ISRC and more from Beatport, Apple Music or Deezer, depending on what each one offers. Tracks without tags can be read from the file name or recognized by their sound (needs a free AcoustID key). |
| **Renames and organizes** | Files named `Artist - Title`, or with your own pattern; folders by genre, artist, label, year or key. |
| **Finds duplicates** | Shows the same track present more than once, with format, length and size, so you choose which copy to keep. |
| **Understands plain requests** | With *Freaky* you write "remove the year and the bpm" or "set genre to Techno" and the change is prepared for all the selected tracks. |

It works with **MP3, AIFF, WAV and FLAC**, in English and Italian, and is built for folders with thousands of tracks.

## You stay in control

1. **Choose a folder.** CrateFreak reads it and shows what could be better in each track. Nothing is changed.
2. **Check the preview.** Every field shows its value before and after. Edit it, or keep the original.
3. **Press Apply and confirm.** Only what you saw in the preview is written, and only to the tracks you selected.

- **Backup first:** the originals are copied to `~/Music/CrateFreak Backup` before writing (you can turn this off), and ⌘Z brings them back.
- **DJ data is left alone:** cue points, loops and beatgrids that Serato and Traktor save in the file are not touched. Neither is the audio.
- **Your music stays on your Mac:** no account, no upload of your files. Looking up covers and data sends only what identifies the track, such as artist and title, or an audio fingerprint if you use recognition by sound.

## What it does not do

- It does not convert cue points, loops, beatgrids or playlists from one DJ program to another.
- It does not analyze the audio to calculate BPM and key: it takes them from the stores or from what is already in the file.
- It cannot make every program show every field. Some programs ignore some tags, and support for tags in WAV files varies the most: AIFF is a safer choice for uncompressed audio.

## Install

You need a Mac with **Apple silicon** (M1 or later).

1. Download `CrateFreak-mac-arm64.zip` from the [latest release](https://github.com/francescocolombo/crate-freak-releases/releases/latest), open it and move **CrateFreak** to the Applications folder.
2. Open it. macOS shows a warning, because the app is not notarized by Apple yet.
3. Go to **System Settings → Privacy & Security**, scroll down, click **Open Anyway** and confirm. This is needed only the first time ([Apple's guide](https://support.apple.com/en-us/102445)).

After that the app tells you when there is a new version and updates with one click.

<details>
<summary>Intel Macs and old versions</summary>

The last version for Intel Macs is [0.4.3](https://github.com/francescocolombo/crate-freak-releases/releases/tag/v0.4.3) (`CrateFreak-mac-x86_64.zip`). The app was called Music Manager up to 0.1.14: the `MusicManager-mac-arm64.zip` file in each release is the same app under the old name, so that those versions can update.

</details>

## After Apply: reload the tags in your DJ software

DJ programs remember what they read the first time. For tracks already in their library:

| Program | What to do |
|---|---|
| **Traktor** | Select the tracks, right-click → *Reload Metadata from File* |
| **Serato DJ** | *Files* panel → *Re-scan File Info*, or drag only some tracks onto the button |
| **rekordbox** | Right-click the tracks → *Reload Tag* (replaces the information edited in rekordbox with the tags in the file) |
| **Apple Music** | Open *Get Info* on the track, or play it |

> [!IMPORTANT]
> **Are the tracks already in a DJ library?** CrateFreak renames files by default, and a program looks for them under their old name. Turn off *Rename the file* in Settings → File before you press Apply, or relocate the tracks in your DJ software afterwards. New music is best cleaned **before** you import it.

## Questions and feedback

Found a problem or missing something? [Open an issue](https://github.com/francescocolombo/crate-freak-releases/issues) with the app version, the file format and the DJ software you use. English and Italian are both fine.

This repository holds the ready-made app, not the source code.

<sub>CrateFreak is an independent project, not affiliated with or endorsed by the companies mentioned here. Traktor, Serato, rekordbox, Beatport, Apple Music, Deezer and the other names belong to their respective owners.</sub>
