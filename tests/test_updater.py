from cratefreak import updater


class Resp:
    def __init__(self, code, data): self.status_code, self._d = code, data
    def json(self): return self._d
    def raise_for_status(self): pass


def test_version_compare():
    assert updater._ver("0.10.0") > updater._ver("0.9.3")
    assert updater._ver("v1.2") == (1, 2, 0)


def test_check(monkeypatch):
    monkeypatch.setattr(updater, "__version__", "0.1.0")
    rel = {"tag_name": "v0.2.0", "body": "note", "assets": [
        {"name": updater.asset_name(), "browser_download_url": "https://x/z.zip"}]}
    monkeypatch.setattr(updater.requests, "get", lambda *a, **k: Resp(200, rel))
    c = updater.check()
    assert c["available"] and c["latest"] == "0.2.0" and c["url"] == "https://x/z.zip"
    monkeypatch.setattr(updater.requests, "get", lambda *a, **k: Resp(404, {}))
    assert updater.check()["available"] is False


def test_dev_build_never_updates(monkeypatch):
    monkeypatch.setattr(updater, "__version__", "0.0.0-dev")
    rel = {"tag_name": "v9.0.0", "assets": [{"name": updater.asset_name(), "browser_download_url": "u"}]}
    monkeypatch.setattr(updater.requests, "get", lambda *a, **k: Resp(200, rel))
    assert updater.check()["available"] is False


def test_translocated_bundle_falls_back_to_applications(monkeypatch, tmp_path):
    from pathlib import Path
    monkeypatch.setattr(updater, "is_frozen_app", lambda: True)
    tl = Path("/private/var/folders/x/T/AppTranslocation/ABC/d/Music Manager.app")
    monkeypatch.setattr(updater, "_running_bundle", lambda: tl)
    monkeypatch.setattr(updater, "_original_path", lambda p: None)
    assert updater.app_bundle() in (None, Path("/Applications/Music Manager.app"),
                                    Path.home() / "Applications" / "Music Manager.app")
    real = tmp_path / "Music Manager.app"; real.mkdir()
    monkeypatch.setattr(updater, "_original_path", lambda p: real)
    assert updater.app_bundle() == real
