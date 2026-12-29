"""What must hold when things go wrong: hostile web pages, failed writes, tampered updates."""
import errno
import hashlib
import http.client
import json
import os
import shutil
import threading
from pathlib import Path

import pytest

from cratefreak import app, core, rules, updater


# ------------------------------------------------------------------ the local server

@pytest.fixture
def server():
    srv = app.Server(("127.0.0.1", 0), app.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1]
    srv.shutdown()


def ask(port, method="GET", path="/api/changelog", body=None, **headers):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    h = {"Host": f"127.0.0.1:{port}", **{k.replace("_", "-"): v for k, v in headers.items()}}
    c.request(method, path, body, h)
    return c.getresponse().status


def test_the_app_page_is_served(server):
    own = f"http://127.0.0.1:{server}"
    assert ask(server) == 200
    assert ask(server, path="/", Sec_Fetch_Site="none") == 200
    assert ask(server, "POST", "/api/stop_meta", "{}", Origin=own, Sec_Fetch_Site="same-origin",
               Content_Type="application/json") == 200


@pytest.mark.parametrize("headers", [
    {"Host": "evil.example"},                                   # DNS rebinding
    {"Origin": "https://evil.example"},
    {"Origin": "null"},
    {"Origin": "http://127.0.0.1:1"},                           # another local app
    {"Sec_Fetch_Site": "cross-site"},                           # <img>, <script>: no Origin
    {"Sec_Fetch_Site": "same-site"},
])
def test_other_pages_are_refused(server, headers):
    assert ask(server, **headers) == 403
    assert ask(server, "POST", "/api/stop_meta", "{}", **{"Content_Type": "application/json", **headers}) == 403


def test_post_needs_json(server):
    """text/plain is what a page elsewhere can send without the browser asking first."""
    assert ask(server, "POST", "/api/stop_meta", "{}", Content_Type="text/plain") == 403
    assert ask(server, "POST", "/api/stop_meta", "{}") == 403


# ------------------------------------------------------------------ writes that fail

def plan_for(path: Path, **edits) -> rules.Plan:
    entries = [e for e in core.scan(path.parent) if e.path == path]
    return core.propose(entries, {str(path): edits})[0]


def half_written(path, *a, **k):
    with open(path, "r+b") as f:
        f.truncate(500)
    raise OSError(errno.ENOSPC, "No space left on device")


@pytest.mark.parametrize("ext", [".mp3", ".flac", ".wav", ".aiff"])
@pytest.mark.parametrize("with_backup", [True, False])
def test_interrupted_write_puts_the_original_back(make, tmp_path, monkeypatch, ext, with_backup):
    p = make(ext)
    before, st = p.read_bytes(), p.stat()
    monkeypatch.setattr(core.formats, "write", half_written)
    with pytest.raises(OSError, match="No space left"):
        core.apply(plan_for(p, title="New"), tmp_path / "backup" if with_backup else None)
    assert p.read_bytes() == before and p.stat().st_mtime_ns == st.st_mtime_ns


def test_failed_rename_leaves_the_tags_as_they_were(make, tmp_path, monkeypatch):
    p = make(".mp3")
    before = p.read_bytes()
    plan = plan_for(p, title="New", filename="other")

    def refuse(*a):
        raise OSError(errno.EPERM, "Operation not permitted")
    monkeypatch.setattr(core.os, "rename", refuse)
    with pytest.raises(OSError):
        core.apply(plan, tmp_path / "backup")
    assert p.read_bytes() == before


def test_original_that_cannot_come_back_is_named(make, tmp_path, monkeypatch):
    p = make(".mp3")
    before = p.read_bytes()
    plan = plan_for(p, title="New")
    monkeypatch.setattr(core.formats, "write", half_written)

    def refuse(*a, **k):
        raise OSError(errno.EIO, "Input/output error")
    monkeypatch.setattr(core.shutil, "copyfile", refuse)
    monkeypatch.setattr(core.shutil, "copy2", lambda a, b: Path(b).write_bytes(Path(a).read_bytes()) and b)
    with pytest.raises(RuntimeError, match="original is in") as e:
        core.apply(plan, None)
    safe = Path(str(e.value).split("original is in ")[1])
    assert safe.read_bytes() == before            # kept, although the backup is off
    shutil.rmtree(safe.parent)


def test_undo_goes_on_after_a_file_that_fails(make, tmp_path, monkeypatch):
    ps = [make(".mp3", n) for n in ("a", "b", "c")]
    before = [p.read_bytes() for p in ps]
    j = core.Journal(tmp_path / "journal.json")
    j.begin("1")
    for p in ps:
        core.apply(plan_for(p, title="New"), tmp_path / "backup", j)
    real, calls = shutil.copy2, []

    def second_fails(*a, **k):
        calls.append(a)
        if len(calls) == 2:
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(*a, **k)
    monkeypatch.setattr(core.shutil, "copy2", second_fails)
    r = j.undo()
    assert len(r["restored"]) == 2 and len(r["skipped"]) == 1
    assert "No space left" in r["skipped"][0][1]
    assert [p.read_bytes() == b for p, b in zip(ps, before)] == [True, False, True]
    assert not [f for f in os.listdir(tmp_path) if f.startswith(".cratefreak")]


# ------------------------------------------------------------------ names and settings

@pytest.mark.parametrize("artist, title", [("漢" * 100, "字" * 100), ("é" * 90, "à" * 90), ("A" * 200, "B" * 200)])
def test_long_names_fit_on_disk(tmp_path, artist, title):
    name = rules.render_name("{artist} - {title}", {"artist": artist, "title": title}, ".mp3")
    assert len(name.encode()) <= 250 and name.endswith(".mp3")
    (tmp_path / name).touch()


def test_short_names_are_not_cut():
    assert rules.render_name("{artist} - {title}", {"artist": "Kerri Chandler", "title": "Rain"}, ".mp3") \
        == "Kerri Chandler - Rain.mp3"


@pytest.mark.parametrize("text", ["[1]", "null", "{", '{"version": "x"}', '{"version": null, "rules": 3}'])
def test_damaged_settings_give_the_defaults(text):
    f = app._settings_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)
    assert app.load_settings()["rules"] == rules.RULE_DEFAULTS


# ------------------------------------------------------------------ updates

@pytest.fixture
def release(monkeypatch, tmp_path):
    """A published update and an installed app, without the network."""
    data = b"new app"
    rel = {"available": True, "url": "https://x/z.zip", "digest": "sha256:" + hashlib.sha256(data).hexdigest()}
    bundle = tmp_path / "it's $HOME \"app\"" / "CrateFreak.app"
    bundle.mkdir(parents=True)

    class Download:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def raise_for_status(self): pass
        def iter_content(self, n): return [data]

    def unzip(cmd, check):
        (Path(cmd[-1]) / "CrateFreak.app" / "Contents").mkdir(parents=True)
        (Path(cmd[-1]) / "CrateFreak.app" / "Contents" / "Info.plist").touch()
    started = []
    monkeypatch.setattr(updater, "app_bundle", lambda: bundle)
    monkeypatch.setattr(updater, "check", lambda: rel)
    monkeypatch.setattr(updater.requests, "get", lambda *a, **k: Download())
    monkeypatch.setattr(updater.subprocess, "run", unzip)
    monkeypatch.setattr(updater.subprocess, "Popen", lambda cmd, **k: started.append(cmd))
    return rel, bundle, started


def test_verified_update_is_installed(release):
    _, bundle, started = release
    updater.install()
    assert started[0][3] == str(bundle)           # as an argument, not inside the script
    assert str(bundle) not in Path(started[0][1]).read_text()
    shutil.rmtree(Path(started[0][1]).parent)


@pytest.mark.parametrize("change", [{"digest": "sha256:" + "0" * 64}, {"digest": ""}, {"digest": "md5:1"},
                                    {"available": False}])
def test_unverified_update_is_refused(release, change):
    rel, _, started = release
    rel.update(change)
    with pytest.raises(RuntimeError):
        updater.install()
    assert not started


def test_swap_replaces_the_app(tmp_path):
    """The real script, with a folder name that would break an unquoted one."""
    import subprocess
    place = tmp_path / "it's $HOME \"app\""
    old, new, tmp = place / "CrateFreak.app", tmp_path / "t" / "new" / "CrateFreak.app", tmp_path / "t"
    for d, text in ((old, "old"), (new, "new")):
        d.mkdir(parents=True)
        (d / "v").write_text(text)
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for tool in ("open", "xattr"):                # not on Linux
        (bin_ / tool).write_text("#!/bin/sh\n")
        (bin_ / tool).chmod(0o755)
    subprocess.run(["/bin/sh", "-c", updater.SWAP, "sh", "999999999", str(old), str(new), str(old), str(tmp)],
                   check=True, env={"PATH": f"{bin_}:/usr/bin:/bin"})
    assert (old / "v").read_text() == "new" and not tmp.exists()


# ------------------------------------------------------------------ licenses

def test_licenses_cover_what_the_app_ships():
    import runpy
    text = runpy.run_path(str(Path(app.__file__).parent.parent / "tools" / "licenses.py"))["text"]()
    for name in ("GNU GENERAL PUBLIC LICENSE", "mutagen", "pillow", "requests", "Chromaprint", "Lucide", "Geist"):
        assert name.lower() in text.lower(), name
    assert "GNU GENERAL PUBLIC LICENSE" in app.licenses()
