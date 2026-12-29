"""0.5.0: MusicBrainz as 4th source, "Riconosci brano" (AcoustID), CrateFreak name."""
import json
from pathlib import Path

import pytest

from cratefreak import musicbrainz as mb, rules, sources


REC = {"id": "rec-1", "title": "Rain", "length": 412000, "first-release-date": "2006-05-01",
       "isrcs": ["USXX10600001"],
       "artist-credit": [{"name": "Kerri Chandler", "joinphrase": "", "artist": {"id": "art-1", "name": "Kerri Chandler"}}],
       "releases": [{"id": "rel-bootleg", "title": "Bootleg", "status": "Bootleg", "date": "2001"},
                    {"id": "rel-1", "title": "Rain EP", "status": "Official", "date": "2006-05-01"},
                    {"id": "rel-2", "title": "Best Of", "status": "Official", "date": "2012"}]}
RELEASE = {"label-info": [{"catalog-number": "MAW0123", "label": {"name": "MAW Records"}}]}
ARTIST = {"name": "Kerri Chandler", "aliases": [{"name": "Kerri 'Kaoz 6:23' Chandler"}, {"name": "Kerri Chandler"}]}


class Resp:
    def __init__(self, data, status=200):
        self.data, self.status_code, self.ok = data, status, status < 400
        self.content = b"img"

    def json(self):
        return self.data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


class FakeMB:
    def __init__(self):
        self.calls = []

    def get(self, url, headers=None, timeout=None, params=None):
        self.calls.append((url, params, headers))
        if url.endswith("/recording"):
            return Resp({"recordings": [REC]})
        if url.endswith("/recording/rec-1"):
            return Resp(REC)
        if "/release/" in url:
            return Resp(RELEASE)
        if "/artist/" in url:
            return Resp(ARTIST)
        raise AssertionError(url)

    def post(self, url, data=None, headers=None, timeout=None):
        self.calls.append((url, data, headers))
        return Resp({"status": "ok", "results": [{"score": 0.93, "recordings": [{"id": "rec-1"}]}]})


@pytest.fixture(autouse=True)
def no_wait(monkeypatch):
    monkeypatch.setattr(mb, "_wait", lambda *a, **k: None)


def test_meta_original_official_release_with_label():
    s = FakeMB()
    c = mb.meta(s, "Kerri Chandler", "Rain (Original Mix)")[0]
    assert (c.source, c.album, c.year, c.isrc, c.label, c.catalog) == \
        ("MusicBrainz", "Rain EP", "2006", "USXX10600001", "MAW Records", "MAW0123")
    assert c.cover.endswith("/release/rel-1/front-1200")
    # the app names itself, without any personal e-mail
    ua = s.calls[0][2]["User-Agent"]
    assert ua.startswith("CrateFreak/") and "@" not in ua
    q = s.calls[0][1]["query"]
    assert 'recording:"Rain"' in q and 'artist:"Kerri Chandler"' in q


def test_musicbrainz_fills_what_the_others_miss(monkeypatch):
    deezer = sources.Candidate("Deezer", "Kerri Chandler", "Rain", label="", isrc="", year="2006")
    monkeypatch.setattr(sources, "META_CHAIN", [
        ("Beatport", lambda s, a, t: []), ("Apple Music", lambda s, a, t: []),
        ("Deezer", lambda s, a, t: [deezer]), ("MusicBrainz", lambda s, a, t: mb.meta(s, a, t))])
    m, errs = sources.find_meta("Kerri Chandler", "Rain", session=FakeMB())
    assert m["source"] == "Deezer"
    assert m["fields"]["catalog"] == "MAW0123" and m["field_src"]["catalog"] == "MusicBrainz"
    assert m["mb_artists"] == [{"id": "art-1", "name": "Kerri Chandler"}]


def test_musicbrainz_is_last_in_both_chains():
    from cratefreak import sources as real
    assert [n for n, _ in real.META_CHAIN] == ["Beatport", "Apple Music", "Deezer", "MusicBrainz"]


def test_identify_by_sound(monkeypatch, tmp_path):
    monkeypatch.setattr(mb, "fingerprint", lambda p: (412.0, "AQAAfp"))
    s = FakeMB()
    with pytest.raises(mb.NoKey):
        mb.identify(s, tmp_path / "x.mp3", "")
    c = mb.identify(s, tmp_path / "x.mp3", "KEY123")
    assert (c.artist, c.title, c.label, c.score) == ("Kerri Chandler", "Rain", "MAW Records", 0.93)
    post = next(x for x in s.calls if "acoustid" in x[0])
    assert post[1]["client"] == "KEY123" and post[1]["duration"] == 412


def test_recognized_track_beats_the_file_name_guess(make, tmp_path):
    from cratefreak import formats
    p = make(".mp3", name="kerri chandler - rain")
    st = formats.read(p)
    st.fields["artist"] = st.fields["title"] = ""
    st.raw_values = {}
    plan = rules.build_plan(st)
    assert plan.target["title"]                       # guessed from "kerri chandler - rain"
    c = mb.recording(FakeMB(), "rec-1")
    m = sources.meta_of(c)
    m["recognized"] = True
    m["field_src"] = {k: "AcoustID" for k in ("artist", "title", *m["fields"])}
    plan = rules.build_plan(st, store=m)
    assert plan.target["artist"] == "Kerri Chandler" and plan.target["title"] == "Rain"
    act = {c.what: c.action for c in plan.changes}
    assert act.get("Artist") == "From AcoustID"
    assert not plan.target["store_id"]               # the store ID is not written any more


def test_aliases_go_to_the_suggestions(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATEFREAK_SETTINGS", str(tmp_path / "s.json"))
    from cratefreak import app
    v = app.Vocabulary(tmp_path / "vocabulary.json")
    name, aliases = mb.artist_names(FakeMB(), "art-1")
    v.learn_names("art-1", name, aliases)
    again = app.Vocabulary(tmp_path / "vocabulary.json")
    assert again.aliases == {"Kerri 'Kaoz 6:23' Chandler": "Kerri Chandler"}
    assert "art-1" in again.known_ids() and "Kerri Chandler" in again.data["artist"]


def test_old_crate_freak_folders_move_to_the_new_name(tmp_path, monkeypatch):
    monkeypatch.delenv("CRATEFREAK_SETTINGS", raising=False)
    from cratefreak import app, core
    old = tmp_path / "Library" / "Application Support" / "Crate Freak"
    old.mkdir(parents=True)
    (old / "settings.json").write_text('{"name_pattern": "{titolo}"}')
    bk = tmp_path / "Music" / "Crate Freak Backup" / "2026-12-15"
    bk.mkdir(parents=True)
    (bk / "a.mp3").write_bytes(b"x")
    (old / "last-apply.json").write_text(json.dumps({"items": [{"backup": str(bk / "a.mp3")}]}))
    app.migrate_old_names(home=tmp_path)
    new = tmp_path / "Library" / "Application Support" / "CrateFreak"
    assert (new / "settings.json").is_file() and not old.exists()
    nb = tmp_path / "Music" / core.BACKUP_DIRNAME
    assert core.BACKUP_DIRNAME == "CrateFreak Backup" and (nb / "2026-12-15" / "a.mp3").is_file()
    assert json.loads((new / "last-apply.json").read_text())["items"][0]["backup"] == str(nb / "2026-12-15" / "a.mp3")
    # running again changes nothing
    app.migrate_old_names(home=tmp_path)
    assert (new / "settings.json").is_file()
