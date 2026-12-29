"""The introduction: once, on a new install only. Whoever updates gets the What's new card."""
import pytest

from cratefreak import app, changelog


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "_settings_file", lambda name=app.APP_NAME: tmp_path / name / "settings.json")
    monkeypatch.setattr(app, "DEV", False)
    monkeypatch.setattr(app, "__version__", changelog.CHANGES[0][0])
    return tmp_path


def start():
    """What main() does before the window opens."""
    app.plan_intro()
    if not app._settings_file().exists():
        app.save_settings(True, app.load_settings()["rules"])


def test_new_install_shows_it_until_it_is_over(home):
    start()
    assert app.show_intro()
    start()                             # quit half way: it is there again
    assert app.show_intro()
    app.mark_intro_seen()
    start()
    assert not app.show_intro()
    assert app.whats_new() == []        # the introduction already said what is new


@pytest.mark.parametrize("trace", [f"{app.APP_NAME}/settings.json", f"{app.APP_NAME}/seen-version.txt",
                                   "Crate Freak/settings.json", "Music Manager/settings.json"])
def test_an_update_shows_the_card_instead(home, trace):
    f = home / trace
    f.parent.mkdir(parents=True)
    f.write_text("{}" if trace.endswith("json") else "0.6.6")
    start()
    assert not app.show_intro()
    assert [e["version"] for e in app.whats_new()] == [changelog.CHANGES[0][0]]


def test_source_runs_show_it_only_when_asked(home, monkeypatch):
    monkeypatch.setattr(app, "DEV", True)
    monkeypatch.delenv("CRATEFREAK_SHOW_INTRO", raising=False)
    start()
    assert not app.show_intro()
    app.mark_intro_seen()               # leaves the installed app's own note alone
    assert app._intro_file().exists()
    monkeypatch.setenv("CRATEFREAK_SHOW_INTRO", "1")
    assert app.show_intro()
