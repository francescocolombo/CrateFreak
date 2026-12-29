"""Build a synthetic DJ library for benchmarks (never point it at real music).

    python tools/bench/make_library.py /tmp/bench/lib 4000 [--unique-covers]

Mixed formats (60% MP3, 15% AIFF, 15% FLAC, 10% WAV), 20 s of audio each, covers like
the stores' (1400 px JPEG ~1 MB, 600 px JPEG, 1000 px PNG), Serato GEOB frames, Traktor
PRIV on half of the ID3 files, and dirty tags on half the tracks. One track in five has the
artist in capitals, so most artists are spelled two ways.
--unique-covers gives every release its own cover bytes (same pixels, a different JPEG
comment), as in a real library: without it the files share 21 covers and every cache hits.

Needs ffmpeg and numpy (dev only: pip install numpy).
"""
from __future__ import annotations

import io
import os
import random
import shutil
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from mutagen.aiff import AIFF
from mutagen.flac import FLAC, Picture
from mutagen.id3 import (APIC, COMM, GEOB, ID3, PRIV, TALB, TBPM, TCON, TDRC, TIT1, TIT2, TKEY,
                         TPE1, TPUB, TXXX, PictureType)
from mutagen.wave import WAVE
from PIL import Image

OUT = Path(sys.argv[1])
N = int(sys.argv[2])
UNIQUE = "--unique-covers" in sys.argv
TEMPLATES = OUT.parent / f"{OUT.name}-templates"
ARTISTS = [f"Artist {i}" for i in range(400)]
LABELS = ["Defected", "Toolroom", "Drumcode", "Hot Creations", "Anjunadeep", "Innervisions"]


def _cover(i: int, size: int, fmt: str) -> bytes:
    rng = np.random.default_rng(i)
    a = np.linspace(0, 255, size).astype(np.uint16)
    img = np.stack([np.add.outer(a, a * (i % 3)) % 256, np.add.outer(a * 2, a) % 256,
                    np.full((size, size), (i * 37) % 256, np.uint16)], -1).astype(np.uint8)
    img = (img + rng.integers(0, 40, img.shape, dtype=np.uint8)).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, fmt, **({"quality": 92} if fmt == "JPEG" else {}))
    return buf.getvalue()


COVERS = ([(_cover(i, 1400, "JPEG"), "image/jpeg") for i in range(12)]
          + [(_cover(i, 600, "JPEG"), "image/jpeg") for i in range(6)]
          + [(_cover(i, 1000, "PNG"), "image/png") for i in range(3)])


def _templates():
    TEMPLATES.mkdir(parents=True, exist_ok=True)
    for ext, args in {".mp3": ["-b:a", "320k", "-id3v2_version", "0", "-write_id3v1", "0"],
                      ".flac": [], ".wav": [], ".aiff": []}.items():
        p = TEMPLATES / f"t{ext}"
        if not p.exists():
            subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=440:d=20",
                            *args, "-map_metadata", "-1", str(p)], check=True)


def make(i: int):
    r = random.Random(i)
    ext = r.choices([".mp3", ".aiff", ".flac", ".wav"], [60, 15, 15, 10])[0]
    sub = OUT / f"Crate {i // 250:02d}"
    sub.mkdir(parents=True, exist_ok=True)
    art, title = r.choice(ARTISTS), f"Track {i}"
    dirty = r.random() < 0.5
    tag_artist = art.upper() if r.random() < 0.2 else art
    p = sub / f"{art} - {title}{' (Original Mix)' if dirty else ''}{ext}"
    shutil.copyfile(TEMPLATES / f"t{ext}", p)
    cov = r.choice(COVERS) if r.random() < 0.9 else None
    if cov and UNIQUE and cov[1] == "image/jpeg":
        tag = f"cover {i}".encode()
        cov = (cov[0][:2] + b"\xff\xfe" + (len(tag) + 2).to_bytes(2, "big") + tag + cov[0][2:], cov[1])
    t = f"{title}  (Original Mix) [www.promo.ru]" if dirty else title
    if ext == ".flac":
        f = FLAC(p)
        f["TITLE"], f["ARTIST"] = t, tag_artist
        f["ORGANIZATION" if dirty else "LABEL"] = r.choice(LABELS)
        f["GENRE"], f["BPM"], f["INITIALKEY"], f["DATE"] = "Tech House", str(r.randint(118, 130)), "8A", "2024"
        if dirty:
            f["COMMENT"] = "Purchased at Beatport.com"
        if cov:
            pic = Picture()
            pic.type, pic.mime, pic.data = 3, cov[1], cov[0]
            f.add_picture(pic)
        f.save()
        return
    id3 = ID3()
    id3.add(TIT2(encoding=3, text=[t]))
    id3.add(TPE1(encoding=3, text=[tag_artist]))
    id3.add(TPUB(encoding=3, text=[r.choice(LABELS)]))
    id3.add(TALB(encoding=3, text=[f"EP {i // 3}"]))
    id3.add(TDRC(encoding=3, text=["2024"]))
    id3.add(TCON(encoding=3, text=["(17)" if dirty else "Tech House"]))
    id3.add(TBPM(encoding=3, text=[f"{r.randint(118, 130)}.00" if dirty else str(r.randint(118, 130))]))
    id3.add(TKEY(encoding=3, text=["8A"]))
    id3.add(TXXX(encoding=3, desc="INITIALKEY", text=["8A"]))
    if dirty:
        id3.add(TIT1(encoding=3, text=["warmup"]))
        id3.add(COMM(encoding=3, lang="eng", desc="", text=["Purchased at Beatport.com"]))
    # DJ software data, sized like the real thing
    for desc, size in (("Serato Overview", 3842), ("Serato Markers2", 800)):
        id3.add(GEOB(encoding=0, mime="application/octet-stream", filename="", desc=desc, data=os.urandom(size)))
    id3.add(GEOB(encoding=0, mime="application/octet-stream", filename="", desc="Serato Analysis", data=b"\x02\x01"))
    if r.random() < 0.5:
        id3.add(PRIV(owner="TRAKTOR4", data=os.urandom(r.randint(20000, 60000))))
    if cov:
        id3.add(APIC(encoding=3, mime=cov[1], type=PictureType.COVER_FRONT, desc="", data=cov[0]))
    if ext == ".mp3":
        id3.save(p, v2_version=r.choice([3, 4]), v1=2 if dirty else 0)
    else:
        a = (AIFF if ext == ".aiff" else WAVE)(p)
        a.add_tags()
        for fr in id3.values():
            a.tags.add(fr)
        a.save(v2_version=4)


if __name__ == "__main__":
    _templates()
    with Pool() as pool:
        pool.map(make, range(N), chunksize=50)
    print(f"{N} tracks in {OUT}")
