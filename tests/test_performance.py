"""Speed-ups must not change what is proposed or written."""
import io
import os
from pathlib import Path

import pytest
from mutagen.flac import FLAC
from PIL import Image

from cratefreak import core, formats, rules
from conftest import jpg


@pytest.mark.parametrize("size,fmt", [((1400, 1400), "JPEG"), ((1500, 1000), "PNG"), ((3000, 2001), "JPEG"),
                                      ((1001, 999), "JPEG"), ((800, 600), "PNG"), ((4001, 3000), "PNG")])
def test_normalized_size_matches_conversion(size, fmt):
    buf = io.BytesIO()
    Image.new("RGB", size, (200, 10, 10)).save(buf, fmt)
    out = formats.image_info(rules.normalize_cover(buf.getvalue()))
    assert rules.normalized_size(buf.getvalue()) == (out.width, out.height)


def test_cover_converted_on_first_use_only(make, tmp_path):
    p = make(".mp3")                       # 1400 px PNG front + a back cover: needs converting
    plan = rules.build_plan(formats.read(p))
    assert plan.cover_action == "replace" and plan._cover_jpeg is None
    ch = next(c for c in plan.changes if c.key == "cover")
    data = plan.cover_jpeg                 # converted now, with the size the preview showed
    info = formats.image_info(data)
    assert ch.after == f"{info.width}×{info.height} · JPEG" and info.mime == "image/jpeg"
    assert plan.cover_jpeg is data


def test_plan_cache_rebuilds_only_changed_tracks(make, tmp_path, monkeypatch):
    for i in range(3):
        make(".mp3", f"t{i}")
    entries = core.scan(tmp_path)
    cache = core.PlanCache()
    first = core.propose(entries, cache=cache)
    built = []
    real = rules.build_plan
    monkeypatch.setattr(rules, "build_plan", lambda s, *a, **k: built.append(s.path.name) or real(s, *a, **k))

    again = core.propose(entries, cache=cache)
    assert built == [] and all(a is b for a, b in zip(first, again))

    edits = {str(entries[1].path): {"title": "New"}}
    third = core.propose(entries, edits, cache=cache)
    assert built == ["t1.mp3"] and third[1].target["title"] == "New" and third[0] is first[0]

    edits[str(entries[1].path)]["title"] = "Changed in place"    # the app edits these dicts in place
    assert core.propose(entries, edits, cache=cache)[1].target["title"] == "Changed in place"

    built.clear()
    core.propose(entries, edits, options={"rules": {"strip_id3v1": False}}, cache=cache)
    assert len(built) == 3                 # another setting: every plan again


def test_backup_and_store_settings_do_not_rebuild_the_preview(make, tmp_path, monkeypatch):
    make(".mp3")
    entries = core.scan(tmp_path)
    cache = core.PlanCache()
    options = {"rules": dict(rules.RULE_DEFAULTS), "acoustid_key": "", "meta_source": "beatport"}
    first = core.propose(entries, options=options, cache=cache)
    changed = {"rules": {**rules.RULE_DEFAULTS, "backup": False}, "acoustid_key": "8XaBELgH", "meta_source": "deezer"}
    assert core.propose(entries, options=changed, cache=cache)[0] is first[0]
    changed["rules"]["clean_text"] = False
    assert core.propose(entries, options=changed, cache=cache)[0] is not first[0]


def test_plan_cache_same_result_as_without(make, tmp_path):
    for i, ext in enumerate([".mp3", ".flac", ".aiff", ".wav"]):
        make(ext, f"t{i}")
    entries = core.scan(tmp_path)
    covers = {str(entries[0].path): jpg((1200, 1200))}
    cache = core.PlanCache()
    core.propose(entries, cache=cache)
    cached = core.propose(entries, {str(entries[2].path): {"artist": "X"}}, covers, cache=cache)
    plain = core.propose(entries, {str(entries[2].path): {"artist": "X"}}, covers)
    for a, b in zip(cached, plain):
        assert (a.target, a.remove, a.cover_action, a.cover_jpeg, [c.__dict__ for c in a.changes]) == \
               (b.target, b.remove, b.cover_action, b.cover_jpeg, [c.__dict__ for c in b.changes])


@pytest.mark.parametrize("ext", [".mp3", ".aiff", ".wav", ".flac"])
def test_covers_read_again_from_the_file(make, tmp_path, ext):
    from mutagen.flac import FLAC
    from mutagen.id3 import ID3
    p = make(ext)
    st = formats.read(p)
    assert st.covers and all(c._data is None for c in st.covers)    # not kept in memory
    if ext == ".flac":
        embedded = [x.data for x in FLAC(p).pictures]
    else:
        tags = ID3(p) if ext == ".mp3" else (formats._audio_id3(p, st.fmt).tags)
        embedded = [a.data for a in tags.getall("APIC")]
    assert [c.data for c in st.covers] == embedded
    assert st.covers[0].head == embedded[0][:formats.HEAD_BYTES]


def test_changed_file_cover_refused(make, tmp_path):
    p = make(".mp3")
    st = formats.read(p)
    plan = rules.build_plan(st)
    with open(p, "ab") as f:            # another app touched the file after the preview
        f.write(b"\0")
    with pytest.raises(formats.CoverChanged):
        st.covers[0].data
    r = core.apply_many([plan], backup_root=None)
    assert r[0][1] is None and "changed after the preview" in r[0][2]


def _copies(make, tmp_path, n):
    import shutil
    src = make(".mp3", "src")
    for i in range(n):
        shutil.copy(src, tmp_path / f"c{i:02d}.mp3")
    src.unlink()


def test_scan_in_processes_same_as_threads(make, tmp_path, monkeypatch):
    _copies(make, tmp_path, 12)
    (tmp_path / "broken.mp3").write_bytes(b"not audio")
    monkeypatch.setattr(core, "PROCESS_MIN", 10 ** 6)
    threads = core.scan(tmp_path)
    monkeypatch.setattr(core, "PROCESS_MIN", 8)
    procs = core.scan(tmp_path)
    assert [e.path for e in procs] == [e.path for e in threads]
    assert [e.error is None for e in procs] == [e.error is None for e in threads]
    a, b = procs[1].state, threads[1].state
    assert (a.fields, a.extras, a.covers[0].head, a.covers[0].data) == (b.fields, b.extras, b.covers[0].head, b.covers[0].data)


def test_scan_falls_back_to_threads(make, tmp_path, monkeypatch):
    _copies(make, tmp_path, 9)
    monkeypatch.setattr(core, "PROCESS_MIN", 8)
    def broken(*a, **k):
        raise OSError("no processes here")
    monkeypatch.setattr(core, "ProcessPoolExecutor", broken)
    assert len([e for e in core.scan(tmp_path) if e.state]) == 9


def test_state_since_sends_only_changed_tracks(tmp_path, monkeypatch):
    import json, threading, urllib.request
    from cratefreak import app
    from conftest import silent
    monkeypatch.setattr(app, "_settings_file", lambda name="x": tmp_path / "settings" / "settings.json")
    S = app.Session()
    S.find_covers = lambda: None
    (tmp_path / "music").mkdir()
    for n in ("a.mp3", "b.mp3", "c.mp3"):
        silent(tmp_path / "music" / n)
    S.scan(str(tmp_path / "music"))
    monkeypatch.setattr(app, "S", S)
    srv = app.Server(("127.0.0.1", 0), app.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    get = lambda q="": json.load(urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/api/state{q}"))
    try:
        full = get()
        assert not full["partial"] and len(full["tracks"]) == 3
        assert get(f"?since={full['rev']}")["tracks"] == []
        b = str(S.entries[1].path)
        S.edits[b] = {"artist": "Somebody"}
        S.replan()
        part = get(f"?since={full['rev']}")
        assert part["partial"] and [t["path"] for t in part["tracks"]] == [b] and part["count"] == 3
        assert part["tracks"][0]["target"]["artist"] == "Somebody"
        assert get(f"?since={part['rev']}")["tracks"] == []
        assert len(get(f"?since={full['rev']}")["tracks"]) == 1     # an older copy still gets it
    finally:
        srv.shutdown()


def _state(path, **fields):
    return formats.TagState(Path(path), "mp3", {**dict.fromkeys(formats.FIELDS, ""), **fields}, {}, [], [],
                            "ID3v2.3", False, 0.0, 0, 0)


def test_harmonize_proposes_the_most_common_spelling_of_each_group():
    names = ["DJ Koze", "DJ Koze", "Dj koze", "dj-koze", "Âme", "AME", "Solo", ""]
    out = rules.harmonize([_state(f"/{i}.mp3", artist=n) for i, n in enumerate(names)])
    assert {p: v["artist"][0] for p, v in out.items()} == {"/2.mp3": "DJ Koze", "/3.mp3": "DJ Koze", "/4.mp3": "AME"}


def test_harmonize_cleans_each_value_once(monkeypatch):
    # with many names spelled two ways every group used to go over all the tracks again
    calls = []
    real = rules.smart_clean
    monkeypatch.setattr(rules, "smart_clean", lambda *a: calls.append(a) or real(*a))
    states = [_state(f"/{i}.mp3", artist=f"Artist {i % 50}" if i % 3 else f"ARTIST {i % 50}") for i in range(600)]
    assert rules.harmonize(states)
    assert len(calls) <= 100 + len(rules.HARMONIZE_FIELDS)


def test_scan_reads_again_only_what_changed(make, tmp_path, monkeypatch):
    a, b, gone = make(".mp3", "a"), make(".flac", "b"), make(".mp3", "gone")
    first = core.scan(tmp_path)
    st = b.stat()
    f = FLAC(b)
    f["TITLE"] = "Another"
    f.save()
    os.utime(b, ns=(st.st_atime_ns, st.st_mtime_ns))        # some taggers put the old date back
    gone.unlink()
    new = make(".mp3", "new")
    read = []
    real = formats.read
    monkeypatch.setattr(formats, "read", lambda p: read.append(Path(p)) or real(p))
    again = core.scan(tmp_path, known=first)
    assert [e.path for e in again] == [a, b, new]
    assert sorted(read) == [b, new]
    assert again[0] is first[0] and again[1].state.fields["title"] == "Another"


def test_scan_tries_an_unreadable_file_again(tmp_path):
    (tmp_path / "broken.flac").write_bytes(b"junk")
    first = core.scan(tmp_path)
    again = core.scan(tmp_path, known=first)
    assert again[0] is not first[0] and again[0].error


def test_covers_are_looked_up_once_per_release_in_any_alphabet(monkeypatch):
    from cratefreak import app
    s = app.Session()
    albums = ["Ночь", "Ночь", "Группа крови"]
    s.entries = [core.Entry(Path(f"/{i}.mp3"), _state(f"/{i}.mp3", artist="Кино", title=f"T{i}", album=a))
                 for i, a in enumerate(albums)]
    s.replan()
    asked = []
    monkeypatch.setattr(app.sources, "find_cover", lambda a, t, _s: asked.append(t) or (jpg((900, 900)), "Deezer: x"))
    done = []
    monkeypatch.setattr(app.threading, "Thread", lambda target, daemon: type("Now", (), {"start": lambda _: done.append(target())})())
    s.find_covers()
    assert done and asked == ["T0", "T2"]
