from pathlib import Path

import pytest
from mutagen.id3 import ID3, TCON, TPE1, TPUB, TDRC

from cratefreak import formats, organize
from conftest import silent


def track(folder: Path, name: str, genre="", artist="", label="", year=""):
    p = folder / name
    p.parent.mkdir(parents=True, exist_ok=True)
    silent(p)
    id3 = ID3()
    for frame, v in ((TCON, genre), (TPE1, artist), (TPUB, label), (TDRC, year)):
        if v:
            id3.add(frame(encoding=3, text=[v]))
    id3.save(p)
    return p


@pytest.fixture
def src(tmp_path):
    s = tmp_path / "src"
    track(s, "a.mp3", "House", "Kerri Chandler", "Defected", "2019")
    track(s, "sub/b.mp3", "house", "Moodymann", "KDJ", "2020")       # same genre, other case
    track(s, "c.mp3", "", "Kerri Chandler")                           # no genre
    track(s, "other/a.mp3", "House", "Someone", "Label/Sub")          # same file name as a.mp3
    return s


def items(folder):
    return [(p, formats.read(p)) for p in sorted(folder.rglob("*.mp3"))]


def test_pattern_checks():
    assert organize.check_pattern("{genere}/{artista}") == ["{genere}", "{artista}"]
    for bad in ("", "Musica", "{genere}/{nulla}", "/".join(["{anno}"] * 6)):
        with pytest.raises(ValueError):
            organize.check_pattern(bad)


def test_destination_outside_source(tmp_path, src):
    with pytest.raises(ValueError):
        organize.check_dest(src, src)
    with pytest.raises(ValueError):
        organize.check_dest(src / "Ordinati", src)
    assert organize.check_dest(tmp_path / "out", src) == tmp_path / "out"


def test_plan_tree_missing_and_clashes(tmp_path, src):
    plan = organize.plan(items(src), tmp_path / "out", "{genere}/{etichetta}")
    s = plan.summary()
    top = {n["name"]: n["count"] for n in s["tree"]}
    assert top == {"House": 3, "No genre": 1}                       # "house" joins "House"
    house = next(n for n in s["tree"] if n["name"] == "House")
    assert {n["name"] for n in house["children"]} == {"Defected", "KDJ", "Label-Sub"}
    assert {"label": "No genre", "count": 1} in s["missing"]
    by_src = {m.src.relative_to(src).as_posix(): m.dest.relative_to(tmp_path / "out").as_posix() for m in plan.moves}
    assert by_src["c.mp3"] == "No genre/No label/c.mp3"


def test_same_name_same_folder_gets_2(tmp_path, src):
    plan = organize.plan(items(src), tmp_path / "out", "{genere}")
    names = sorted(m.dest.name for m in plan.moves if m.folders == ["House"])
    assert names == ["a (2).mp3", "a.mp3", "b.mp3"]
    assert plan.summary()["renamed"] == 1


def test_copy_then_undo(tmp_path, src):
    out = tmp_path / "out"
    log = organize.Log(tmp_path / "log.json")
    plan = organize.plan(items(src), out, "{genere}/{artista}")
    log.begin("1", "copy", out)
    res = organize.run(plan.moves, "copy", log)
    assert all(t for _, t, _ in res)
    assert (out / "House" / "Kerri Chandler" / "a.mp3").exists()
    assert len(list(src.rglob("*.mp3"))) == 4                           # source untouched
    assert log.status()["count"] == 4
    r = log.undo()
    assert len(r["done"]) == 4 and not out.exists()          # folders it made are gone too


def test_move_then_undo(tmp_path, src):
    out = tmp_path / "out"
    before = sorted(p.relative_to(src).as_posix() for p in src.rglob("*.mp3"))
    log = organize.Log(tmp_path / "log.json")
    log.begin("1", "move", out)
    organize.run(organize.plan(items(src), out, "{anno}").moves, "move", log)
    assert not list(src.rglob("*.mp3"))
    assert (out / "2019" / "a.mp3").exists() and (out / "No year" / "c.mp3").exists()
    log.undo()
    assert sorted(p.relative_to(src).as_posix() for p in src.rglob("*.mp3")) == before


def test_never_overwrites_a_file_already_there(tmp_path, src):
    out = tmp_path / "out"
    (out / "House").mkdir(parents=True)
    (out / "House" / "a.mp3").write_bytes(b"mine")
    organize.run(organize.plan(items(src), out, "{genere}").moves, "copy")
    assert (out / "House" / "a.mp3").read_bytes() == b"mine"
    assert (out / "House" / "a (2).mp3").exists() and (out / "House" / "a (3).mp3").exists()


def test_destination_already_the_genre_folder(tmp_path, src):
    house = tmp_path / "Musica" / "House"
    plan = organize.plan(items(src), house, "{genere}/{artista}")
    by = {m.src.relative_to(src).as_posix(): m.dest.relative_to(house).as_posix() for m in plan.moves}
    assert by["a.mp3"] == "Kerri Chandler/a.mp3"                      # not House/House/…
    assert by["sub/b.mp3"] == "Moodymann/b.mp3"                       # "house" too
    assert by["c.mp3"] == "No genre/Kerri Chandler/c.mp3"         # other genres still get theirs
    deep = organize.plan(items(src), house / "kerri chandler", "{genere}/{artista}")
    assert {m.dest.relative_to(house / "kerri chandler").as_posix() for m in deep.moves if m.src.name == "a.mp3" and m.src.parent == src} == {"a.mp3"}
