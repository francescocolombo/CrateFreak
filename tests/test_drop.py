"""A folder dropped on the empty list: the window tells the page its path (accept_folders in app.py)."""
from types import SimpleNamespace

from cratefreak import app

# not through app.js, which may not have run yet when the window is loaded
READY = "document.getElementById('empty-drop').hidden = false"


class Event:
    """Like pywebview's: handlers are added with += and called later."""

    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self


def window(evaluate=None):
    calls = []
    # the drop is heard on the hint only: from the document, pywebview would write out the whole page
    hint = SimpleNamespace(events=SimpleNamespace(drop=Event()))
    win = SimpleNamespace(events=SimpleNamespace(loaded=Event()), calls=calls, evaluate_js=evaluate or calls.append,
                          hint=hint, dom=SimpleNamespace(get_element={"#empty-drop": hint}.get))
    app.accept_folders(win)
    for handler in win.events.loaded.handlers:
        handler()
    return win


def drop(win, *paths):
    files = [{"name": str(p).rsplit("/", 1)[-1], "pywebviewFullPath": str(p)} for p in paths]
    for handler in win.hint.events.drop.handlers:
        handler({"dataTransfer": {"files": files}})


def test_dropped_folder_reaches_the_page(tmp_path):
    folder = tmp_path / 'It\'s "House"'
    folder.mkdir()
    track = tmp_path / "a.mp3"
    track.touch()
    win = window()
    assert win.calls == [READY]
    drop(win, track, folder)
    assert win.calls[-1] == "folderDrop.open(" + '"' + str(folder).replace('"', '\\"') + '")'


def test_files_without_a_folder_open_nothing(tmp_path):
    track = tmp_path / "a.mp3"
    track.touch()
    win = window()
    drop(win, track)
    assert win.calls[-1] == 'folderDrop.open("")'


def test_other_drops_are_left_alone():
    win = window()
    for event in ({}, {"dataTransfer": {}}, {"dataTransfer": {"files": []}}, {"dataTransfer": {"files": [{"name": "x"}]}}):
        for handler in win.hint.events.drop.handlers:
            handler(event)
    assert win.calls == [READY]


def test_the_app_starts_even_if_the_window_cannot_take_folders():
    def broken(_):
        raise RuntimeError("no window")
    window(evaluate=broken)
