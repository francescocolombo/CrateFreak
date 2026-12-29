"""Release check on the built app: open a folder big enough for the multi-process scan.

    python packaging/smoke_test.py dist/CrateFreak.app/Contents/MacOS/CrateFreak

The scan starts this same program again as its workers. If they ran the app instead of the
scan, extra windows would open: here the scan must finish, without falling back to threads,
and leave a single process. Uses a temporary home and silent files, never real music."""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
import wave
from pathlib import Path

TRACKS = 250            # core.PROCESS_MIN is 200
PORT = 8791
TIMEOUT = 120


def processes(name: str) -> list[str]:
    out = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True, check=True).stdout
    return [line for line in out.splitlines() if name in line and "smoke_test" not in line]


def main(command: list[str]) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        home, folder = Path(tmp, "home"), Path(tmp, "tracks")
        home.mkdir()
        folder.mkdir()
        for i in range(TRACKS):
            with wave.open(str(folder / f"Artist - Track {i:03}.wav"), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(8000)
                w.writeframes(bytes(1600))
        app = subprocess.Popen([*command, "--serve", f"--port={PORT}", str(folder)],
                               env={**os.environ, "HOME": str(home), "CRATEFREAK_LANG": "en"})
        try:
            state, end = None, time.time() + TIMEOUT
            while state is None:
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/state", timeout=30) as r:
                        state = json.load(r)
                except OSError:
                    if app.poll() is not None or time.time() > end:
                        sys.exit(f"the app did not start (exit code {app.poll()})")
                    time.sleep(0.5)
            assert len(state["tracks"]) == TRACKS, f"{len(state['tracks'])} tracks instead of {TRACKS}"
            log = home / "Library" / "Logs" / "CrateFreak" / "app.log"
            assert "separate processes failed" not in log.read_text(), log.read_text()
            left = processes(str(folder))
            workers = processes("--multiprocessing-fork")
            assert len(left) == 1 and not workers, f"more than one app is running: {left + workers}"
            print(f"ok: {TRACKS} tracks read, one app running")
        finally:
            app.kill()
            app.wait()


if __name__ == "__main__":
    main(sys.argv[1:])
