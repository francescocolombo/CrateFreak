"""Check on a Mac: the real window (WKWebView) loads the app, opens a folder dropped on it, plays a track
and can write.

    python packaging/window_check.py

The local server refuses what does not come from its own page: if the window were refused
too, the app would open empty and could not even update itself. Uses a temporary home and
silent files, never real music."""
import json
import os
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TIMEOUT = 90       # the window alone can take 40 seconds on the runner

# What the page sees when a folder is dropped. The path is not there: pywebview reads it from the Mac's
# drag and drop, which cannot be simulated here, so main() writes it where pywebview keeps it.
DROP = """(() => { const d = new DataTransfer(); d.items.add(new File([''], 'tracks'))
  document.dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: d })) })()"""

PROBE = """(() => { const w = window
  if (!w.__probe) { w.__probe = {}
    const row = document.querySelector('#rows [data-path]')
    if (!row) { w.__probe = null; return '{}' }
    const a = new Audio('/api/audio?path=' + encodeURIComponent(row.dataset.path))
    a.onloadedmetadata = () => { w.__probe.audio = a.duration }
    a.onerror = () => { w.__probe.audio = 'error ' + (a.error && a.error.code) }
    w.__audio = a; a.load()
    fetch('/api/stop_meta', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })
      .then((r) => { w.__probe.post = r.status }) }
  return JSON.stringify({ ...w.__probe, rows: document.querySelectorAll('#rows [data-path]').length }) })()"""


def main() -> None:
    tmp = tempfile.mkdtemp()
    os.environ.update(HOME=tmp, CRATEFREAK_LANG="en", CRATEFREAK_SETTINGS=str(Path(tmp, "settings", "settings.json")))
    sys.path.insert(0, str(ROOT))
    import webview
    from webview.dom import _dnd_state
    from cratefreak import app
    folder = Path(tmp, "tracks")
    folder.mkdir()
    for i in range(3):
        with wave.open(str(folder / f"Artist - Track {i}.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(bytes(16000))
    srv = app.Server(("127.0.0.1", 0), app.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    win = webview.create_window("check", f"http://127.0.0.1:{srv.server_address[1]}/", width=1440, height=900)
    app.accept_folders(win)
    seen: dict = {}

    def probe():
        end = time.time() + TIMEOUT
        while time.time() < end and not win.evaluate_js("document.querySelector('#empty-drop')?.hidden === false"):
            time.sleep(1)
        while time.time() < end and not win.evaluate_js("!!window.folderDrop"):     # app.js has run
            time.sleep(1)
        _dnd_state["paths"].append(("tracks", f"{folder}/"))
        win.evaluate_js(DROP)
        while time.time() < end and not {"audio", "post"} <= seen.keys():
            time.sleep(1)
            try:
                seen.update(json.loads(win.evaluate_js(PROBE) or "{}"))
            except Exception as e:      # still loading
                print("waiting:", e)
        win.destroy()

    def give_up():      # a frozen page never answers evaluate_js
        print("the window froze", seen, flush=True)
        os._exit(1)
    watchdog = threading.Timer(TIMEOUT * 2, give_up)
    watchdog.daemon = True
    watchdog.start()

    webview.start(probe, private_mode=False, storage_path=str(Path(tmp, "webview")))
    print(seen)
    ok = seen.get("rows") == 3 and seen.get("post") == 200 and isinstance(seen.get("audio"), (int, float))
    sys.exit(0 if ok else "the window did not load the app, open the dropped folder, play a track or reach the server")


if __name__ == "__main__":
    main()
