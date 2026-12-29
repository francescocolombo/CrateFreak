import io, subprocess
from pathlib import Path
import pytest
from PIL import Image
from mutagen.id3 import ID3, APIC, TIT2, TPE1, TPUB, COMM, TCON, TBPM, TIT1, WXXX, PRIV, GEOB, TXXX, PictureType
from mutagen.aiff import AIFF
from mutagen.wave import WAVE
from mutagen.flac import FLAC, Picture


def png(size=(1400, 1400), color=(255, 0, 0, 255)):
    buf = io.BytesIO(); Image.new("RGBA", size, color).save(buf, "PNG"); return buf.getvalue()


def jpg(size=(600, 600), color=(0, 255, 0)):
    buf = io.BytesIO(); Image.new("RGB", size, color).save(buf, "JPEG"); return buf.getvalue()


def silent(path: Path):
    args = {".mp3": ["-b:a", "128k", "-id3v2_version", "0", "-write_id3v1", "0"],
            ".flac": [], ".wav": [], ".aiff": []}[path.suffix]
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=440:d=2",
                    *args, "-map_metadata", "-1", str(path)], check=True)


def dirty_id3(id3: ID3):
    id3.add(TIT2(encoding=3, text=["Song  (Original Mix) [www.promo-site.ru]"]))
    id3.add(TPE1(encoding=3, text=["Artìst", "Other"]))
    id3.add(TPUB(encoding=3, text=["Defected "]))
    id3.add(TCON(encoding=3, text=["(17)"]))
    id3.add(TBPM(encoding=3, text=["124.00"]))
    id3.add(TIT1(encoding=3, text=["warmup"]))
    id3.add(COMM(encoding=3, lang="eng", desc="", text=["Purchased at Beatport.com"]))
    id3.add(COMM(encoding=3, lang="eng", desc="ID3v1 Comment", text=["junk"]))
    id3.add(COMM(encoding=3, lang="eng", desc="iTunNORM", text=[" 0000 0000"]))
    id3.add(WXXX(encoding=3, desc="", url="http://shop.example.com"))
    id3.add(PRIV(owner="WM/MediaClassPrimaryID", data=b"x"))
    id3.add(GEOB(encoding=0, mime="application/octet-stream", filename="", desc="Serato Markers2", data=b"cues"))
    id3.add(TXXX(encoding=3, desc="INITIALKEY", text=["8A"]))
    id3.add(APIC(encoding=3, mime="image/png", type=PictureType.COVER_FRONT, desc="", data=png()))
    id3.add(APIC(encoding=3, mime="image/jpeg", type=PictureType.COVER_BACK, desc="b", data=jpg((300, 300))))


@pytest.fixture
def make(tmp_path):
    def _make(ext, name="t"):
        p = tmp_path / f"{name}{ext}"
        silent(p)
        if ext == ".mp3":
            id3 = ID3(); dirty_id3(id3); id3.save(p, v2_version=4, v1=2)
        elif ext in (".aiff", ".wav"):
            a = (AIFF if ext == ".aiff" else WAVE)(p); a.add_tags(); dirty_id3(a.tags); a.save(v2_version=4)
        else:
            f = FLAC(p)
            f["TITLE"] = "Song  (Original Mix)"
            f["ARTIST"] = "Artìst"
            f["ORGANIZATION"] = "Defected"
            f["LABEL"] = "Defected Records"
            f["COMMENT"] = "Downloaded from bandcamp.com"
            f["DESCRIPTION"] = "8A - Energy 6"
            f["ENCODER"] = "Lavf"
            f["BPM"] = "124.00"
            f["SERATO_MARKERS_V2"] = "cues"
            for data, t in ((png(), 3), (jpg((300, 300)), 4)):
                pic = Picture(); pic.type = t; pic.mime = "image/png" if t == 3 else "image/jpeg"; pic.data = data
                f.add_picture(pic)
            f.save()
        return p
    return _make


@pytest.fixture(autouse=True)
def english(monkeypatch):
    """Tests read the English texts, whatever the language of the Mac running them."""
    from cratefreak import i18n
    monkeypatch.setenv("CRATEFREAK_LANG", "en")
    i18n.set_language("en")


@pytest.fixture(autouse=True)
def private_settings(monkeypatch, tmp_path_factory):
    """Tests never touch the real settings folder (last folder, logs...)."""
    monkeypatch.setenv("CRATEFREAK_SETTINGS", str(tmp_path_factory.mktemp("settings") / "settings.json"))


@pytest.fixture(autouse=True)
def offline_defaults(monkeypatch):
    """Tests never reach the stores."""
    from cratefreak import sources
    monkeypatch.setattr(sources, "CATALOGS", {"Beatport": lambda s, a, t: (s.get("https://www.beatport.com/search"), [])[1],
                                              **{k: v for k, v in sources.CATALOGS.items() if k not in ("Beatport", "MusicBrainz")},
                                              "MusicBrainz": lambda s, a, t: (s.get("https://musicbrainz.org/ws/2/recording"), [])[1]})
    monkeypatch.setattr(sources, "_paused", {})
