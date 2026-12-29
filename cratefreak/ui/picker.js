// Injected by cratefreak into the store page that the user opened in the
// "Cover from…" window. The user browses the store normally; this script only
// adds a "Use this cover" button over the images they point at, and sends
// the chosen image address back to the app. It never clicks or navigates by itself.
// Texts: the app puts its catalog in window.__mmI18n before this script (see app.py).
(() => {
  if (window.__mmPicker) return
  window.__mmPicker = true
  const T = (text, params) => String((window.__mmI18n || {})[text] || text)
    .replace(/\{(\w+)\}/g, (m, k) => (params && k in params ? String(params[k]) : m))
  if (/just a moment|attention required|client challenge|verify/i.test(document.title)) return  // the user completes the check

  const css = `
    #mm-bar{position:fixed;z-index:2147483647;left:50%;top:10px;transform:translateX(-50%);
      display:flex;gap:10px;align-items:center;padding:8px 10px 8px 14px;border-radius:999px;
      background:#0E0E10;color:#EDEDED;font:500 13px -apple-system,system-ui,sans-serif;
      box-shadow:0 6px 24px rgba(0,0,0,.25)}
    #mm-bar button{all:unset;cursor:pointer;padding:4px 10px;border-radius:999px;background:#27272B;color:#EDEDED}
    #mm-use{position:fixed;z-index:2147483647;display:none;cursor:pointer;padding:7px 12px;border-radius:999px;
      background:#EDEDED;color:#0E0E10;font:600 13px -apple-system,system-ui,sans-serif;
      box-shadow:0 4px 16px rgba(0,0,0,.3);border:0}
    .mm-hover{outline:3px solid #EDEDED !important;outline-offset:-3px}`
  const style = document.createElement("style")
  style.textContent = css
  document.documentElement.appendChild(style)

  const bar = document.createElement("div")
  bar.id = "mm-bar"
  bar.innerHTML = '<span id="mm-msg"></span><button id="mm-close"></button>'
  bar.firstChild.textContent = T("cratefreak · point at a cover and press “Use”")
  bar.lastChild.textContent = T("Close")
  document.documentElement.appendChild(bar)
  const msg = (t) => (document.getElementById("mm-msg").textContent = t)

  const use = document.createElement("button")
  use.id = "mm-use"
  use.textContent = T("Use this cover")
  document.documentElement.appendChild(use)

  // Biggest version of a store image, from its address.
  function best(img) {
    let src = img.currentSrc || img.src || ""
    if (img.srcset) {
      const c = img.srcset.split(",").map((s) => s.trim().split(/\s+/))
        .map(([u, w]) => [u, parseFloat(w) || 0]).sort((a, b) => b[1] - a[1])[0]
      if (c && c[0]) src = new URL(c[0], location.href).href
    }
    try {  // Next.js image optimizer: /_next/image?url=<original>&w=…
      const u = new URL(src, location.href)
      if (u.pathname.endsWith("/_next/image") && u.searchParams.get("url")) src = new URL(u.searchParams.get("url"), location.href).href
    } catch {}
    return src
      .replace(/\/image_size\/\d+x\d+\//, "/image_size/1400x1400/")            // Beatport
      .replace(/\/image_size\/\{w\}x\{h\}\//, "/image_size/1400x1400/")
      .replace(/(bcbits\.com\/img\/a?\d+)_\d+\.(jpg|png)/, "$1_10.jpg")         // Bandcamp
      .replace(/(junodownload\.com)\/\d+\/(CS[\w-]+?)(?:-BIG)?\.jpg/, "$1/full/$2-BIG.jpg") // Juno
  }

  let target = null
  const MIN = 40
  document.addEventListener("mouseover", (e) => {
    const img = e.target.closest && e.target.closest("img")
    if (!img || img === target) return
    const r = img.getBoundingClientRect()
    if (r.width < MIN || r.height < MIN) return
    if (target) target.classList.remove("mm-hover")
    target = img
    img.classList.add("mm-hover")
    use.style.display = "block"
    use.style.left = Math.max(6, r.left + r.width / 2 - 80) + "px"
    use.style.top = Math.max(56, r.top + r.height / 2 - 16) + "px"
  }, true)
  window.addEventListener("scroll", () => { use.style.display = "none"; target && target.classList.remove("mm-hover"); target = null }, true)

  function api() {
    return new Promise((ok) => {
      if (window.pywebview && window.pywebview.api && window.pywebview.api.pick) return ok(window.pywebview.api)
      window.addEventListener("pywebviewready", () => ok(window.pywebview.api), { once: true })
    })
  }

  use.addEventListener("mouseover", (e) => e.stopPropagation(), true)
  use.addEventListener("click", async (e) => {
    e.preventDefault(); e.stopPropagation()
    if (!target) return
    const url = best(target)
    msg(T("Downloading the cover…"))
    try {
      const r = await (await api()).pick(url, location.href, target.alt || document.title)
      if (r && r.ok) msg(T("Cover {size} ready ✓ · you'll find it in the cratefreak preview", { size: r.size }))
      else msg(T("Can't use it: {error} · try a larger image", { error: (r && r.error) || T("error") }))
    } catch (err) { msg(T("Error: {error}", { error: err })) }
  }, true)

  document.getElementById("mm-close").addEventListener("click", async () => (await api()).close())

  // ---- "Update data from Beatport": every field of the track comes from its page.
  // The user opens the right track; the button reads that page (as the window shows it)
  // and sends it to the app. Beatport changes page without reloading: the page is read
  // again at the click, so it is always the one on screen.
  if (window.__mmMode !== "meta") return
  use.remove()
  const take = document.createElement("button")
  take.id = "mm-take"
  take.textContent = T("Use this track's data")
  take.style.cssText = "all:unset;cursor:pointer;padding:5px 12px;border-radius:999px;background:#EDEDED;color:#0E0E10;font-weight:600"
  bar.insertBefore(take, document.getElementById("mm-close"))
  let info = null
  const onTrack = () => /\/track\//.test(location.pathname)
  function hint() {
    if (!info) return
    const who = info.total > 1 ? T("Track {n} of {total}: ", { n: info.n, total: info.total }) : ""
    msg(onTrack() ? T("cratefreak · {who}{track} · is this the right track?", { who, track: info.track })
                  : T("cratefreak · {who}{track} · open the right track on {source}", { who, track: info.track, source: info.source }))
    take.style.opacity = onTrack() ? "1" : ".45"
    take.style.pointerEvents = onTrack() ? "auto" : "none"
  }
  api().then(async (a) => { info = await a.info(); hint() })
  let last = location.href
  setInterval(() => { if (location.href !== last) { last = location.href; hint() } }, 400)
  take.addEventListener("click", async (e) => {
    e.preventDefault(); e.stopPropagation()
    take.style.pointerEvents = "none"
    msg(T("Reading the track data…"))
    try {
      const html = await (await fetch(location.href, { credentials: "include" })).text()
      const r = await (await api()).pick_track(html, location.href)
      if (r && r.ok) msg(r.next ? T("Data of “{what}” ready ✓ · on to the next track…", { what: r.what })
                                : T("Data of “{what}” ready ✓ · you'll find it in the cratefreak preview", { what: r.what }))
      else msg(T("Can't read it: {error}", { error: (r && r.error) || T("error") }))
    } catch (err) { msg(T("Error: {error}", { error: err })) }
    take.style.pointerEvents = "auto"
  }, true)
})()
