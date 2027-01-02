"""Check on a Mac: the real window (WKWebView) plays the introduction, loads the app, opens a folder dropped
on it, plays a track and can write.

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
TIMEOUT = 120      # the window alone can take 40 seconds on the runner, the introduction 20

# What the page sees when a folder is dropped. The path is not there: pywebview reads it from the Mac's
# drag and drop, which cannot be simulated here, so main() writes it where pywebview keeps it.
DROP = """(() => { const d = new DataTransfer(); d.items.add(new File([''], 'tracks'))
  document.dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: d })) })()"""

# Goes through the introduction as a person would and notes what is not where it should be. The longest
# frame is only printed: a runner has no graphics card.
INTRO = """(async () => {
  const wait = (ms) => new Promise((r) => setTimeout(r, ms)), $ = (s) => document.querySelector(s), wrong = []
  const seen = (s) => { const c = getComputedStyle($(s)); return c.visibility === 'visible' && +c.opacity === 1 }
  const check = (name, ok) => { if (!ok) wrong.push(name) }
  let last = performance.now(), longest = 0, frames = 0, on = true
  const tick = (t) => { longest = Math.max(longest, t - last); last = t; frames++; if (on) requestAnimationFrame(tick) }
  requestAnimationFrame(tick)
  const t0 = last
  $('.ob-hello [data-go=next]').click(); await wait(3600)
  check('tracks out of the folder', seen('.ob-card') && seen('.ob-row .ob-names') && !seen('.ob-folder'))
  $('.ob-next').click(); await wait(2400)
  check('clean values', seen('.ob-line b') && new DOMMatrix(getComputedStyle($('.ob-line s')).transform).a === 1)
  $('.ob-next').click(); await wait(2900)
  check('cover found', seen('.ob-cover') && seen('.ob-cover img'))
  $('.ob-next').click(); await wait(700)
  $('[data-go=apply]').click(); await wait(3000)
  check('applied', seen('.ob-saved') && document.querySelectorAll('.ob-row.done').length === 5)
  $('.ob-next').click(); await wait(1400)
  check('folders', seen('.ob-dir.on') && seen('.ob-row .ob-names'))
  $('.ob-next').click(); await wait(1400)
  check('folder at the end', seen('.ob-folder') && !seen('.ob-card'))
  on = false
  $('.ob-copy [data-go=skip]').click(); await wait(1200)
  check('closed', $('#onboarding').hidden)
  window.__intro = { wrong, longest: Math.round(longest), fps: Math.round(frames * 1000 / (last - t0)) }
})().catch((e) => { window.__intro = { wrong: [String(e)] } })"""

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
    os.environ.update(HOME=tmp, CRATEFREAK_LANG="en", CRATEFREAK_SHOW_INTRO="1", CRATEFREAK_SETTINGS=str(Path(tmp, "settings", "settings.json")))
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
        while time.time() < end and not win.evaluate_js("!!document.querySelector('.ob.in')"):
            time.sleep(1)
        win.evaluate_js(INTRO + "; 0")
        while time.time() < end and "intro" not in seen:
            time.sleep(1)
            intro = win.evaluate_js("JSON.stringify(window.__intro || null)")
            if intro and intro != "null":
                seen["intro"] = json.loads(intro)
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
    if seen.get("intro", {}).get("wrong", ["it did not finish"]):
        sys.exit("the introduction is not right in the window")
    ok = seen.get("rows") == 3 and seen.get("post") == 200 and isinstance(seen.get("audio"), (int, float))
    sys.exit(0 if ok else "the window did not load the app, open the dropped folder, play a track or reach the server")


if __name__ == "__main__":
    main()
