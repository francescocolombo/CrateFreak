import pytest

from cratefreak import app, history
from conftest import silent


def test_merge_typing_and_redo_cleared():
    h = history.History()
    h.push({"kind": "preview", "label": "a", "merge": ("edit", ("x",), ("title",)), "time": 0})
    h.push({"kind": "preview", "label": "a2", "merge": ("edit", ("x",), ("title",)), "time": 2})
    assert len(h.undo) == 1
    h.push({"kind": "preview", "label": "b", "merge": None, "time": 3})
    assert [s["label"] for s in h.undo] == ["a", "b"]
    h.redo.append({"label": "z"})
    h.push({"kind": "preview", "label": "c"})
    assert h.redo == []


@pytest.fixture
def state(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "_settings_file", lambda name="x": tmp_path / "settings" / "settings.json")
    st = app.Session()
    (tmp_path / "music").mkdir()
    for n in ("a.mp3", "b.mp3"):
        silent(tmp_path / "music" / n)
    st.scan(str(tmp_path / "music"))
    return st


def test_undo_redo_preview_steps(state):
    paths = [str(e.path) for e in state.entries]
    b = state.snapshot()
    state.edits[paths[0]] = {"artist": "Freaky Artist"}
    state.replan()
    assert state.step("Freaky: artista", b)
    b = state.snapshot()
    state.edits.pop(paths[0])
    state.replan()
    state.step("Ripristina brano", b)
    assert state.history.labels()["undo"]["label"] == "Ripristina brano"
    assert state.undo()["label"] == "Ripristina brano"
    assert state.edits[paths[0]] == {"artist": "Freaky Artist"}
    assert state.plans[paths[0]].target["artist"] == "Freaky Artist"
    state.undo()
    assert paths[0] not in state.edits
    assert state.redo()["label"] == "Freaky: artista"
    assert state.edits[paths[0]] == {"artist": "Freaky Artist"}
    assert state.history.labels()["redo"]["label"] == "Ripristina brano"


def test_no_step_when_nothing_changed(state):
    assert state.step("niente", state.snapshot()) is None
    assert state.history.undo == []


def test_new_folder_drops_preview_steps(state, tmp_path):
    b = state.snapshot()
    state.edits[str(state.entries[0].path)] = {"title": "X"}
    state.step("x", b)
    state.history.push({"kind": "disk", "disk": "apply", "label": "Applica", "before": {}, "items": []})
    (tmp_path / "other").mkdir()
    state.scan(str(tmp_path / "other"))
    assert [s["kind"] for s in state.history.undo] == ["disk"] and state.history.undo[0]["before"] is None


def test_file_name_typed_by_hand(state):
    p = str(state.entries[0].path)
    state.edits[p] = {"filename": "Kerri Chandler - Rain: Dub"}
    state.replan()
    plan = state.plans[p]
    assert plan.rename_to == "Kerri Chandler - Rain- Dub.mp3"
    ch = next(c for c in plan.changes if c.key == "file:rename")
    assert ch.manual and ch.action == "Renamed by hand"
    state.edits[p] = {"filename": "Same.MP3"}
    state.replan()
    assert state.plans[p].rename_to == "Same.mp3"


def test_name_typed_by_hand_is_not_renamed_again(state, monkeypatch):
    from cratefreak import core
    monkeypatch.setitem(state.options, "rules", {**state.options.get("rules", {}), "rename_file": True})
    p = str(state.entries[0].path)
    state.edits[p] = {"filename": "Mio nome"}
    state.replan()
    st = core.apply(state.plans[p], None, None)
    assert st.path.name == "Mio nome.mp3"
    state.moved(p, st)
    state.replan()
    plan = state.plans[str(st.path)]
    assert plan.rename_to is None


def test_last_folder_is_remembered(state, tmp_path):
    again = app.Session()
    assert again.last_folder() == str(tmp_path / "music")
    (tmp_path / "music" / "a.mp3").unlink(); (tmp_path / "music" / "b.mp3").unlink()
    (tmp_path / "music").rmdir()
    assert app.Session().last_folder() == ""          # gone (disk unplugged): nothing to open
