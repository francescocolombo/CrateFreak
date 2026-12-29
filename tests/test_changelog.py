from cratefreak import app, changelog


def test_since_lists_only_new_versions_newest_first():
    got = [e["version"] for e in changelog.since("0.4.0", "0.5.0")]
    assert got == ["0.5.0", "0.4.3"]
    assert changelog.since("0.5.0", "0.5.0") == []


def test_versions_are_newest_first_and_unique():
    vs = [v for v, _ in changelog.CHANGES]
    assert len(vs) == len(set(vs))
    assert vs == sorted(vs, key=changelog._ver, reverse=True)
    assert all(items for _, items in changelog.CHANGES)


def test_whats_new_once_after_update(tmp_path, monkeypatch):
    seen = tmp_path / "seen-version.txt"
    monkeypatch.setattr(app, "_seen_file", lambda: seen)
    monkeypatch.setattr(app, "DEV", False)
    monkeypatch.setattr(app, "__version__", changelog.CHANGES[0][0])
    # coming from 0.5.0, which had no seen file: the new version is shown
    assert [e["version"] for e in app.whats_new()] == [changelog.CHANGES[0][0]]
    app.mark_news_seen()
    assert seen.read_text() == changelog.CHANGES[0][0]
    assert app.whats_new() == []


def test_source_runs_never_show_or_save(tmp_path, monkeypatch):
    seen = tmp_path / "seen-version.txt"
    monkeypatch.setattr(app, "_seen_file", lambda: seen)
    monkeypatch.setattr(app, "DEV", True)
    monkeypatch.delenv("CRATEFREAK_SHOW_NEWS", raising=False)
    assert app.whats_new() == []
    app.mark_news_seen()
    assert not seen.exists()
    monkeypatch.setenv("CRATEFREAK_SHOW_NEWS", "1")
    assert [e["version"] for e in app.whats_new()] == [changelog.CHANGES[0][0]]


def test_whats_new_shows_only_the_installed_version(tmp_path, monkeypatch):
    seen = tmp_path / "seen-version.txt"
    seen.write_text("0.4.0")
    monkeypatch.setattr(app, "_seen_file", lambda: seen)
    monkeypatch.setattr(app, "DEV", False)
    monkeypatch.setattr(app, "__version__", changelog.CHANGES[0][0])
    assert [e["version"] for e in app.whats_new()] == [changelog.CHANGES[0][0]]


def test_every_line_in_english_and_italian():
    for v, lines in changelog.CHANGES:
        for line in lines:
            assert isinstance(line, tuple) and len(line) == 2 and all(s.strip() for s in line), (v, line)
            assert line[0] != line[1], (v, line)


def test_entries_follow_the_language():
    first = changelog.CHANGES[0]
    assert changelog.all_entries("en")[0]["items"] == [en for en, _ in first[1]]
    assert changelog.all_entries("it")[0]["items"] == [it for _, it in first[1]]
    assert changelog.since("0.0.0", first[0], "it")[0]["items"][0] == first[1][0][1]
