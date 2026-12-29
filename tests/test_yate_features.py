"""0.3.0: store data, key notation, file name -> tags, undo last Applica, audio for the player."""
import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

import pytest
from mutagen.id3 import ID3, TKEY, TXXX

from cratefreak import core, formats, keys, rules, sources


# ------------------------------------------------------------------ key notation

@pytest.mark.parametrize("raw,camelot,openkey,musical", [
    ("Am", "8A", "1m", "Am"), ("A Minor", "8A", "1m", "Am"), ("8A", "8A", "1m", "Am"),
    ("1m", "8A", "1m", "Am"), ("08A", "8A", "1m", "Am"), ("Eb Minor", "2A", "7m", "Ebm"),
    ("F#", "2B", "7d", "F#"), ("bm", "10A", "3m", "Bm"), ("Db Major", "3B", "8d", "Db"),
    ("G♯ minor", "1A", "6m", "G#m"), ("12B", "12B", "5d", "E"), ("C", "8B", "1d", "C"),
])
def test_key_conversion(raw, camelot, openkey, musical):
    assert keys.convert(raw, "camelot") == camelot
    assert keys.convert(raw, "openkey") == openkey
    assert keys.convert(raw, "musical") == musical


@pytest.mark.parametrize("raw", ["", "o", "off", "Energy 6", "13A"])
def test_not_a_key_is_left_alone(raw):
    assert keys.convert(raw, "camelot") == raw


def _mp3(make, tmp_path, name="t", **frames):
    p = make(".mp3", name)
    id3 = ID3(p)
    for f in frames.values():
        id3.add(f)
    id3.save(p, v2_version=4)
    return p


def test_key_converted_in_plan_mik_field_untouched(make, tmp_path):
    p = _mp3(make, tmp_path, key=TKEY(encoding=3, text=["A Minor"]))
    [plan] = core.propose(core.scan(tmp_path))
    ch = next(c for c in plan.changes if c.key == "field:key")
    assert (ch.before, ch.after, ch.action) == ("A Minor", "8A", "Convert to Camelot")
    core.apply(plan, None)
    id3 = ID3(p)
    assert id3.getall("TKEY")[0].text == ["8A"]
    assert id3.getall("TXXX:INITIALKEY")[0].text == ["8A"]          # Mixed In Key: as it was
    # Open Key chosen in Impostazioni, nothing else
    [plan] = core.propose(core.scan(tmp_path), options={"key_notation": "openkey"})
    assert next(c for c in plan.changes if c.key == "field:key").after == "1m"
    [plan] = core.propose(core.scan(tmp_path), options={"key_notation": "none"})
    assert not any(c.key == "field:key" for c in plan.changes)


# ------------------------------------------------------------------ new fields

@pytest.mark.parametrize("ext", [".mp3", ".aiff", ".flac"])
def test_catalog_isrc_store_id_roundtrip(make, tmp_path, ext):
    p = make(ext)
    formats.write(p, {"catalog": "DFTD123", "isrc": "GBABC1234567", "store_id": "beatport:42"}, [],
                  None, "keep", touch={"catalog", "isrc", "store_id"})
    st = formats.read(p)
    assert st.fields["catalog"] == "DFTD123" and st.fields["isrc"] == "GBABC1234567"
    assert st.fields["store_id"] == "beatport:42"
    assert not any("CATALOG" in x.key.upper() or "STORE" in x.key.upper() for x in st.extras)


def test_catalog_alias_is_merged(make, tmp_path):
    p = _mp3(make, tmp_path, cat=TXXX(encoding=3, desc="CATALOG #", text=["ABC001"]))
    st = formats.read(p)
    assert st.fields["catalog"] == "ABC001" and "catalog" in st.misplaced
    [plan] = core.propose(core.scan(tmp_path))
    core.apply(plan, None)
    descs = [f.desc for f in ID3(p).getall("TXXX")]
    assert "CATALOGNUMBER" in descs and "CATALOG #" not in descs


# ------------------------------------------------------------------ store data

STORE = {"source": "Beatport", "id": "123", "artist": "Artìst", "title": "Song", "mix": "Extended Mix",
         "fields": {"label": "Other Label", "bpm": "125", "key": "A Minor", "catalog": "DFTD123",
                    "isrc": "GB-ABC-12-34567", "genre": "House", "year": "2021", "remixer": ""}}


def test_store_data_only_fills_empty_fields(make, tmp_path):
    p = make(".mp3")
    [e] = core.scan(tmp_path)
    [plan] = core.propose([e], store={str(p): STORE})
    t = plan.target
    assert t["label"] == "Defected"            # already there: not overwritten
    assert t["bpm"] == "124"                   # cleaned value from the file wins
    assert t["key"] == "8A"                    # empty: from Beatport, in Camelot
    assert t["catalog"] == "DFTD123" and t["isrc"] == "GBABC1234567" and t["year"] == "2021"
    assert not t["store_id"]                   # the store ID is not written any more
    acts = {c.key: c.action for c in plan.changes}
    assert acts["field:key"] == "From Beatport" and "field:store_id" not in acts
    # the title already has a mix in brackets: left alone
    assert t["title"] == "Song (Original Mix)"


def test_mix_added_to_title_and_rules_switch_off(make, tmp_path):
    p = make(".flac")
    formats.write(p, {"title": "Song"}, [], None, "keep", touch={"title"})
    [plan] = core.propose(core.scan(tmp_path), store={str(p): STORE})
    assert plan.target["title"] == "Song (Extended Mix)"
    assert not plan.target["store_id"]                 # the store ID is not written any more
    off = {"rules": {**rules.RULE_DEFAULTS, "mix_in_title": False}}
    [plan] = core.propose(core.scan(tmp_path), store={str(p): STORE}, options=off)
    assert plan.target["title"] == "Song" and not plan.target["store_id"]
    old = {"rules": {**rules.RULE_DEFAULTS, "store_meta": False}}     # old switch, gone: data always used
    [plan] = core.propose(core.scan(tmp_path), store={str(p): STORE}, options=old)
    assert plan.target["catalog"]


def _cand(**kw):
    base = dict(source="Beatport", artist="Dennis Ferrer", title="Hey Hey", mix="Original Mix",
                bpm="124", key="F Minor", label="Objektivity", track_id="1", duration=400)
    base.update(kw)
    return sources.Candidate(**base)


def _chain(monkeypatch, beatport=None, apple=None, deezer=None):
    monkeypatch.setattr(sources, "META_CHAIN", [
        ("Beatport", beatport or (lambda s, a, t: [])),
        ("Apple Music", apple or (lambda s, a, t: [])),
        ("Deezer", deezer or (lambda s, a, t: []))])


def test_find_meta_prefers_same_mix_duration_and_saved_id(monkeypatch):
    cands = [_cand(track_id="1", mix="Original Mix", duration=300),
             _cand(track_id="2", mix="Extended Mix", duration=402),
             _cand(track_id="3", artist="Someone Else", title="Other")]
    _chain(monkeypatch, beatport=lambda s, a, t: [*cands])
    m, _ = sources.find_meta("Dennis Ferrer", "Hey Hey (Extended Mix)", 401)
    assert m["id"] == "2"
    m, _ = sources.find_meta("Dennis Ferrer", "Hey Hey", 300)
    assert m["id"] == "1"
    m, _ = sources.find_meta("Dennis Ferrer", "Hey Hey", 300, "beatport:3")   # saved id wins
    assert m["id"] == "3"
    m, _ = sources.find_meta("Unknown", "Nothing like it", 300)
    assert m is None


def test_find_meta_beatport_first_then_apple_then_deezer_fill_gaps(monkeypatch):
    import requests

    def refuse(s, a, t):
        r = requests.Response(); r.status_code = 403
        raise requests.HTTPError(response=r)
    apple = lambda s, a, t: [_cand(source="Apple Music", bpm="", key="", label="", genre="Dance", year="2010",
                                   mix="", track_id="a1")]
    deezer = lambda s, a, t: [_cand(source="Deezer", bpm="", key="", label="Objektivity", isrc="NLA1",
                                    mix="", track_id="d1")]
    # Beatport refuses: Apple Music is the track, Deezer fills label and ISRC
    _chain(monkeypatch, beatport=refuse, apple=apple, deezer=deezer)
    m, errs = sources.find_meta("Dennis Ferrer", "Hey Hey")
    assert m["source"] == "Apple Music" and "Beatport" in errs and sources._paused.get("Beatport")
    assert m["fields"]["genre"] == "Dance" and m["fields"]["label"] == "Objektivity" and m["fields"]["isrc"] == "NLA1"
    assert m["field_src"] == {"genre": "Apple Music", "year": "Apple Music", "album": "Apple Music",
                              "label": "Deezer", "isrc": "Deezer"} or m["field_src"]["label"] == "Deezer"
    # Beatport answers: its values win, the others only fill what is missing
    monkeypatch.setattr(sources, "_paused", {})
    _chain(monkeypatch, beatport=lambda s, a, t: [_cand()], apple=apple, deezer=deezer)
    m, _ = sources.find_meta("Dennis Ferrer", "Hey Hey")
    assert m["source"] == "Beatport" and m["fields"]["bpm"] == "124" and m["fields"]["label"] == "Objektivity"
    assert m["field_src"]["bpm"] == "Beatport" and m["field_src"]["isrc"] == "Deezer"


def test_find_cover_beatport_first(monkeypatch):
    from conftest import jpg
    bp = [sources.Candidate("Beatport", "Artist", "Rain", mix="Original Mix", cover="https://bp/1400.jpg")]
    monkeypatch.setattr(sources, "CATALOGS", {"Beatport": lambda s, a, t: bp,
                                              "Apple Music": lambda s, a, t: 1 / 0, "Deezer": lambda s, a, t: 1 / 0})

    class S:
        def get(self, url, **k):
            class R:
                content = jpg((1400, 1400)); status_code = 200
                def raise_for_status(self): pass
            assert url == "https://bp/1400.jpg"
            return R()
    data, label = sources.find_cover("Artist", "Rain (Original Mix)", S())
    assert label.startswith("Beatport:")


# ------------------------------------------------------------------ file name -> tags

@pytest.mark.parametrize("stem,tpl,exp", [
    ("01-artista-titolo_(extended_mix)", "{traccia}-{artista}-{titolo}",
     {"track": "1", "artist": "Artista", "title": "Titolo (Extended Mix)"}),
    ("03 - Dennis Ferrer - Hey Hey (Original Mix)", "{traccia} - {artista} - {titolo}",
     {"track": "3", "artist": "Dennis Ferrer", "title": "Hey Hey (Original Mix)"}),
    ("Kerri Chandler - Rain [KCD001]", "{artista} - {titolo} [{catalogo}]",
     {"artist": "Kerri Chandler", "title": "Rain", "catalog": "KCD001"}),
    ("A1. Artist - Track", "{ignora}. {artista} - {titolo}", {"artist": "Artist", "title": "Track"}),
    ("Just A Name", "{artista} - {titolo}", None),
])
def test_parse_filename(stem, tpl, exp):
    assert rules.parse_filename(stem, tpl) == exp


def test_bad_template_token():
    with pytest.raises(ValueError):
        rules.parse_filename("a - b", "{nothing} - {title}")


def test_name_tokens_in_english_and_italian():
    """The same pattern in either language, whatever the interface language."""
    fields = {"artist": "Kerri Chandler", "title": "Rain", "track": "3"}
    assert rules.render_name("{artist} - {title}", fields, ".mp3") == "Kerri Chandler - Rain.mp3"
    assert rules.render_name("{traccia} {Artista} - {titolo}", fields, ".mp3") == "03 Kerri Chandler - Rain.mp3"
    assert rules.parse_filename("03 - Kerri Chandler - Rain", "{track} - {artista} - {title}") == fields
    with pytest.raises(ValueError):
        rules.render_name("{skip} {artist}", fields, ".mp3")        # nothing to write for {skip}


def test_empty_tags_completed_from_file_name(tmp_path):
    from conftest import silent
    p = tmp_path / "02 - kerri chandler - rain (dub).mp3"
    silent(p)
    [plan] = core.propose(core.scan(tmp_path))
    assert plan.target["artist"] == "Kerri Chandler" and plan.target["title"] == "Rain (Dub)"
    assert {c.action for c in plan.changes if c.key in ("field:artist", "field:title")} == {"From the file name"}


# ------------------------------------------------------------------ undo last Applica

def test_undo_last_apply(make, tmp_path):
    p = make(".mp3")
    original = p.read_bytes()
    j = core.Journal(tmp_path / "last-apply.json")
    j.begin("b1")
    [plan] = core.propose(core.scan(tmp_path))
    core.apply(plan, tmp_path / "bk", j)
    assert p.read_bytes() != original and j.status()["count"] == 1
    r = j.undo()
    assert r["restored"] == [str(p)] and p.read_bytes() == original
    assert j.status()["count"] == 0


def test_undo_leaves_files_changed_afterwards(make, tmp_path):
    p, q = make(".mp3", "a"), make(".mp3", "b")
    j = core.Journal(tmp_path / "last-apply.json")
    j.begin("b1")
    for plan in core.propose(core.scan(tmp_path)):
        core.apply(plan, tmp_path / "bk", j)
    changed = q.read_bytes() + b"x"
    q.write_bytes(changed)                    # edited by another app after the Applica
    assert j.status() == {"time": j.status()["time"], "count": 1, "changed": 1}
    r = j.undo()
    assert r["restored"] == [str(p)] and q.read_bytes() == changed
    # a new Applica replaces the previous one
    j.begin("b2")
    assert j.status()["count"] == 0


# ------------------------------------------------------------------ audio for the player

def test_audio_served_with_ranges(make, tmp_path, monkeypatch):
    monkeypatch.setenv("CRATEFREAK_SETTINGS", str(tmp_path / "s.json"))
    from cratefreak import app
    p = make(".mp3")
    app.S.scan(str(tmp_path))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        from urllib.parse import quote
        url = f"{base}/api/audio?path={quote(str(p))}"
        req = urllib.request.Request(url, headers={"Range": "bytes=10-19"})
        with urllib.request.urlopen(req) as r:
            assert r.status == 206 and r.read() == p.read_bytes()[10:20]
            assert r.headers["Content-Range"] == f"bytes 10-19/{p.stat().st_size}"
        with urllib.request.urlopen(url) as r:
            assert r.read() == p.read_bytes() and r.headers["Content-Type"] == "audio/mpeg"
        # only files of the open folder
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(f"{base}/api/audio?path={quote('/etc/passwd')}")
        # file name preview endpoint
        body = json.dumps({"paths": [str(p)], "template": "{titolo}"}).encode()
        with urllib.request.urlopen(urllib.request.Request(f"{base}/api/name_preview", body,
                                                           {"Content-Type": "application/json"})) as r:
            assert json.loads(r.read())["matched"] == 1
        # settings: notation, name pattern and rules are saved (0.3.x answered 500 here)
        def post(path, data):
            req = urllib.request.Request(f"{base}{path}", json.dumps(data).encode(),
                                         {"Content-Type": "application/json"})
            with urllib.request.urlopen(req) as r:
                return json.loads(r.read())
        assert post("/api/options", {"key_notation": "openkey", "name_pattern": "{traccia} {artista} - {titolo}",
                                     "rules": {"rename_file": True}})["ok"]
        saved = json.loads((tmp_path / "s.json").read_text())
        assert saved["key_notation"] == "openkey" and saved["name_pattern"].startswith("{traccia}")
        assert post("/api/skip", {"paths": [str(p)], "key": "x", "skip": True})["ok"]
        with pytest.raises(urllib.error.HTTPError):
            post("/api/options", {"name_pattern": "{nope}"})
    finally:
        srv.shutdown()


# ------------------------------------------------------------------ 0.4.0: rename, vocabulary

ON = {"rules": {**rules.RULE_DEFAULTS, "rename_file": True}}


def test_file_renamed_after_tags_and_undo_puts_old_name_back(make, tmp_path):
    p = make(".mp3")
    original = p.read_bytes()
    [plan] = core.propose(core.scan(tmp_path), options=ON)
    ch = next(c for c in plan.changes if c.key == "file:rename")
    assert (ch.before, ch.after, ch.category) == ("t.mp3", "Artìst - Song (Original Mix).mp3", "file")
    j = core.Journal(tmp_path / "j.json"); j.begin("b")
    st = core.apply(plan, tmp_path / "bk", j)
    assert st.path.name == "Artìst - Song (Original Mix).mp3" and not p.exists()
    assert st.fields["title"] == "Song (Original Mix)"
    # already named right: nothing to propose
    assert not any(c.key == "file:rename" for c in core.propose(core.scan(tmp_path), options=ON)[0].changes)
    r = j.undo()
    assert r["restored"] == [str(p)] and p.read_bytes() == original and not st.path.exists()


def test_rename_pattern_collision_and_switches(make, tmp_path):
    p = make(".flac")
    (tmp_path / "Artìst - Song (Original Mix).flac").write_bytes(b"someone else")
    opts = {**ON, "name_pattern": "{artista} - {titolo}"}
    [plan] = [pl for pl in core.propose(core.scan(tmp_path), options=opts) if pl.state.path == p]
    st = core.apply(plan, None)
    assert st.path.name == "Artìst - Song (Original Mix) (2).flac"          # never overwrites
    assert (tmp_path / "Artìst - Song (Original Mix).flac").read_bytes() == b"someone else"
    # left out in "Modifica manualmente", or rule off: no rename
    p2 = make(".mp3", "x")
    [plan] = [pl for pl in core.propose(core.scan(tmp_path), options=ON, skips={str(p2): {"file:rename"}})
              if pl.state.path == p2]
    assert plan.rename_to is None and core.apply(plan, None).path == p2


def test_rename_needs_every_field_and_cleans_bad_characters():
    assert rules.render_name("{artista} - {titolo}", {"artist": "", "title": "x"}, ".mp3") is None
    assert rules.render_name("{traccia} {artista} - {titolo}", {"track": "3/12", "artist": "AC/DC", "title": "T: X"},
                             ".aiff") == "03 AC-DC - T- X.aiff"
    with pytest.raises(ValueError):
        rules.render_name("{nothing}", {}, ".mp3")


def test_vocabulary_suggests_folder_values_first(make, tmp_path, monkeypatch):
    from cratefreak import app
    v = app.Vocabulary(tmp_path / "vocab.json")
    p = make(".mp3")
    plans = core.propose(core.scan(tmp_path))
    v.learn(plans)
    v2 = app.Vocabulary(tmp_path / "vocab.json")           # remembered between folders
    assert "Defected" in v2.data["label"]
    v2.data["genre"]["House"] = 1
    vals = v2.values(plans)
    assert vals["genre"][0] == "Rock" and "House" in vals["genre"]


def test_same_title_cleans_in_steps():
    assert sources.same_title("The Rain (feat. Kerri Chandler)", "Rain")
    assert sources.same_title("Hey-Hey (Original Version)", "hey hey")
    assert not sources.same_title("Rain (Dub)", "Rain (Original Mix)")
    assert not sources.same_title("Rain feat. Kerri (Dub)", "Rain")
    C = lambda a, t: sources.Candidate("Beatport", a, t)
    assert sources.match(C("Artist", "Rain"), "Artist", "Rain (feat. Somebody Famous)") == 1.0


def test_find_meta_isrc_first(monkeypatch):
    asked = []
    hit = _cand(track_id="9", artist="Wrong Spelling", title="Whatever", isrc="NL-A1N-12-34567")
    monkeypatch.setattr(sources, "ISRC_LOOKUP", {"Beatport": lambda s, i: asked.append(i) or [hit]})
    _chain(monkeypatch, beatport=lambda s, a, t: asked.append("search") or [_cand(track_id="1")])
    m, _ = sources.find_meta("Dennis Ferrer", "Hey Hey", isrc="nla1n1234567", only="Beatport")
    assert m["id"] == "9" and m["by_isrc"] and asked == ["NLA1N1234567"]
    # an ISRC the store does not know: the normal search by artist and title
    asked.clear()
    monkeypatch.setattr(sources, "ISRC_LOOKUP", {"Beatport": lambda s, i: asked.append(i) or []})
    m, _ = sources.find_meta("Dennis Ferrer", "Hey Hey", isrc="NLA1N1234567", only="Beatport")
    assert m["id"] == "1" and asked == ["NLA1N1234567", "search"]
    # not an ISRC: not looked up
    asked.clear()
    sources.find_meta("Dennis Ferrer", "Hey Hey", isrc="n/a", only="Beatport")
    assert asked == ["search"]


def test_deezer_isrc_not_found_is_not_a_rate_limit():
    class R:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return {"error": {"type": "DataException", "message": "no data", "code": 800}}
    class S:
        def get(self, *a, **k): return R()
    assert sources._deezer_from_isrc(S(), "NLA1N1234567") == []


def test_beatport_behind_cloudflare_uses_the_hidden_window(monkeypatch):
    import json, requests
    page = {"props": {"pageProps": {"dehydratedState": {"queries": [{"state": {"data": {"data": [
        {"track_id": 7, "track_name": "Hey Hey", "mix_name": "Original Mix", "bpm": 124,
         "artists": [{"artist_name": "Dennis Ferrer"}], "isrc": "USUS11000356"}]}}}]}}}}

    class Refuse:
        def get(self, *a, **k):
            r = requests.Response(); r.status_code = 403; r.headers["server"] = "cloudflare"
            r.headers["cf-mitigated"] = "challenge"; r.url = a[0]
            return r
    fetched = []
    browser = lambda url, site: fetched.append(url) or f'<script id="__NEXT_DATA__">{json.dumps(page)}</script>'
    monkeypatch.setattr(sources, "_blocked", set())
    monkeypatch.setattr(sources, "BROWSER_FETCH", browser)
    # covers looked up on their own never open the hidden window
    import pytest
    with pytest.raises(requests.HTTPError):
        sources.beatport(Refuse(), "Dennis Ferrer Hey Hey")
    assert not fetched
    # "Cerca su Beatport" does, and keeps using it once Cloudflare refused
    out = sources.beatport(Refuse(), "Dennis Ferrer Hey Hey", browser=True)
    assert [c.track_id for c in out] == ["7"] and "q=Dennis+Ferrer+Hey+Hey" in fetched[0]
    assert sources._blocked == {"beatport"}
    sources.beatport(None, "x", browser=True)        # no direct request any more
    assert len(fetched) == 2


def test_find_cover_without_artist_or_title_asks_nobody(monkeypatch):
    monkeypatch.setattr(sources, "CATALOGS", {"Beatport": lambda s, a, t: 1 / 0})
    assert sources.find_cover("", "") is None



def test_beatport_wanting_a_person_stops_the_search(monkeypatch):
    def check(s, a, t):
        raise sources.NeedsUser("beatport")
    _chain(monkeypatch, beatport=check)
    import pytest
    with pytest.raises(sources.NeedsUser):
        sources.find_meta("Dennis Ferrer", "Hey Hey", only="Beatport")
    monkeypatch.setattr(sources, "ISRC_LOOKUP", {"Beatport": check})
    with pytest.raises(sources.NeedsUser):
        sources.find_meta("Dennis Ferrer", "Hey Hey", only="Beatport", isrc="NLA1N1234567")


def test_store_cover_shows_the_store_not_you(make):
    from cratefreak import formats, rules
    from tests.conftest import jpg
    p = make(".mp3")
    st = formats.read(p)
    img = jpg((1000, 1000))
    [c] = [c for c in rules.build_plan(st, new_cover=img, edit_actions={"cover": "From Beatport"}).changes
           if c.key == "cover:new"]
    assert c.action == "From Beatport" and not c.manual
    [c] = [c for c in rules.build_plan(st, new_cover=img).changes if c.key == "cover:new"]
    assert c.manual


# ------------------------------------------------------------------ Altri campi by hand

@pytest.mark.parametrize("ext", [".mp3", ".flac"])
def test_extra_fields_changed_and_emptied_by_hand(make, tmp_path, ext):
    from mutagen.flac import FLAC
    from mutagen.id3 import ID3
    p = make(ext)
    if ext == ".mp3":
        id3 = ID3(p); id3.add(TXXX(encoding=3, desc="MOOD", text=["Dark"])); id3.add(TXXX(encoding=3, desc="ENERGY", text=["7"]))
        id3.save(p, v2_version=4)
        mood, energy = "TXXX:MOOD", "TXXX:ENERGY"
    else:
        f = FLAC(p); f["MOOD"] = "Dark"; f["ENERGY"] = "7"; f.save()
        mood, energy = "MOOD", "ENERGY"
    st = formats.read(p)
    ex = {x.key: x for x in st.extras}
    assert ex[mood].editable and ex[mood].text == "Dark"
    plan = rules.build_plan(st, {f"extra:{mood}": "Uplifting", f"extra:{energy}": ""}, auto_clean=False)
    acts = {c.key: c.action for c in plan.changes}
    assert acts[f"extra:{mood}"] == "Changed by hand" and acts[f"extra:{energy}"] == "Cleared by hand"
    core.apply(plan, None)
    after = {x.key: x for x in formats.read(p).extras}
    assert after[mood].text == "Uplifting" and energy not in after
