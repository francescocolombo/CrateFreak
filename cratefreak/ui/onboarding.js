// The first start: six scenes on one stage. A folder is dropped and its tracks come out, one of them is cleaned
// and completed, all are written, put in their folders, and go back into the folder that asks for yours. The same
// cards stay on stage from one scene to the next, so each step follows from the last.
//
// Everything on stage is an example: nothing is read, searched or written. Movements are CSS transitions
// between states (data-scene on the root and a few classes), so going on or back never waits for one to end.
import { T, Tn } from "./i18n.js"
import { icon } from "./icons.js"
import { animateDisc, animateLogo } from "./logo.js"

const TRACKS = [
  { artist: "Tessa Orrin", title: "Tessa Orrin - Glasshouse", clean: "Glasshouse", cover: "onboarding/1.jpg", genre: "Techno", label: "Paper Tiger", year: "2024", fixes: 3 },
  { artist: "MARLOW & Finch", title: "Night Bus (Dub)", clean: "Night Bus (Dub)", cleanArtist: "Marlow & Finch", cover: "onboarding/2.jpg", genre: "Dub", label: "Night Desk", year: "2025", fixes: 2 },
  { artist: "Nora Vale", title: "Low Tide  (Extended Mix) [www.promo-pool.net]", clean: "Low Tide (Extended Mix)", cover: "onboarding/0.jpg", genre: "Deep House", label: "Harbour Wax", year: "2025", bare: true, fixes: 5 },
  { artist: "Nora Vale", title: "Halogen", clean: "Halogen", cover: "onboarding/3.jpg", genre: "Techno", label: "Night Desk", year: "2024", fixes: 1 },
  { artist: "Tessa Orrin", title: "Slow Signal", clean: "Slow Signal", cover: "onboarding/4.jpg", genre: "Deep House", label: "Harbour Wax", year: "2023", fixes: 0 },
]
const HERO = 2, ROW = 68, HEAD = 52
const DIR = 36, SLOT = 42, INDENT = 20   // Organize: a folder, a track in it, how far in it sits
const INSIDE = "translate(208px, 176px)"  // a row with its cover hidden behind the big folder
/** Where folders and tracks go when organized by `field`: { dirs: [{ name, count, y }], y: [one for each track] } */
function shelves(field) {
  const value = (t) => (field === "artist" && t.cleanArtist) || t[field]
  const dirs = [], y = []
  let top = HEAD + 6
  for (const name of [...new Set(TRACKS.map((t) => value(t)))].sort()) {
    const inside = TRACKS.flatMap((t, i) => (value(t) === name ? [i] : []))
    dirs.push({ name, count: inside.length, y: top })
    inside.forEach((i, n) => { y[i] = top + DIR + SLOT * n + (SLOT - ROW) / 2 })
    top += DIR + SLOT * inside.length
  }
  return { dirs, y }
}
const SHELVES = { genre: shelves("genre"), artist: shelves("artist"), label: shelves("label"), year: shelves("year") }
const FOUND = 3                          // cover, album and year, added by the search
const KEYS = { camelot: "8A", openkey: "1m", musical: "Am" }
const SOURCES = ["Beatport", "Apple Music", "Deezer", "MusicBrainz"]

/** Fills `root` and starts.
 *  brand    the app's own logo, where this one comes to rest
 *  news     { version, items } of the last scene, if any
 *  notation the key notation in use; setKey(notation) when another one is chosen
 *  drop()   whether a folder can be dropped on the window: known only once the window is ready
 *  choose() asks for a folder and returns it, or nothing; done(folder) when the introduction is over */
export function startOnboarding(root, { brand, news, notation, drop, calm, choose, setKey, done }) {
  const FIELDS = [
    ["title", T("Title"), "Low Tide  (Extended Mix) [www.promo-pool.net]", "Low Tide (Extended Mix)"],
    ["label", T("Label"), "harbour wax", "Harbour Wax"],
    ["genre", T("Genre"), "deep house", "Deep House"],
    ["bpm", "BPM", "122.00", "122"],
    ["key", "Key", "A minor", KEYS[notation] || KEYS.camelot],
  ]
  const SCENES = [
    null,
    { title: T("Start with a folder"),
      text: T("Drag it into the window and find out which tracks could use some work."),
      note: T("Your files stay right where you keep them.") },
    { title: T("Look before you tag"),
      text: T("Green is what you'll get, crossed out is what you have. Liked it better before? Keep it."),
      note: T("Click an arrow to keep the original, and pick how you like your keys.") },
    { title: T("No cover? cratefreak goes looking"),
      text: T("It checks the stores while you get on with things. Add the album and year whenever you like, from the store you prefer."),
      note: T("It only fills in the blanks.") },
    { title: T("You have the last word"),
      text: T("Your files only change when you press Apply. Second thoughts? ⌘Z brings them back."),
      note: T("Go on, press it. This one is just for practice.") },
    { title: T("A place for every track"),
      text: T("By artist, by genre, by label: you choose, Organize takes care of the folders. And you see where each track goes before anything happens."),
      note: T("It makes a copy. If you'd rather move the files, just say so.") },
    { title: T("Now, your music"),
      text: T("Start with your latest downloads. A few tracks are all it takes to get the hang of it."),
      note: "" },
  ]
  const ORGANIZE = 5, LAST = SCENES.length - 1

  root.innerHTML = `
    <div class="ob-field"></div>
    <div class="ob-logo" aria-hidden="true"></div>
    <div class="ob-hello">
      <h1>${T("All your tracks, fixed.")}</h1>
      <div class="ob-hello-go">
        <ui-button><button type="button" data-variant="solid" data-go="next">${T("Take a look")}</button></ui-button>
        <button type="button" class="ob-link" data-go="skip">${T("Skip")}</button>
      </div>
    </div>
    <section class="ob-copy">
      <div class="ob-text" aria-live="polite"></div>
      <nav class="ob-nav" aria-label="${T("Introduction")}">
        <ui-button><button type="button" data-go="back" aria-label="${T("Back")}">${icon("arrow-up", "ob-back")}</button></ui-button>
        <ol class="ob-dots" style="--step:0">${SCENES.slice(1).map((s, i) => `<li><button type="button" data-step="${i + 1}" aria-label="${s.title}"></button></li>`).join("")}</ol>
        <button type="button" class="ob-link" data-go="skip">${T("Skip")}</button>
        <ui-button><button type="button" data-variant="solid" data-go="next" class="ob-next"><span>${T("Continue")}</span><span>${T("Choose folder…")}</span></button></ui-button>
      </nav>
    </section>
    <div class="ob-stage"><div class="ob-set">
      <div class="ob-card">
        <header class="ob-head">${icon("folder")}<span class="ob-where">${[T("To sort"), T("My music")].map((name) => `<span><strong>${name}</strong> <span class="muted">${Tn(TRACKS.length, "{n} track", "{n} tracks")}</span></span>`).join("")}</span></header>
        ${Object.entries(SHELVES).map(([field, { dirs }]) => dirs.map((d, i) => `
          <div class="ob-dir" data-by="${field}" style="top:${d.y}px;--i:${i}">${icon("folder")}<b>${d.name}</b><span class="badge secondary">${d.count}</span></div>`).join("")).join("")}
        ${TRACKS.map((t, i) => `
          <div class="ob-row${i === HERO ? " hero" : ""}" data-i="${i}">
            <span class="ob-thumb"><span class="nocover"></span><img src="${t.cover}" alt=""></span>
            <span class="ob-names"><b><span class="was">${t.title}</span><span class="now">${t.clean}</span></b>
              <small class="muted"><span class="was">${t.artist}</span><span class="now">${t.cleanArtist || t.artist}</span></small></span>
            <span class="ob-count"><span class="badge"></span>${icon("check-check", "ok")}</span>
          </div>`).join("")}
        <div class="ob-fields">${FIELDS.map(([id, name, was, now], i) => `
          <div class="ob-line" data-field="${id}" style="--i:${i}">
            <span class="muted">${name}</span>
            <span class="ob-value"><b>${now}</b><s>${was}</s></span>
            <button type="button" class="icon-btn" aria-pressed="false" aria-label="${T("Keep the original: {field}", { field: name })}">${icon("undo-2")}${icon("redo-2")}</button>
          </div>`).join("")}
        </div>
        <div class="ob-missing">
          <div class="ob-cover"><span class="nocover"></span><img src="${TRACKS[HERO].cover}" alt=""></div>
          <div class="ob-found">
            ${[["Album", "Low Tide EP"], [T("Year"), "2025"], [T("Genre"), "Deep House"]].map(([name, value], i) => `
              <div${i === 2 ? ' class="kept"' : ` style="--i:${i}"`}><span class="muted">${name}</span><b><i>${T("empty")}</i><span>${value}</span></b>
              <small class="muted">${i === 2 ? T("already there: stays as it is") : T("from {source}", { source: "Apple Music" })}</small></div>`).join("")}
          </div>
        </div>
        <footer class="ob-foot">
          <div data-for="1"><span class="ob-sum">${T("{n} to optimize", { n: 4 })}</span></div>
          <div data-for="2"><span class="muted">${T("Key notation")}</span>
            <ui-segmented-control class="ob-key" default-value="${KEYS[notation] ? notation : "camelot"}" aria-label="${T("Key notation")}">
              <ui-segmented-control-indicator></ui-segmented-control-indicator>
              <ui-segmented-control-item value="camelot">Camelot</ui-segmented-control-item>
              <ui-segmented-control-item value="openkey">Open Key</ui-segmented-control-item>
              <ui-segmented-control-item value="musical">${T("Musical")}</ui-segmented-control-item>
            </ui-segmented-control></div>
          <div data-for="3" class="ob-sources">${SOURCES.map((s) => `<span>${icon("check")}${s}</span>`).join("")}</div>
          <div data-for="4"><span class="ob-saved">${icon("check")}${T("Originals kept safe")}</span>
            <ui-button class="ob-undo"><button type="button" data-go="undo">${icon("undo-2")}${T("Undo")} ⌘Z</button></ui-button>
            <ui-button class="ob-apply"><button type="button" data-variant="solid" data-go="apply">${T("Apply")}</button></ui-button></div>
          <div data-for="5"><span class="muted">${T("Folders by")}</span>
            <ui-segmented-control class="ob-by" default-value="genre" aria-label="${T("Folders by")}">
              <ui-segmented-control-indicator></ui-segmented-control-indicator>
              <ui-segmented-control-item value="genre">${T("Genre")}</ui-segmented-control-item>
              <ui-segmented-control-item value="artist">${T("Artist")}</ui-segmented-control-item>
              <ui-segmented-control-item value="label">${T("Label")}</ui-segmented-control-item>
              <ui-segmented-control-item value="year">${T("Year")}</ui-segmented-control-item>
            </ui-segmented-control></div>
        </footer>
        <div class="ob-writing" role="status"><span class="ob-disc"></span><b>${T("Writing the changes…")}</b><span class="ob-bar"><i></i></span></div>
      </div>
      <div class="ob-drop"><span>${T("Drop your folder here")}</span></div>
      <div class="ob-folder" aria-hidden="true"><svg viewBox="0 0 200 160">
        <path class="back" d="M14 30a16 16 0 0 1 16-16h42c5 0 9 2 12 6l8 10h78a16 16 0 0 1 16 16v84a16 16 0 0 1-16 16H30a16 16 0 0 1-16-16Z"/>
        <path class="sheet" d="M34 40h132a8 8 0 0 1 8 8v60H26V48a8 8 0 0 1 8-8Z"/>
        <path class="front" d="M10 66a12 12 0 0 1 12-12h156a12 12 0 0 1 12 12l-6 66a16 16 0 0 1-16 14H32a16 16 0 0 1-16-14Z"/>
      </svg><svg class="ob-hand" viewBox="0 0 24 24"><path d="M5 2.5v16.2l4.3-4 2.7 6.2 2.9-1.2-2.7-6.1h5.9z"/></svg></div>
      <button type="button" class="ob-pick" data-go="next" tabindex="-1" aria-hidden="true"></button>
    </div></div>`

  const $ = (s) => root.querySelector(s), $$ = (s) => [...root.querySelectorAll(s)]
  const stage = $(".ob-stage"), set = $(".ob-set"), rows = $$(".ob-row"), logoBox = $(".ob-logo")
  let scene = 0, timers = [], over = false, applied = false, by = "genre"
  const disc = animateDisc($(".ob-disc"), 44, calm)
  const later = (ms, f) => timers.push(setTimeout(f, calm() ? Math.min(ms, 60) : ms))
  const stop = () => { timers.forEach(clearTimeout); timers = [] }

  // ---------------------------------------------------------------- places

  function fit() {
    const w = stage.clientWidth, h = stage.clientHeight
    set.style.scale = Math.min(1.25, (w - 32) / 540, (h - 32) / 500)
  }
  // The big logo of the welcome lines up with the words; at the end it lands exactly on the app's own
  function placeLogo() {
    const box = root.getBoundingClientRect(), to = brand.getBoundingClientRect(), wide = logoBox.offsetWidth, high = logoBox.offsetHeight
    const x = over ? to.left - box.left : parseFloat(getComputedStyle($(".ob-copy")).paddingLeft), y = over ? to.top - box.top : 24
    logoBox.style.transform = scene || over
      ? `translate(${x}px, ${y}px) scale(${to.width / wide})`
      : `translate(${(box.width - wide) / 2}px, ${box.height * 0.42 - high}px)`
  }
  const sized = new ResizeObserver(() => { root.classList.add("still"); fit(); placeLogo(); void root.offsetWidth; root.classList.remove("still") })

  let settle = 0
  function placeRows() {
    const inside = root.classList.contains("packed"), alone = scene === 2 || scene === 3, sorted = scene === ORGANIZE
    const order = sorted ? SHELVES[by].y.map((y) => SHELVES[by].y.filter((o) => o < y).length) : rows.map((_, i) => i)
    rows.forEach((row, i) => {
      const y = alone ? (i === HERO ? 0 : i < HERO ? i - 0.35 : i + 0.35) : i
      const to = inside ? INSIDE : sorted ? `translate(${INDENT}px, ${SHELVES[by].y[i]}px)` : `translate(0px, ${HEAD + ROW * y}px)`
      // on the way to a folder only the cover is seen: names crossing each other cannot be read
      row.classList.toggle("moving", sorted && row.style.transform !== to)
      row.style.setProperty("--d", order[i])
      row.style.transform = to
      row.classList.toggle("gone", alone && i !== HERO)
    })
    clearTimeout(settle)
    settle = setTimeout(() => rows.forEach((row) => row.classList.remove("moving")), 380)
    $$(".ob-dir").forEach((d) => d.classList.toggle("on", scene === ORGANIZE && d.dataset.by === by))
  }

  // ---------------------------------------------------------------- what is on stage

  const fixes = (i) => TRACKS[i].fixes + (i === HERO && scene > 3 ? FOUND : 0) - (i === HERO ? $$(".ob-line.kept").length : 0)
  function count() {
    rows.forEach((row, i) => {
      const n = fixes(i)
      row.querySelector(".badge").textContent = n
      row.classList.toggle("clean", row.classList.contains("done") || !n)
    })
  }
  function setApplied(on) {
    applied = on
    root.classList.toggle("applied", on)
    rows.forEach((row) => { row.classList.toggle("done", on); row.classList.remove("busy") })
    count()
  }
  // the focus moves with the scenes, its ring shows only to who is using the keyboard
  const quiet = () => ({ preventScroll: true, focusVisible: document.documentElement.dataset.input === "keyboard" })
  const act = (name) => { root.dataset.act = name }

  // Each one starts from what the scene before left on stage
  const enter = {
    1(from) {
      if (from || calm()) return
      // a hand drops the folder, the folder opens and its tracks come out into the list
      root.classList.add("closed", "packed")
      placeRows()
      rows.forEach((row) => row.classList.remove("read"))
      act("away")
      later(520, () => act("carry"))
      later(1330, () => act("drop"))
      later(1460, () => act("open"))
      later(1600, () => root.classList.remove("closed"))
      later(1720, () => { root.classList.remove("packed"); placeRows() })
      later(2060, () => act(""))
      rows.forEach((row, i) => later(2420 + i * 90, () => row.classList.add("read")))
    },
    2(from) {
      if (from > 2) return
      // first the track as it is, then each field is crossed out and written well
      root.classList.remove("cleaned")
      later(900, () => root.classList.add("cleaned", "cleaning"))
      later(1700, () => root.classList.remove("cleaning"))
    },
    3() {
      const chips = $$(".ob-sources span")
      root.classList.remove("found")
      chips.forEach((c) => { c.className = "" })
      later(560, () => { chips[0].className = "asked"; root.classList.add("searching") })
      later(1310, () => { chips[0].className = "none"; chips[1].className = "asked" })
      later(2060, () => { chips[1].className = "yes"; root.classList.remove("searching"); root.classList.add("found") })
    },
    4() { setApplied(false) },
    5() { setApplied(true) },              // Organize reads what Apply has written
    6() { act("open"); later(420, () => act("")) },
  }

  function show(next) {
    if (over || next === scene || next < 0 || next > LAST) return
    const from = scene
    stop()
    disc.spin(false, true)
    root.classList.remove("closed", "writing", "searching", "cleaning")
    act("")
    if (next < 4) setApplied(false)
    rows.forEach((r) => r.classList.add("read"))
    scene = next
    root.dataset.scene = scene
    root.style.setProperty("--way", next > from ? 1 : -1)
    root.classList.toggle("packed", scene === LAST)
    root.classList.add("cleaned")
    root.classList.toggle("found", scene > 3)
    root.classList.toggle("nodrop", !drop())
    placeLogo()
    placeRows()
    enter[scene]?.(from)
    count()
    if (scene) speak(from)
    $$(".ob-dots button").forEach((b) => (+b.dataset.step === scene ? b.setAttribute("aria-current", "step") : b.removeAttribute("aria-current")))
    $(".ob-dots").style.setProperty("--step", Math.max(0, scene - 1))
    guard()
    if (!from || document.activeElement === document.body || document.activeElement?.closest("[inert]")) $(".ob-next").focus(quiet())
    if (!scene) $(".ob-hello [data-go=next]").focus(quiet())
  }
  // Only what is in sight can be reached with the keyboard
  function guard() {
    $(".ob-hello").inert = scene > 0
    $(".ob-copy").inert = !scene
    $(".ob-fields").inert = scene !== 2
    $$(".ob-foot > div").forEach((d) => { d.inert = +d.dataset.for !== scene })
    $(".ob-undo").inert = !applied
    $(".ob-apply").inert = applied
    // one main button at a time: while there is something to apply, it is Apply
    $(".ob-next").dataset.variant = scene === 4 && !applied ? "outline" : "solid"
  }
  function speak(from) {
    const box = $(".ob-text"), old = box.querySelectorAll("article:not(.out)"), s = SCENES[scene]
    old.forEach((a) => { a.classList.add("out"); a.inert = true; setTimeout(() => a.remove(), 200) })
    const a = document.createElement("article")
    a.innerHTML = `<h2>${s.title}</h2><p>${s.text}</p>` + (s.note ? `<p class="ob-note muted">${s.note}</p>` : "")
    if (scene === LAST && news) {
      a.insertAdjacentHTML("beforeend", `<ui-collapsible class="ob-news"><ui-collapsible-trigger><button type="button">${T("What's new in {version}", { version: news.version })}${icon("chevron-down")}</button></ui-collapsible-trigger>
        <ui-collapsible-panel hidden><ul>${news.items.map((i) => `<li></li>`).join("")}</ul></ui-collapsible-panel></ui-collapsible>`)
      a.querySelectorAll("li").forEach((li, i) => { li.textContent = news.items[i] })
    }
    a.style.setProperty("--wait", from ? "90ms" : "420ms")
    box.append(a)
  }

  // ---------------------------------------------------------------- what you can try

  function apply() {
    if (applied || root.classList.contains("writing")) return
    stop()
    root.classList.add("writing")
    disc.spin(true)
    rows.forEach((row, i) => {
      later(180 + i * 300, () => row.classList.add("busy"))
      later(480 + i * 300, () => { row.classList.remove("busy"); row.classList.add("done"); count() })
    })
    later(1780, () => { disc.spin(false, true); setApplied(true) })
    later(2420, () => { root.classList.remove("writing"); guard(); $("[data-go=undo]").focus(quiet()) })
  }
  function undo() {
    if (!applied || root.classList.contains("writing")) return
    setApplied(false)
    guard()
    $("[data-go=apply]").focus(quiet())
  }
  function finish(folder) {
    if (over) return
    over = true
    brand.style.visibility = "hidden"
    stop()
    clearTimeout(settle)
    placeLogo()
    root.classList.add("leaving")
    root.inert = true
    setTimeout(() => { sized.disconnect(); brand.style.visibility = ""; root.replaceChildren(); root.hidden = true; done(folder) }, calm() ? 220 : 680)
  }
  async function next() {
    if (scene < LAST) return show(scene + 1)
    const folder = await choose()
    if (folder) finish(folder)
  }
  // The keys stay in here: the app underneath has its own ⌘Z, arrows and space bar
  root.onkeydown = (e) => {
    e.stopPropagation()
    if (e.defaultPrevented || e.altKey || e.ctrlKey) return
    if (e.metaKey) { if (e.key.toLowerCase() === "z" && !e.shiftKey && scene === 4) { e.preventDefault(); undo() } return }
    if (e.target.closest?.("ui-segmented-control")) return
    if (e.key === "ArrowRight" && scene < LAST) show(scene + 1)
    if (e.key === "ArrowLeft") show(scene - 1)
  }
  root.onclick = (e) => {
    const b = e.target.closest("button")
    if (!b) return
    if (b.dataset.step) return show(+b.dataset.step)
    const go = { next, back: () => show(scene - 1), skip: () => finish(), apply, undo }[b.dataset.go]
    if (go) return go()
    const line = b.closest(".ob-line")
    if (line) {
      b.setAttribute("aria-pressed", line.classList.toggle("kept"))
      count()
    }
  }
  $(".ob-key").addEventListener("valuechange", (e) => {
    if (!KEYS[e.detail.value]) return
    $("[data-field=key] b").textContent = KEYS[e.detail.value]
    setKey(e.detail.value)
  })

  $(".ob-by").addEventListener("valuechange", (e) => {
    if (!SHELVES[e.detail.value]) return
    by = e.detail.value
    placeRows()
  })

  // ---------------------------------------------------------------- start

  brand.style.visibility = "hidden"      // this logo stands in for the app's until it lands on it
  root.className = "ob still"
  root.tabIndex = -1                     // a click on an empty spot keeps the focus, and so the keys, in here
  root.hidden = false
  root.dataset.scene = 0
  root.inert = false
  count(); placeRows(); guard()
  fetch("brand-wide.svg").then((r) => r.text()).then((svg) => {
    logoBox.innerHTML = svg
    const logo = animateLogo(logoBox.firstElementChild, calm)
    sized.observe(root)
    fit(); placeLogo()
    void root.offsetWidth
    root.classList.remove("still")
    logo.start()
    root.classList.add("in")
    $(".ob-hello [data-go=next]").focus({ preventScroll: true, focusVisible: false })
  })
  return { finish }
}
