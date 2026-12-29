"""packaging/reuse_icon.sh: the release reuses the compiled icon only while its sources are the same."""
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "packaging" / "reuse_icon.sh"
FILES = {"Resources/Assets.car": "car", "Resources/CrateFreak.icns": "icns", "Frameworks/freaky": "bin"}
SOURCES = ["packaging/CrateFreak.icon/icon.json", "packaging/freaky/main.swift", "packaging/compile_icon.sh"]

# stands in for GitHub: the latest release is v1.0.0 and its app is $APP_ZIP
FAKE_GH = """#!/bin/bash
case "$*" in
  *releases/latest*) printf 'v1.0.0\\t7\\n' ;;
  *releases/assets/7*) cat "$APP_ZIP" ;;
  *) exit 1 ;;
esac
"""

pytestmark = pytest.mark.skipif(not all(map(shutil.which, ("git", "unzip", "bash"))), reason="needs git and unzip")


def git(repo, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                    "-c", "tag.gpgsign=false", *args], cwd=repo, check=True, capture_output=True)


def commit(repo, path, text):
    file = repo / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-m", path)


@pytest.fixture
def repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    for source in SOURCES:
        commit(repo, source, "one")
    git(repo, "tag", "v1.0.0")
    git(repo, "remote", "add", "origin", str(repo))
    return repo


def reuse(repo, tmp_path, files=FILES):
    app = tmp_path / "app.zip"
    with zipfile.ZipFile(app, "w") as z:
        for name, text in files.items():
            z.writestr(f"CrateFreak.app/Contents/{name}", text)
    gh = tmp_path / "bin" / "gh"
    gh.parent.mkdir()
    gh.write_text(FAKE_GH)
    gh.chmod(0o755)
    env = {**os.environ, "PATH": f"{gh.parent}:{os.environ['PATH']}", "APP_ZIP": str(app), "GITHUB_REPOSITORY": "o/r"}
    return subprocess.run(["bash", str(SCRIPT), "icon"], cwd=repo, env=env, capture_output=True, text=True)


def test_reused_when_only_other_files_changed(repo, tmp_path):
    commit(repo, "cratefreak/app.py", "two")
    done = reuse(repo, tmp_path)
    assert done.returncode == 0, done.stderr
    assert {f.name: f.read_text() for f in (repo / "icon").iterdir()} == {
        "Assets.car": "car", "CrateFreak.icns": "icns", "freaky": "bin"}


@pytest.mark.parametrize("source", SOURCES)
def test_compiled_again_when_a_source_changed(repo, tmp_path, source):
    commit(repo, source, "two")
    assert reuse(repo, tmp_path).returncode != 0


def test_compiled_again_when_the_release_lacks_a_file(repo, tmp_path):
    files = {k: v for k, v in FILES.items() if "Assets" not in k}
    assert reuse(repo, tmp_path, files).returncode != 0
