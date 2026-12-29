from cratefreak import dupes, freaky


def acts(text):
    return [(a["op"], a["field"], a["value"]) for a in freaky.parse(text)["actions"]]


def test_clear_several_fields_for_all_tracks():
    r = freaky.parse("togli l'anno e i bpm a tutte le tracce")
    assert r["all"] is True
    assert acts("togli l'anno e i bpm a tutte le tracce") == [("clear", "year", ""), ("clear", "bpm", "")]


def test_selected_tracks_are_not_all():
    assert freaky.parse("togli i bpm a tutte le tracce selezionate")["all"] is False
    assert freaky.parse("svuota il commento")["all"] is False


def test_set_values():
    assert acts("imposta l'anno a 2024 e l'etichetta Drumcode") == [("set", "year", "2024"), ("set", "label", "Drumcode")]
    assert acts("metti Tech House come genere") == [("set", "genre", "Tech House")]
    assert acts("metti genere Drum e Bass") == [("set", "genre", "Drum e Bass")]
    assert acts('scrivi nel commento "Set estate, 2025"') == [("set", "comment", "Set estate, 2025")]
    assert acts("cambia la label in Afterlife poi togli il catalogo") == [("set", "label", "Afterlife"), ("clear", "catalog", "")]


def test_not_understood():
    for t in ["", "ciao come va", "svuota"]:
        try:
            freaky.parse(t)
        except freaky.NotUnderstood:
            continue
        raise AssertionError(t)


def test_summary():
    s = freaky.summary([{"op": "clear", "field": "year", "value": ""}, {"op": "clear", "field": "bpm", "value": ""}], 3)
    assert s == "Clear Year and BPM on 3 tracks."


def test_duplicates_same_track_close_lengths():
    items = [
        ("a.mp3", "Artist feat. X", "Song (Original Mix)", 300.0),
        ("b.aiff", "artist", "Song", 301.5),
        ("c.mp3", "Artist", "Song (Extended Mix)", 360.0),   # another mix: not a duplicate
        ("d.mp3", "Àrtist", "Song", 200.0),                  # same name, other length
        ("e.mp3", "", "", 100.0),
    ]
    assert dupes.groups(items) == [["a.mp3", "b.aiff"]]


def test_free_phrasing():
    assert acts("puoi togliere l'anno?") == [("clear", "year", "")]
    assert acts("senza anno") == [("clear", "year", "")]
    assert acts("bpm vuoto") == [("clear", "bpm", "")]
    assert acts("anno 2024") == [("set", "year", "2024")]
    assert acts("genere: Techno") == [("set", "genre", "Techno")]
    assert acts("togli l'etichtta") == [("clear", "label", "")]
    assert acts("scrivi 2023 nell'anno") == [("set", "year", "2023")]


def test_remove_cover():
    r = freaky.understand("togli la copertina a tutte le tracce")
    assert r["all"] and [(a["op"], a["field"]) for a in r["actions"]] == [("clear", "cover")]
    assert freaky.summary(r["actions"], 4) == "Remove the cover on 4 tracks."
    try:
        freaky.understand("metti la copertina nuova")
        raise AssertionError
    except freaky.NotUnderstood as e:
        assert str(e) == "cover"


def test_scope_anywhere():
    r = freaky.parse('aggiungi a tutte le tracce come artista "matteo tronca"')
    assert r["all"] and acts('aggiungi a tutte le tracce come artista "matteo tronca"') == [("set", "artist", "matteo tronca")]
    assert acts("a tutte le tracce metti artista Matteo Tronca") == [("set", "artist", "Matteo Tronca")]
    assert acts("metti genere Techno sui brani selezionati e togli l'anno") == [("set", "genre", "Techno"), ("clear", "year", "")]


# ---------------------------------------------------------------- one metadata source
def test_beatport_page_meta_all_fields():
    import json
    from pathlib import Path
    from cratefreak import sources
    t = json.loads((Path(__file__).parent / "data" / "beatport_track.json").read_text())
    html = '<script id="__NEXT_DATA__" type="application/json">' + json.dumps({"props": {"pageProps": {"track": t}}}) + "</script>"
    m = sources.beatport_page_meta(html, "https://www.beatport.com/track/its-a-crate-thing/1000001")
    assert (m["artist"], m["title"], m["mix"]) == ("Nora Vale", "It's a Crate Thing", "Original Mix")
    assert m["fields"] == {"album": "It's A Crate Thing / The Sleeve", "remixer": "", "label": "Harbour & Wax",
                           "genre": "House", "year": "2026", "bpm": "126", "key": "C Major",
                           "catalog": "HW001", "isrc": "XXXXX2600001"}
    assert m["cover"].endswith("/1400x1400/00000000-0000-0000-0000-000000000001.jpg")


def test_find_meta_only_one_source(monkeypatch):
    from cratefreak import sources
    asked = []
    monkeypatch.setattr(sources, "META_CHAIN", [(n, lambda s, a, t, n=n: asked.append(n) or []) for n in
                                                ("Beatport", "Apple Music", "Deezer", "MusicBrainz")])
    sources.find_meta("A", "B", only="Deezer")
    assert asked == ["Deezer"]


def test_apply_many_same_names_get_their_own_backup(tmp_path, make):
    import shutil
    from cratefreak import core
    src = make(".mp3", name="sample")
    for i in range(6):
        d = tmp_path / "music" / f"cd{i}"
        d.mkdir(parents=True)
        shutil.copy(src, d / "01 Intro.mp3")
    plans = [p for p in core.propose(core.scan(tmp_path / "music")) if not p.empty]
    bk = tmp_path / "bk"
    out = core.apply_many(plans, bk)
    assert all(st is not None for _, st, _ in out)
    assert len(list(bk.rglob("*.mp3"))) == len(plans) == 6


def test_english_commands():
    r = freaky.understand("remove the year and the bpm from all tracks")
    assert r["all"] and [(a["op"], a["field"]) for a in r["actions"]] == [("clear", "year"), ("clear", "bpm")]
    r = freaky.understand("set genre to Drum and Bass")
    assert [(a["op"], a["field"], a["value"]) for a in r["actions"]] == [("set", "genre", "Drum and Bass")]
    r = freaky.understand("put Tech House as genre and clear the comment")
    assert [(a["op"], a["field"], a["value"]) for a in r["actions"]] == \
        [("set", "genre", "Tech House"), ("clear", "comment", "")]
    r = freaky.understand("change the label to Afterlife on the selected tracks")
    assert not r["all"] and r["actions"] == [{"op": "set", "field": "label", "value": "Afterlife"}]
    assert freaky.understand("remove the cover from every track")["actions"] == [{"op": "clear", "field": "cover", "value": ""}]
