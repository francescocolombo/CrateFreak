"""Self-update for the packaged CrateFreak.app (Crate Freak.app 0.2–0.4, Music Manager.app up to 0.1.14).

Releases are published by the GitHub workflow in the public repository that holds the source,
so the installed app can check them without any password.
"""
from __future__ import annotations

import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import requests

from ._version import __version__
from .i18n import T

RELEASES_REPO = os.environ.get("CRATEFREAK_RELEASES_REPO", "francescocolombo/cratefreak")
API = f"https://api.github.com/repos/{RELEASES_REPO}/releases/latest"


def _ver(v: str) -> tuple:
    nums = re.findall(r"\d+", v.split("-")[0])
    return tuple(int(n) for n in nums[:3]) + (0,) * (3 - len(nums[:3]))


def is_frozen_app() -> bool:
    return getattr(sys, "frozen", False) and sys.platform == "darwin"


def _running_bundle() -> Path | None:
    p = Path(sys.executable).resolve()
    for parent in p.parents:
        if parent.suffix == ".app":
            return parent
    return None


def _original_path(translocated: Path) -> Path | None:
    """Real location of an app macOS is running from a random read-only copy
    (App Translocation, applied to downloaded apps not moved with the Finder)."""
    try:
        import ctypes
        import ctypes.util
        cf = ctypes.CDLL(ctypes.util.find_library("CoreFoundation"))
        sec = ctypes.CDLL(ctypes.util.find_library("Security"))
        cf.CFURLCreateFromFileSystemRepresentation.restype = ctypes.c_void_p
        cf.CFURLCreateFromFileSystemRepresentation.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_bool]
        cf.CFURLGetFileSystemRepresentation.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_char_p, ctypes.c_long]
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        sec.SecTranslocateCreateOriginalPathForURL.restype = ctypes.c_void_p
        sec.SecTranslocateCreateOriginalPathForURL.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        raw = str(translocated).encode()
        url = cf.CFURLCreateFromFileSystemRepresentation(None, raw, len(raw), True)
        orig = sec.SecTranslocateCreateOriginalPathForURL(url, None)
        cf.CFRelease(url)
        if not orig:
            return None
        buf = ctypes.create_string_buffer(4096)
        ok = cf.CFURLGetFileSystemRepresentation(orig, True, buf, 4096)
        cf.CFRelease(orig)
        return Path(buf.value.decode()) if ok else None
    except Exception:
        return None


def app_bundle() -> Path | None:
    """The app bundle to replace when updating."""
    if not is_frozen_app():
        return None
    bundle = _running_bundle()
    if bundle and "/AppTranslocation/" in str(bundle):
        orig = _original_path(bundle)
        if orig and orig.exists():
            return orig
        for cand in (Path("/Applications") / bundle.name, Path.home() / "Applications" / bundle.name):
            if cand.exists():
                return cand
        return None
    return bundle


APP_BUNDLE = "CrateFreak.app"


def asset_name() -> str:
    arch = "arm64" if platform.machine() == "arm64" else "x86_64"
    return f"CrateFreak-mac-{arch}.zip"


def check() -> dict:
    """{'current', 'latest', 'available', 'notes', 'url', 'digest', 'can_install'}"""
    out = {"current": __version__, "latest": None, "available": False, "notes": "",
           "url": None, "digest": "", "can_install": is_frozen_app()}
    r = requests.get(API, headers={"Accept": "application/vnd.github+json"}, timeout=10)
    if r.status_code == 404:
        return out          # no release published yet
    r.raise_for_status()
    rel = r.json()
    latest = rel.get("tag_name", "").lstrip("v")
    asset = next((a for a in rel.get("assets", []) if a.get("name") == asset_name()), None)
    out.update(latest=latest, notes=rel.get("body") or "",
               url=asset["browser_download_url"] if asset else None,
               digest=(asset.get("digest") or "") if asset else "")
    out["available"] = bool(asset) and __version__ != "0.0.0-dev" and _ver(latest) > _ver(__version__)
    return out


def install() -> None:
    """Download the new app, then swap it in after this process exits and relaunch it.
    The address and the checksum come from the releases repository, never from the caller."""
    bundle = app_bundle()
    if not bundle:
        raise RuntimeError(T("Move cratefreak to the Applications folder with the Finder, "
                             "open it again and retry the update"))
    if not os.access(bundle.parent, os.W_OK):
        raise RuntimeError(T("Can't write to {folder}: move cratefreak to the Applications folder with the "
                             "Finder and open it again", folder=bundle.parent))
    rel = check()
    if not rel["available"]:
        raise RuntimeError(T("There is no new version to install"))
    kind, _, want = rel["digest"].partition(":")
    if kind != "sha256" or not want:
        raise RuntimeError(T("The update can't be verified: download it from the releases page"))
    tmp = Path(tempfile.mkdtemp(prefix="cratefreak-update-"))
    try:
        _download_and_swap(rel["url"], want, bundle, tmp)
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise


SWAP = """#!/bin/sh
# pid of the running app, app to replace, new app, its final place, temporary folder
while kill -0 "$1" 2>/dev/null; do sleep 0.3; done
if mv "$2" "$5/old.app"; then
  if mv "$3" "$4"; then
    xattr -dr com.apple.quarantine "$4" 2>/dev/null
    open "$4"
  else
    mv "$5/old.app" "$2" && open "$2"
  fi
else
  open "$2"
fi
[ -e "$2" ] || [ -e "$4" ] && rm -rf "$5"
"""


def _download_and_swap(url: str, sha256: str, bundle: Path, tmp: Path) -> None:
    zpath = tmp / "update.zip"
    got = hashlib.sha256()
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        with open(zpath, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
                got.update(chunk)
    if got.hexdigest() != sha256.lower():
        raise RuntimeError(T("The downloaded update is damaged or was changed: try again"))
    subprocess.run(["ditto", "-x", "-k", str(zpath), str(tmp / "new")], check=True)
    new_app = next((tmp / "new").glob("*.app"), None)
    if not new_app or not (new_app / "Contents" / "Info.plist").exists():
        raise RuntimeError(T("The downloaded package does not contain CrateFreak.app"))

    # Swap after we quit: wait for our pid, move old app aside, move new one in, relaunch.
    # The paths are arguments, never part of the script: a folder name can hold quotes or $.
    new_path = bundle.parent / new_app.name
    if new_path != bundle and new_path.exists():
        new_path = bundle
    script = tmp / "swap.sh"
    script.write_text(SWAP)
    subprocess.Popen(["/bin/sh", str(script), str(os.getpid()), str(bundle), str(new_app), str(new_path), str(tmp)],
                     start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def rename_old_bundle_on_quit() -> None:
    """An app updated from Music Manager 0.1.x still sits in "Music Manager.app": once it
    quits, give the bundle its new name (renaming it while it runs would break it)."""
    bundle = app_bundle()
    if not bundle or bundle.name == APP_BUNDLE:
        return
    target = bundle.parent / APP_BUNDLE
    if target.exists() or not os.access(bundle.parent, os.W_OK):
        return
    subprocess.Popen(["/bin/sh", "-c", 'while kill -0 "$1" 2>/dev/null; do sleep 0.5; done; [ -e "$3" ] || mv "$2" "$3"',
                      "sh", str(os.getpid()), str(bundle), str(target)],
                     start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
