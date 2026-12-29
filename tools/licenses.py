"""Writes the license texts shipped in the app: the GPL and those of everything bundled with it.

    python tools/licenses.py > cratefreak/licenses.txt

Run by the release workflow in the environment the app is built from, so the list always
matches the libraries really included (a few build tools come along: harmless)."""
from __future__ import annotations

import re
import sys
import sysconfig
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "cratefreak" / "ui" / "vendor"
SKIP = {"pip", "setuptools", "wheel"}
NAMES = re.compile(r"(^|/)(licen[cs]e|copying|notice|authors)[^/]*$", re.I)
RULE = "=" * 78

FPCALC = """fpcalc is part of Chromaprint 1.5.1 (https://acoustid.org/chromaprint), distributed under the
GNU Lesser General Public License 2.1 or later; it includes parts of FFmpeg
(https://ffmpeg.org), under the same license. cratefreak runs it as a separate program.
Source code: https://github.com/acoustid/chromaprint/tree/v1.5.1"""


def section(title: str, text: str) -> str:
    return f"{RULE}\n{title}\n{RULE}\n\n{text.strip()}\n"


def packages() -> list[str]:
    out = []
    for d in sorted(metadata.distributions(), key=lambda d: d.metadata["Name"].lower()):
        name = d.metadata["Name"]
        if name.lower() in SKIP:
            continue
        texts = [d.locate_file(f).read_text(encoding="utf-8", errors="replace")
                 for f in d.files or [] if NAMES.search(str(f)) and Path(str(d.locate_file(f))).is_file()]
        kind = d.metadata.get("License-Expression") or next(
            (c.split(" :: ")[-1] for c in d.metadata.get_all("Classifier") or [] if c.startswith("License ::")), "")
        head = "\n".join(x for x in (f"License: {kind}" if kind else "", d.metadata.get("Home-page") or "",
                                     *(d.metadata.get_all("Project-URL") or [])) if x)
        out.append(section(f"{name} {d.version}", "\n\n".join([head, *texts])))
    return out


def text() -> str:
    parts = [section("cratefreak", (ROOT / "LICENSE").read_text(encoding="utf-8")), *packages()]
    python = Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
    parts.append(section(f"Python {sys.version.split()[0]}", python.read_text(encoding="utf-8") if python.is_file()
                         else "Python Software Foundation License: https://docs.python.org/3/license.html"))
    parts.append(section("Chromaprint (fpcalc)", FPCALC))
    for title, file in (("UI SDK (@ui-sdk/web)", "ui-sdk/LICENSE"), ("Lucide icons", "lucide/LICENSE"),
                        ("Geist font", "fonts/OFL-Geist.txt"), ("Geist Mono font", "fonts/OFL-GeistMono.txt")):
        parts.append(section(title, (VENDOR / file).read_text(encoding="utf-8")))
    return "\n".join(parts)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(text(), end="")
