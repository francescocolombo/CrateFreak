import subprocess
import sys
from pathlib import Path

from cratefreak import changelog

SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "release_notes.py"


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, encoding="utf-8")


def test_page_has_every_change_in_both_languages():
    version, lines = changelog.CHANGES[0]
    page = run(version).stdout
    for en, it in lines:
        assert f"- {en}\n" in page and f"- {it}\n" in page
    assert page.index("## What's new") < page.index("## Italiano") < page.index("### Novità")
    assert "CrateFreak-mac-arm64.zip" in page


def test_unknown_version_stops_the_release():
    r = run("99.0.0")
    assert r.returncode != 0 and "99.0.0" in r.stderr and not r.stdout


def test_old_release_with_an_intel_app():
    page = run("0.4.3", "CrateFreak-mac-arm64.zip", "CrateFreak-mac-x86_64.zip", "MusicManager-mac-arm64.zip").stdout
    assert page.count("**CrateFreak-mac-x86_64.zip**") == 2 and "## What's new" in page


def test_old_release_without_changelog_entry():
    page = run("0.1.0", "TagTool-mac-arm64.zip", "TagTool-mac-x86_64.zip").stdout
    assert "**TagTool-mac-arm64.zip**" in page and "Early version" in page and "What's new" not in page
