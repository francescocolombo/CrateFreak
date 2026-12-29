import pytest
from mutagen.id3 import ID3
from mutagen.flac import FLAC
from cratefreak import core, formats, rules
from conftest import jpg

ID3_EXT = [".mp3", ".aiff", ".wav"]


def audio_bytes(p):
    """Hash of decoded audio: tags must never touch the sound."""
    import hashlib, subprocess
    out = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(p), "-map", "0:a", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    return hashlib.sha1(out).hexdigest()


@pytest.mark.parametrize("ext", ID3_EXT)
def test_id3_family_full_clean(make, tmp_path, ext):
    p = make(ext)
    before_audio = audio_bytes(p)
    [e] = core.scan(tmp_path)
    iss = " | ".join(e.issues)
    assert "ID3v2.4" in iss and "2 covers" in iss and "PNG" in iss and "duplicate Artist" in iss
    [plan] = core.propose([e])
    whats = {c.what for c in plan.changes}
    assert {"Title", "Comment", "Label", "BPM", "Cover", "Tag version"} <= whats
    # nothing written yet
    assert formats.read(p).tag_version == "ID3v2.4"

    st = core.apply(plan, backup_root=tmp_path / "CrateFreak Backup")
    assert st.tag_version == "ID3v2.3" and not st.has_id3v1
    f = st.fields
    assert f["title"] == "Song (Original Mix)"
    assert f["artist"] == "Artìst" and f["label"] == "Defected"
    assert f["genre"] == "Rock"  # ID3v1 genre 17 -> name
    assert f["bpm"] == "124" and f["comment"] == "" and f["grouping"] == "warmup"
    assert len(st.covers) == 1 and st.covers[0].mime == "image/jpeg" and st.covers[0].width == 1000
    id3 = ID3(p) if ext == ".mp3" else formats._audio_id3(p, formats._fmt_of(p)).tags
    keys = set(id3.keys())
    assert any(k.startswith("GEOB") for k in keys), "Serato cue points must survive"
    assert "TXXX:INITIALKEY" in keys
    assert not any(k.startswith(("WXXX", "PRIV")) for k in keys)
    assert id3.getall("GRP1")[0].text == ["warmup"]
    assert [c.desc for c in id3.getall("COMM")] == ["iTunNORM"]
    assert audio_bytes(p) == before_audio
    assert len(list((tmp_path / "CrateFreak Backup").rglob(f"*{ext}"))) == 1
    # second pass: nothing left to do
    assert core.propose(core.scan(tmp_path))[0].empty


def test_mp3_v1_removed(make, tmp_path):
    p = make(".mp3")
    assert formats.read(p).has_id3v1
    core.apply(core.propose(core.scan(tmp_path))[0], None)
    assert not formats.read(p).has_id3v1


def test_flac_aliases_and_pictures(make, tmp_path):
    p = make(".flac")
    before_audio = audio_bytes(p)
    [plan] = core.propose(core.scan(tmp_path))
    st = core.apply(plan, None)
    f = FLAC(p)
    assert "ORGANIZATION" not in f and f["LABEL"] == ["Defected Records"]
    assert "DESCRIPTION" not in f and "ENCODER" not in f
    # junk COMMENT replaced by nothing, DESCRIPTION's MIK value recovered? no: comment junk -> empty
    assert st.fields["comment"] == "8A - Energy 6"  # recovered from DESCRIPTION
    assert f["SERATO_MARKERS_V2"] == ["cues"]
    assert len(f.pictures) == 1 and f.pictures[0].mime == "image/jpeg" and f.pictures[0].type == 3
    assert f["BPM"] == ["124"]
    assert audio_bytes(p) == before_audio
    assert core.propose(core.scan(tmp_path))[0].empty


def test_manual_edit_and_new_cover(make, tmp_path):
    p = make(".mp3")
    [e] = core.scan(tmp_path)
    [plan] = core.propose([e], edits={str(p): {"comment": "8A - peak", "year": "2019"}},
                          covers={str(p): jpg((1400, 1400))})
    st = core.apply(plan, None)
    assert st.fields["comment"] == "8A - peak" and st.fields["year"] == "2019"
    assert st.covers[0].width == 1000 and st.covers[0].mime == "image/jpeg"


def test_stale_file_refused(make, tmp_path):
    p = make(".mp3")
    [plan] = core.propose(core.scan(tmp_path))
    p.write_bytes(p.read_bytes() + b"\0")
    with pytest.raises(core.StaleFile):
        core.apply(plan, None)


def test_harmonize(make, tmp_path):
    a, b, c = make(".mp3", "a"), make(".mp3", "b"), make(".mp3", "c")
    from mutagen.id3 import TPE1
    for p, name in ((a, "DJ Koze"), (b, "DJ Koze"), (c, "Dj  koze")):
        t = ID3(p); t.setall("TPE1", [TPE1(encoding=3, text=[name])]); t.save(p, v2_version=4)
    plans = {pl.state.path.name: pl for pl in core.propose(core.scan(tmp_path))}
    ch = [x for x in plans["c.mp3"].changes if x.what == "Artist"][0]
    assert ch.after == "DJ Koze" and ch.action == "Make spelling consistent"


def test_unreadable_and_appledouble(tmp_path):
    (tmp_path / "._x.mp3").write_bytes(b"junk")
    (tmp_path / "broken.flac").write_bytes(b"junk")
    es = core.scan(tmp_path)
    assert [e.path.name for e in es] == ["broken.flac"] and es[0].issues[0].startswith("unreadable")


@pytest.mark.parametrize("s,exp", [
    ("Purchased at Beatport.com", ""), ("www.traxsource.com", ""), ("8A - Energy 6", "8A - Energy 6"),
    ("Out now on Defected!", ""), ("peak time banger", "peak time banger"),
    ("great bassline - http://x.com/a", "great bassline"),
])
def test_clean_comment(s, exp):
    assert rules.clean_comment(s) == exp


@pytest.mark.parametrize("name,val,exp", [
    ("album", "https://electronicfresh.com", ""),
    ("album", "electronicfresh.com", ""),
    ("album", "Deep Vibes - www.electronicfresh.com", "Deep Vibes"),
    ("label", "Unknown Label", ""),
    ("album", "Unknown Album", ""),
    ("genre", "Deep House", "Deep House"),
    ("year", "0000", ""),
    ("title", "Rain (Original Mix) [www.site.com]", "Rain (Original Mix)"),
])
def test_smart_clean(name, val, exp):
    assert rules.smart_clean(name, val)[0] == exp


def test_album_artist_and_title_rules(make, tmp_path):
    from mutagen.id3 import TPE1, TPE2, TIT2, TALB
    p = make(".mp3")
    t = ID3(p)
    t.setall("TPE1", [TPE1(encoding=3, text=["Kerri Chandler"])])
    t.setall("TPE2", [TPE2(encoding=3, text=["electronicfresh"])])
    t.setall("TIT2", [TIT2(encoding=3, text=["Kerri Chandler - Rain"])])
    t.setall("TALB", [TALB(encoding=3, text=["https://electronicfresh.com"])])
    t.save(p, v2_version=4)
    [plan] = core.propose(core.scan(tmp_path), options={"align_album_artist": True})
    assert plan.target["title"] == "Rain"
    assert plan.target["album"] == ""
    assert plan.target["album_artist"] == "Kerri Chandler"
    [plan] = core.propose(core.scan(tmp_path))          # off by default
    assert plan.target["album_artist"] == "electronicfresh"
    # Various Artists is left alone
    t.setall("TPE2", [TPE2(encoding=3, text=["Various Artists"])]); t.save(p, v2_version=4)
    [plan] = core.propose(core.scan(tmp_path), options={"align_album_artist": True})
    assert plan.target["album_artist"] == "Various Artists"


def test_batch_clear_field(make, tmp_path):
    a, b = make(".mp3", "a"), make(".flac", "b")
    es = core.scan(tmp_path)
    plans = core.propose(es, edits={str(a): {"grouping": ""}, str(b): {"grouping": ""}})
    for pl in plans:
        core.apply(pl, None)
    assert all(not e.state.fields["grouping"] for e in core.scan(tmp_path))


def test_bandcamp_uses_album_art_id(monkeypatch):
    from cratefreak import sources

    class R:
        status_code = 200
        def raise_for_status(self): pass
        def json(self):
            return {"auto": {"results": [{"type": "t", "art_id": 3331746881, "img": "https://f4.bcbits.com/img/3331746881_3.jpg",
                                          "name": "Rain", "band_name": "X", "item_url_path": "https://x.bandcamp.com/track/rain"}]}}

    class S:
        def post(self, *a, **k): return R()

    [c] = sources.bandcamp(S(), "x rain")
    assert c.cover == "https://f4.bcbits.com/img/a3331746881_10.jpg"
    assert c.thumb == "https://f4.bcbits.com/img/a3331746881_3.jpg"


# ------------------------------------------------------------- per-rule settings

def _rules(**off):
    return {"rules": {k: (k not in off) and k != "rename_file" for k in rules.RULE_KEYS}}


def test_rules_off_are_not_proposed_nor_written(make, tmp_path):
    p = make(".mp3")
    st = formats.read(p)
    opts = _rules(id3v23=0, junk_fields=0, cover=0, clean_text=0)   # id3v23 also stops "strip ID3v1"
    plan = rules.build_plan(st, options=opts)
    whats = {c.what for c in plan.changes}
    assert "Tag version" not in whats and "ID3v1" not in whats and "Cover" not in whats
    assert not any(w.startswith("Field") for w in whats)
    assert "Comment" not in whats
    core.apply(plan, None)
    after = formats.read(p)
    assert after.tag_version == "ID3v2.4"            # conversion off: version kept
    assert after.has_id3v1                           # ID3v1 kept
    assert len(after.covers) == 2                    # covers untouched
    assert after.fields["comment"] == "Purchased at Beatport.com"
    keys = {e.key for e in after.extras}
    assert any(k.startswith("WXXX") for k in keys) and any(k.startswith("COMM") for k in keys)


def test_only_listed_fields_are_rewritten(make, tmp_path):
    p = make(".mp3")
    st = formats.read(p)
    plan = rules.build_plan(st, edits={"label": "Defected"}, auto_clean=False)
    assert [c.what for c in plan.changes] == ["Label"]
    assert plan.touch == {"label"}
    core.apply(plan, None)
    after = formats.read(p)
    assert after.fields["label"] == "Defected"
    assert after.raw_values["artist"] == ["Artìst", "Other"]      # duplicates left alone
    assert after.tag_version == "ID3v2.4" and after.has_id3v1     # auto-clean off: nothing else
    assert rules.build_plan(after, auto_clean=False).empty


def test_align_album_artist_switchable(make, tmp_path):
    p = make(".mp3")
    st = formats.read(p)
    on = rules.build_plan(st, options=_rules())
    off = rules.build_plan(st)                          # off by default
    assert on.target["album_artist"] == on.target["artist"]
    assert off.target["album_artist"] == ""


def test_flac_alias_moved_only_with_dedupe(make, tmp_path):
    p = make(".flac")
    st = formats.read(p)
    assert "label" in st.misplaced and "comment" in st.misplaced
    off = rules.build_plan(st, options=_rules(junk_fields=0))        # "Pulisci il tag" also dedupes
    assert "label" not in off.touch
    on = rules.build_plan(st)
    assert "label" in on.touch


def test_settings_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATEFREAK_SETTINGS", str(tmp_path / "s.json"))
    from cratefreak import app
    assert app.load_settings()["rules"]["harmonize"] is True
    app.save_settings(False, {**{k: True for k in rules.RULE_KEYS}, "harmonize": False})
    s = app.load_settings()
    assert s["auto_clean"] is False and s["rules"]["harmonize"] is False and s["rules"]["cover"] is True


def test_left_out_changes_are_not_written(make, tmp_path):
    p = make(".mp3")
    st = formats.read(p)
    plan = rules.build_plan(st, options=_rules(), skips={"id3v23", "id3v1", "field:album_artist", "cover"})
    by_key = {c.key: c for c in plan.changes}
    assert by_key["id3v23"].excluded and by_key["id3v1"].excluded and by_key["cover"].excluded
    assert by_key["field:album_artist"].excluded and plan.target["album_artist"] == ""
    assert all(c.category in rules.CATEGORIES for c in plan.changes)
    core.apply(plan, None)
    after = formats.read(p)
    assert after.tag_version == "ID3v2.4" and after.has_id3v1 and len(after.covers) == 2
    assert after.fields["album_artist"] == ""
    assert after.fields["title"] == "Song (Original Mix)"        # the rest is applied


def test_missing_cover_is_a_pending_fix(make, tmp_path):
    p = make(".mp3")
    st = formats.read(p)
    core.apply(rules.build_plan(st), None)
    from mutagen.id3 import ID3
    id3 = ID3(p); id3.delall("APIC"); id3.save(p, v2_version=3)
    plan = rules.build_plan(formats.read(p))
    assert [c.action for c in plan.todo] == ["Find a cover"] and plan.empty
    assert plan.categories == ["Cover"]
    assert not rules.build_plan(formats.read(p), skips={"cover:missing"}).todo


# ------------------------------------------------------------- automatic covers

def test_match_needs_artist_and_title():
    from cratefreak import sources
    C = lambda a, t: sources.Candidate("Apple Music", a, t)
    assert sources.match(C("Artist", "Rain (Original Mix)"), "Artist", "Rain") == 1.0
    assert sources.match(C("Artist feat. B", "Rain"), "Artist", "Rain (Extended Mix)") == 1.0
    assert sources.match(C("Artist", "Rain (Dub)"), "Artist", "Rain (Original Mix)") < sources.MATCH_MIN
    assert sources.match(C("Someone Else", "Rain"), "Artist", "Rain") < sources.MATCH_MIN


class _Resp:
    def __init__(self, data=None, content=b"", status=200):
        self.data, self.content, self.status_code = data, content, status
    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.HTTPError(response=self)
    def json(self):
        return self.data


def _fake_session(apple=None, deezer=None, image=None, apple_status=200):
    class S:
        calls = []
        def get(self, url, params=None, **k):
            self.calls.append(url)
            if "itunes" in url:
                return _Resp({"results": apple or []}, status=apple_status)
            if "deezer" in url:
                return _Resp({"data": deezer or []})
            return _Resp(content=image or jpg((1000, 1000)))
    return S()


def test_find_cover_apple_first_then_deezer(monkeypatch):
    from cratefreak import sources
    monkeypatch.setattr(sources, "_paused", {})
    hit = [{"artistName": "Artist", "trackName": "Rain", "artworkUrl100": "https://a/100x100bb.jpg"}]
    s = _fake_session(apple=hit)
    data, label = sources.find_cover("Artist", "Rain (Original Mix)", s)
    assert label == "Apple Music: Artist – Rain" and "https://a/1000x1000bb.jpg" in s.calls
    # nothing on Apple Music: Deezer
    dz = [{"title": "Rain", "artist": {"name": "Artist"}, "album": {"title": "Rain EP", "cover_xl": "https://d/xl.jpg"}}]
    data, label = sources.find_cover("Artist", "Rain", _fake_session(deezer=dz))
    assert label == "Deezer: Artist – Rain"
    # a different song is never proposed, nor a cover that is too small
    assert sources.find_cover("Artist", "Snow", _fake_session(apple=hit, deezer=dz)) is None
    assert sources.find_cover("Artist", "Rain", _fake_session(apple=hit, image=jpg((300, 300)))) is None


def test_find_cover_rate_limit_and_offline(monkeypatch):
    from cratefreak import sources
    monkeypatch.setattr(sources, "_paused", {})
    dz = [{"title": "Rain", "artist": {"name": "Artist"}, "album": {"cover_xl": "https://d/xl.jpg"}}]
    # Apple Music says "too many requests": it rests, Deezer answers
    assert sources.find_cover("Artist", "Rain", _fake_session(deezer=dz, apple_status=429))[1].startswith("Deezer")
    assert sources._paused.get("cover Apple Music")   # its own pause, apart from Cerca su
    s = _fake_session(deezer=dz)
    sources.find_cover("Artist", "Rain", s)
    assert not any("itunes" in u for u in s.calls)
    # offline: nobody could be asked
    monkeypatch.setattr(sources, "_paused", {})

    class Off:
        def get(self, *a, **k):
            import requests
            raise requests.ConnectionError("offline")
    with pytest.raises(sources.Unavailable) as e:
        sources.find_cover("Artist", "Rain", Off())
    assert e.value.wait == 0


def test_found_cover_is_proposed_and_can_be_left_out(make, tmp_path):
    p = make(".mp3")
    core.apply(rules.build_plan(formats.read(p)), None)
    from mutagen.id3 import ID3
    id3 = ID3(p); id3.delall("APIC"); id3.save(p, v2_version=3)
    found = (rules.normalize_cover(jpg((1000, 1000))), "Deezer: Artist – Song")
    plan = rules.build_plan(formats.read(p), found_cover=found)
    [c] = plan.active
    assert c.key == "cover:found" and c.action == "Add cover" and "Deezer" in c.after
    assert plan.categories == ["Cover"]
    core.apply(plan, None)
    assert len(formats.read(p).covers) == 1
    # left out in "Modifica manualmente": nothing to write, the cover is still to fix
    id3 = ID3(p); id3.delall("APIC"); id3.save(p, v2_version=3)
    plan = rules.build_plan(formats.read(p), found_cover=found, skips={"cover:found"})
    assert plan.empty and plan.cover_action == "keep"


def test_found_cover_not_proposed_again_once_written(make, tmp_path):
    p = make(".mp3")
    core.apply(rules.build_plan(formats.read(p)), None)
    from mutagen.id3 import ID3
    id3 = ID3(p); id3.delall("APIC"); id3.save(p, v2_version=3)
    found = (rules.normalize_cover(jpg((1000, 1000))), "Apple Music: Artist – Song")
    core.apply(rules.build_plan(formats.read(p), found_cover=found), None)
    plan = rules.build_plan(formats.read(p), found_cover=found)     # still remembered by the app
    assert plan.empty and not plan.todo


def test_old_settings_are_migrated(tmp_path, monkeypatch):
    import json
    from cratefreak import app
    f = tmp_path / "settings.json"
    f.write_text(json.dumps({"auto_clean": True, "rules": {k: True for k in rules.RULE_KEYS}}))
    monkeypatch.setenv("CRATEFREAK_SETTINGS", str(f))
    st = app.load_settings()
    assert st["rules"]["align_album_artist"] is False and st["rules"]["cover"] is True
    app.save_settings(True, {**st["rules"], "align_album_artist": True})
    assert app.load_settings()["rules"]["align_album_artist"] is True     # his choice now sticks


def _settings_at(tmp_path, monkeypatch, name="settings.json"):
    monkeypatch.setenv("CRATEFREAK_SETTINGS", str(tmp_path / name))
    from cratefreak import app
    return app


def test_renaming_is_off_on_a_new_install(tmp_path, monkeypatch):
    app = _settings_at(tmp_path, monkeypatch)
    assert app.load_settings()["rules"]["rename_file"] is False


@pytest.mark.parametrize("trace", ["seen-version.txt", "last-folder.json", "vocabulary.json", "last-apply.json"])
def test_an_update_keeps_renaming_on_when_no_setting_was_ever_changed(tmp_path, monkeypatch, trace):
    app = _settings_at(tmp_path, monkeypatch)
    (tmp_path / trace).write_text("{}")
    assert app.load_settings()["rules"]["rename_file"] is True


@pytest.mark.parametrize("saved, want", [({"rename_file": False}, False), ({"rename_file": True}, True), ({"cover": True}, True)])
def test_an_update_keeps_the_saved_choice_on_renaming(tmp_path, monkeypatch, saved, want):
    import json
    app = _settings_at(tmp_path, monkeypatch)
    (tmp_path / "settings.json").write_text(json.dumps({"version": 2, "rules": saved}))
    assert app.load_settings()["rules"]["rename_file"] is want


def test_a_new_install_stays_off_at_the_next_start(tmp_path, monkeypatch):
    app = _settings_at(tmp_path, monkeypatch)
    app.save_settings(True, app.load_settings()["rules"])       # what main() does at the first start
    (tmp_path / "seen-version.txt").write_text("0.6.6")
    (tmp_path / "vocabulary.json").write_text("{}")
    assert app.load_settings()["rules"]["rename_file"] is False


@pytest.mark.parametrize("a,b", [("DJ Koze", "dj  koze"), ("Âme", "Ame"), ("Simon & Garfunkel", "Simon and Garfunkel"),
                                 ("КИНО", "Кино"), ("Jay-Z", "Jay Z"), ("DJ Кино", "dj кино")])
def test_name_key_same_name(a, b):
    assert rules.name_key(a) == rules.name_key(b)


@pytest.mark.parametrize("a,b", [("Кино", "Звери"), ("DJ Кино", "DJ Звери"), ("日本", "東京"), ("バス", "ハス"),
                                 ("की", "का"), ("!!!", "???"), ("Май", "Маи")])
def test_name_key_different_names(a, b):
    assert rules.name_key(a) != rules.name_key(b)


def test_harmonize_keeps_names_in_other_alphabets_apart(make, tmp_path):
    from mutagen.id3 import TPE1
    for i, name in enumerate(("Кино", "Кино", "Звери", "КИНО")):
        p = make(".mp3", f"t{i}")
        t = ID3(p); t.setall("TPE1", [TPE1(encoding=3, text=[name])]); t.save(p, v2_version=4)
    plans = core.propose(core.scan(tmp_path))
    assert [pl.target["artist"] for pl in plans] == ["Кино", "Кино", "Звери", "Кино"]
