import { toast } from "./vendor/ui-sdk/web/toast.js"
import { icon, renderIcons } from "./icons.js"
import { T, Tn, collator, lang, languages, translatePage } from "./i18n.js"
import { animateDisc, animateLogo } from "./logo.js"
import { startOnboarding } from "./onboarding.js"
import { befriend } from "./friend.js"

// Asked before the page shows: the first start opens on the introduction, not on an empty list
const firstStart = await fetch("/api/intro").then((r) => r.json()).then((r) => r.show).catch(() => false)
translatePage()
renderIcons()
// Logo with the name: its colours follow light / dark mode; logo.js makes it move
let logo = null
const brandReady = fetch("brand-wide.svg").then((r) => r.text()).then((svg) => {
  $("brand").innerHTML = svg
  $("about-logo").innerHTML = svg            // Settings → About: the same logo, still
  logo = animateLogo($("brand").firstElementChild, () => calm.matches)
  if (!firstStart) logo.start()          // the introduction has its own
  $("brand").addEventListener("pointerenter", (e) => e.pointerType === "mouse" && logo.nudge())
}).catch(() => {})

const FIELDS = [
  ["artist", T("Artist")], ["title", T("Title")], ["remixer", "Remixer"], ["album", "Album"],
  ["album_artist", T("Album artist")], ["label", T("Label")], ["genre", T("Genre")],
  ["year", T("Year")], ["track", T("Track")], ["bpm", "BPM"], ["key", "Key"],
  ["catalog", T("Catalog")], ["isrc", "ISRC"], ["grouping", "Grouping"], ["comment", T("Comment")],
]
const LABEL = Object.fromEntries(FIELDS)
const $ = (id) => document.getElementById(id)
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c])

// Last input used, for app.css: what a key opens shows at once, without animation
for (const [type, by] of [["keydown", "keyboard"], ["pointerdown", "pointer"]]) {
  document.addEventListener(type, () => { document.documentElement.dataset.input = by }, { capture: true })
}
// Smooth scrolling only without "Reduce motion"
const calm = matchMedia("(prefers-reduced-motion: reduce)")
befriend($("thanks"), () => calm.matches || document.documentElement.dataset.input === "keyboard")
// The record alone, in the window that writes the files (Apply, Organize): it turns until the work is
// done, then smiles at once. With errors nobody smiles: a warning takes its place.
const disc = animateDisc($("prog-disc"), 44, () => calm.matches)
function progDisc(on, failed = false) {
  $("prog-mark").toggleAttribute("data-failed", failed)
  disc.spin(on, true)
}
const scrollMode = () => (calm.matches ? "auto" : "smooth")

// The selection is the one thing the right-hand panel works on: 0, 1 or many tracks.
let state = { tracks: [], folder: "", rules: [] }
let selected = new Set()
let anchor = null           // last clicked row, for ⇧-click ranges
let filter = "all"              // a folder always opens on the whole list
let lastResults = []
let common = {}             // field values shared by the selection (null = values differ)
let panelSeq = 0
let searchKey = ""          // selection the cover search boxes were filled for

const MIXED = "__mixed_values__"
const trackOf = (path) => state.tracks.find((t) => t.path === path)
// Selected paths in list order.
const sel = () => state.tracks.filter((t) => selected.has(t.path)).map((t) => t.path)
const selTracks = () => state.tracks.filter((t) => selected.has(t.path))

// Buttons are wrapped in <ui-button> / <ui-toolbar-button>: the wrapper owns the state.
function setEnabled(btn, on) {
  const host = btn.closest("ui-button, ui-toolbar-button")
  if (host) host.toggleAttribute("disabled", !on)
  else btn.disabled = !on
}
function setShown(btn, on) {
  ;(btn.closest("ui-tooltip-trigger") || btn.closest("ui-button") || btn).hidden = !on
}
// All the buttons share one tooltip (#tip): its text is the `payload` of the trigger around the button
const setTip = (btn, text) => btn.closest("ui-tooltip-trigger").setAttribute("payload", text)
const withTip = (text, button) => `<ui-tooltip-trigger for="tip" payload="${esc(text)}">${button}</ui-tooltip-trigger>`
$("tip").addEventListener("payloadchange", (e) => { $("tip-text").textContent = e.detail.value ?? "" })
const DIALOGS = "[role=dialog], [role=alertdialog]"
const dialogOpen = () => !!document.querySelector('[data-slot$="dialog-content"]:not([hidden])')

async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  })
  const j = await r.json()
  if (!r.ok || j.error) throw new Error(j.error || r.statusText)
  return j
}
const finish = (id, type, title, description, extra = {}) => toast.update(id, { type, title, description, ...extra })
// every action that changes the preview or the files is one step of the history: its toast offers Undo
// Settings → Backup (on unless switched off)
const backupOn = () => (state.rules || []).find((r) => r.key === "backup")?.on !== false
const undoAction = () => ({ action: { label: T("Undo"), onAction: () => { historyGo("undo", true) } } })
const fail = (e) => toast.error(T("Error"), { description: e.message })

// Settings are in force in the window at once, whatever the app is still working on: on a big folder a
// changed rule takes seconds to rebuild the preview. `unsaved` keeps each change over the answers of
// /api/state until one asked after the save arrives; an answer older than the one shown is dropped.
const unsaved = new Set()
let clock = 0, newestAsk = 0
let saving = Promise.resolve()               // one save at a time, in the order they were made
function putOptions(s, { rules = {}, ...rest }) {
  for (const x of s.rules) if (x.key in rules) x.on = rules[x.key]
  Object.assign(s, rest)
}
async function loadState(read = () => api("/api/state")) {
  const asked = ++clock
  const s = await read()
  if (asked < newestAsk) return
  newestAsk = asked
  for (const p of unsaved) {
    if (p.saved && p.saved < asked) unsaved.delete(p)
    else putOptions(s, p.options)
  }
  state = s
}
async function saveOptions(options) {
  const p = { options, saved: 0 }
  unsaved.add(p)
  putOptions(state, options)
  renderBackup()
  const save = saving.then(() => api("/api/options", options))
  saving = save.catch(() => {})
  try {
    await save
    p.saved = ++clock
  } catch (e) {
    unsaved.delete(p)
    await refresh().catch(() => {})          // back to what the app really has
    throw e
  }
}
function renderBackup() {
  for (const el of document.querySelectorAll(".backup-path")) el.textContent = state.backup
  $("backup-on").hidden = !backupOn()
  $("backup-off").hidden = backupOn()
}

async function refresh() {
  await loadState()
  renderFolder()
  renderUndo()
  renderOrgShown()
  renderBackup()
  renderRows()
  await renderPanel()
  watchCovers()
  // texts that list the {fields} of the interface language
  $("parse-fields").textContent = T("For files with empty tags but a tidy name, e.g. “03 - Artist - Title.mp3”: choose how the name is made and the fields go into the tags. It is the opposite of Settings → File name, which renames the file from the tags. Fields: {fields}.", { fields: state.parse_fields })
  $("tpl").placeholder = localizePattern("{track} - {artist} - {title}")
}

// Missing covers are looked up in the background (Apple Music, then Deezer):
// while that runs, the list and the panel follow the results.
let coverTimer = 0
const sig = (t) => (t ? [t.n_fix, t.cover_src, t.mtime, t.fix.join(), t.store, t.store_miss].join("|") : "")
const jobRunning = () => (state.cover_job && state.cover_job.running) || (state.meta_job && state.meta_job.running)
function watchCovers() {
  clearTimeout(coverTimer)
  if (jobRunning()) coverTimer = setTimeout(pollCovers, 1200)
}
// Only the tracks changed since `old`, put back in place; the whole state again if the
// folder changed in between (another scan, files added or gone).
async function stateSince(old) {
  const r = await api(`/api/state?since=${old.rev || 0}`)
  if (r.gen !== old.gen || r.count !== old.tracks.length) return api("/api/state")
  const fresh = new Map(r.tracks.map((t) => [t.path, t]))
  r.tracks = old.tracks.map((t) => fresh.get(t.path) || t)
  if (fresh.size && r.tracks.filter((t) => fresh.has(t.path)).length !== fresh.size) return api("/api/state")
  return r
}
async function pollCovers() {
  try {
    const before = new Map(state.tracks.map((t) => [t.path, sig(t)]))
    const metaWas = state.meta_job && state.meta_job.running
    await loadState(() => stateSince(state))
    renderRows()
    if (metaWas && !state.meta_job.running) metaFinished()
    const changed = state.tracks.some((t) => selected.has(t.path) && before.get(t.path) !== sig(t))
    // never wipe what you are typing in the tag form
    if (changed && !Object.keys(formChanges()).length) await renderPanel()
  } catch (e) { /* next round */ }
  watchCovers()
}

// ------------------------------------------------------------------ list

// A selected track stays in the list even when it stops matching the filter (e.g. you untick its
// last change in "To optimize"): it leaves when you select something else or change the filter.
let keepSelected = true
function visible() {
  const q = $("q").value.trim().toLowerCase()
  return state.tracks.filter((t) => {
    const kept = keepSelected && selected.has(t.path)
    if (!kept && filter === "todo" && !t.n_fix && !t.error) return false
    if (!kept && filter === "clean" && (t.n_fix || t.error)) return false
    if (!kept && filter === "dup" && !t.dup) return false
    if (!q) return true
    return [...Object.values(t.fields), t.rel].join(" ").toLowerCase().includes(q)
  })
}

// Columns of the list: the user picks them (saved in this Mac's app storage). Checkbox, cover
// and "Optimization" are always there; "Optimization" stays pinned while the others scroll.
const COLUMNS = [...FIELDS.map(([key, label]) => ({ key, label })),
  { key: "fmt", label: T("Type") }, { key: "file", label: T("File name") }]
const DEFAULT_COLUMNS = ["artist", "title", "genre", "fmt"]
let columns = (() => {
  try {
    const saved = JSON.parse(localStorage.getItem("cratefreak-columns") || "null")
    if (Array.isArray(saved)) return COLUMNS.map((c) => c.key).filter((k) => saved.includes(k))
  } catch {}
  return DEFAULT_COLUMNS
})()
// Column widths: drag the edge of a header (saved on this Mac). Sorting: click a header,
// once ascending, twice descending, a third time back to the folder order.
let colWidths = (() => { try { return JSON.parse(localStorage.getItem("cratefreak-colw") || "{}") || {} } catch { return {} } })()
let sort = (() => { try { return JSON.parse(localStorage.getItem("cratefreak-sort") || "null") } catch { return null } })()
function applyWidths() {
  let st = $("col-widths")
  if (!st) { st = document.createElement("style"); st.id = "col-widths"; document.head.appendChild(st) }
  st.textContent = Object.entries(colWidths).map(([k, w]) =>
    `.col-${k} { width: ${w}px; min-width: ${w}px; max-width: ${w}px; }`).join("\n")
}
function sortLabel(th, label) {
  const on = sort && sort.key === (th.dataset.sort || th.dataset.col)
  th.classList.toggle("sorted", !!on)
  th.setAttribute("aria-sort", on ? (sort.dir > 0 ? "ascending" : "descending") : "none")
  th.innerHTML = `<button type="button" class="th-in"><span class="th-label">${esc(label)}</span>` +
    `<span class="th-sort">${on ? icon(sort.dir > 0 ? "chevron-up" : "chevron-down") : ""}</span></button>` +
    (th.dataset.col ? '<span class="col-grip" aria-hidden="true"></span>' : "")
}
function renderHead() {
  const row = $("head-row")
  row.querySelectorAll("th[data-col]").forEach((th) => th.remove())
  const fix = row.querySelector(".c-fix")
  for (const c of COLUMNS.filter((c) => columns.includes(c.key))) {
    const th = document.createElement("th")
    th.dataset.col = c.key
    th.className = `col col-${c.key}`
    sortLabel(th, c.label)
    row.insertBefore(th, fix)
  }
  sortLabel(fix, T("Optimization"))
  applyWidths()
}
function sortValue(t, key) {
  if (key === "fix") return t.error ? 1e6 : t.n_fix || 0
  if (key === "fmt") return t.fmt || ""
  if (key === "file") return t.rel || ""
  const v = t.fields[key] || ""
  return ["bpm", "year", "track"].includes(key) && v !== "" && !isNaN(parseFloat(v)) ? parseFloat(v) : v
}
function sortRows(rows) {
  if (!sort) return rows
  return rows.map((t, i) => [t, i]).sort((a, b) => {
    const x = sortValue(a[0], sort.key), y = sortValue(b[0], sort.key)
    if (x === "" && y !== "") return 1                      // empty values always at the bottom
    if (y === "" && x !== "") return -1
    const c = typeof x === "number" && typeof y === "number" ? x - y : collator.compare(String(x), String(y))
    return c * sort.dir || a[1] - b[1]
  }).map(([t]) => t)
}
let resizing = false
$("head-row").addEventListener("pointerdown", (e) => {
  const grip = e.target.closest(".col-grip")
  if (!grip) return
  e.preventDefault(); e.stopPropagation()
  const th = grip.closest("th"), key = th.dataset.col
  const x0 = e.clientX, w0 = th.getBoundingClientRect().width
  resizing = true
  grip.setPointerCapture(e.pointerId)
  document.body.classList.add("col-resizing")
  const move = (ev) => { colWidths[key] = Math.max(48, Math.round(w0 + ev.clientX - x0)); applyWidths() }
  const up = () => {
    grip.removeEventListener("pointermove", move)
    document.body.classList.remove("col-resizing")
    localStorage.setItem("cratefreak-colw", JSON.stringify(colWidths))
    setTimeout(() => { resizing = false })
  }
  grip.addEventListener("pointermove", move)
  grip.addEventListener("pointerup", up, { once: true })
  grip.addEventListener("pointercancel", up, { once: true })
})
// double-click on the edge: back to the automatic width
$("head-row").addEventListener("dblclick", (e) => {
  const grip = e.target.closest(".col-grip")
  if (!grip) return
  delete colWidths[grip.closest("th").dataset.col]
  localStorage.setItem("cratefreak-colw", JSON.stringify(colWidths))
  applyWidths()
})
$("head-row").addEventListener("click", (e) => {
  const th = e.target.closest("th[data-col], th[data-sort]")
  if (!th || resizing || e.target.closest(".col-grip")) return
  const key = th.dataset.sort || th.dataset.col
  sort = !sort || sort.key !== key ? { key, dir: 1 } : sort.dir > 0 ? { key, dir: -1 } : null
  localStorage.setItem("cratefreak-sort", JSON.stringify(sort))
  const typed = e.target.closest(".th-in") === document.activeElement
  renderHead(); renderRows()
  // the header is drawn again: a sort made from the keyboard keeps the focus where it was
  if (typed) $("head-row").querySelector(`[data-sort="${key}"], [data-col="${key}"]`)?.querySelector(".th-in").focus({ focusVisible: e.detail === 0 })
})
function buildColumnMenu() {
  const list = $("cols-list")
  list.querySelectorAll("ui-menu-checkbox-item").forEach((i) => i.remove())
  for (const c of COLUMNS) {
    const item = document.createElement("ui-menu-checkbox-item")
    item.setAttribute("value", c.key)
    if (columns.includes(c.key)) item.setAttribute("default-checked", "")
    item.innerHTML = `<ui-menu-item-indicator keep-mounted>${icon("check")}</ui-menu-item-indicator>${esc(c.label)}`
    item.addEventListener("checkedchange", (e) => {
      const on = new Set(columns)
      e.detail.value ? on.add(c.key) : on.delete(c.key)
      columns = COLUMNS.map((x) => x.key).filter((k) => on.has(k))
      localStorage.setItem("cratefreak-columns", JSON.stringify(columns))
      renderHead(); renderRows()
    })
    list.appendChild(item)
  }
}
function listCell(t, key) {
  if (key === "fmt") return `<td class="col col-fmt">${esc(t.fmt.toUpperCase())}</td>`
  if (key === "file") return `<td class="col col-file mono" title="${esc(t.rel)}">${esc(t.rel)}</td>`
  const v = t.fields[key] || ""
  if (key === "title" && !v) return `<td class="col col-title" title="${esc(t.rel)}"><span class="muted">${esc(t.rel)}</span></td>`
  return `<td class="col col-${key}"${v.length > 24 ? ` title="${esc(v)}"` : ""}>${esc(v)}</td>`
}
function fixCell(t) {
  const mine = t.edited || (t.new_cover && !t.store_cover) || t.skipped ? `<span class="edited" title="${esc(T("Edited by you"))}">${icon("pencil")}</span>` : ""
  if (t.error) return `<td class="c-fix"><span class="fix-cell"><span class="fix-what err">${esc(T("unreadable"))}</span></span></td>`
  const ok = esc(T("Track optimized"))
  if (!t.n_fix) return `<td class="c-fix"><span class="fix-cell"><span class="ok" title="${ok}" aria-label="${ok}" role="img">${icon("check-check")}</span>${mine}</span></td>`
  return `<td class="c-fix"><span class="fix-cell"><span class="badge secondary" title="${esc(Tn(t.n_fix, "1 change", "{n} changes"))}">${t.n_fix}</span>` +
    `<span class="fix-what" title="${esc(t.fix.join(", "))}">${esc(t.fix.join(", "))}</span>${mine}</span></td>`
}

// "Duplicates" shows up in the filter only while the folder has duplicate tracks
function renderDupFilter() {
  const n = state.tracks.filter((t) => t.dup).length
  const groups = new Set(state.tracks.filter((t) => t.dup).map((t) => t.dup)).size
  $("filter-dup").hidden = !n
  $("filter-dup").innerHTML = `${esc(T("Duplicates"))}${n ? ` <span class="badge">${groups}</span>` : ""}`
  $("filter-dup").title = n ? Tn(groups, "1 track found more than once ({files} files)", "{n} tracks found more than once ({files} files)", { files: n }) : ""
  if (!n && filter === "dup") { filter = "all"; $("filter").value = "all" }
}

// how many tracks each filter shows, as a small badge in the filter itself
function renderFilterCounts() {
  const todo = state.tracks.filter((t) => t.n_fix || t.error).length
  const n = state.tracks.length
  for (const [id, label, count] of [["filter-all", T("All"), n], ["filter-todo", T("To optimize"), todo], ["filter-clean", T("Optimized"), n - todo]])
    $(id).innerHTML = `${esc(label)}${n ? ` <span class="badge">${count}</span>` : ""}`
}

function renderRows() {
  renderDupFilter()
  renderFilterCounts()
  let rows = sortRows(visible())
  // duplicates: the copies of each track one under the other
  if (filter === "dup") rows = rows.map((t, i) => [t, i]).sort((a, b) => (a[0].dup || 1e9) - (b[0].dup || 1e9) || a[1] - b[1]).map(([t]) => t)
  // What is selected is always what you see ticked: hidden rows leave the selection.
  const shown = new Set(rows.map((t) => t.path))
  selected = new Set([...selected].filter((p) => shown.has(p)))
  const todo = state.tracks.filter((t) => t.n_fix || t.error).length
  const job = state.cover_job || {}
  // floating summary at the bottom: never moves the layout
  $("status").hidden = !state.tracks.length
  // the number in bold: the text around it comes from the catalog, with the number in {n}
  const count = (text) => esc(text).replace(/\d+/, (m) => `<strong>${m}</strong>`)
  $("status").innerHTML = `<span>${count(Tn(state.tracks.length, "{n} track", "{n} tracks"))}</span>` +
    `<span>${count(T("{n} to optimize", { n: todo }))}</span><span>${count(Tn(selected.size, "{n} selected", "{n} selected"))}</span>` +
    (!job.running && job.error ? `<span class="job">${esc(T("Automatic covers: no connection"))}</span>` : "")
  renderJob()
  $("empty").hidden = state.tracks.length > 0
  listRows = rows
  renderWindow(true)
  fitColumns()
  renderApply()
  const all = $("sel-all")
  if (all.checked !== undefined) all.checked = rows.length > 0 && rows.every((t) => selected.has(t.path))
}

// The list draws only the rows in view (plus a margin): 10,000 tracks cost as much as 50.
// Two empty rows above and below keep the scroll bar as long as the whole list.
const OVERSCAN = 15
let listRows = []                   // the tracks of the list, in the order shown
let rowH = 49                       // measured on the first row drawn
let drawn = ""
const listBox = document.querySelector(".table-wrap")
const selLabel = esc(T("Select")), newCover = esc(T("New cover"))
function rowHtml(t, i) {
  return `
    <tr data-path="${esc(t.path)}" class="${selected.has(t.path) ? "on" : ""}${filter === "dup" && t.dup && t.dup !== listRows[i - 1]?.dup && i ? " dup-first" : ""}">
      <td class="c-sel"><ui-checkbox data-sel ${selected.has(t.path) ? "default-checked" : ""} aria-label="${selLabel}"><ui-checkbox-indicator aria-hidden="true"></ui-checkbox-indicator></ui-checkbox></td>
      <td class="c-art">${t.has_cover ? `<img loading="lazy" src="/api/cover?size=64&path=${encodeURIComponent(t.path)}&m=${t.mtime}" alt="">` : `<span class="nocover"></span>`}${t.new_cover ? `<span class="dot" title="${newCover}"></span>` : ""}</td>
      ${columns.map((k) => listCell(t, k)).join("")}
      ${fixCell(t)}
    </tr>`
}
function renderWindow(force = false) {
  const head = listBox.querySelector("thead").offsetHeight
  const top = Math.max(0, listBox.scrollTop - head)
  const start = Math.max(0, Math.floor(top / rowH) - OVERSCAN)
  const end = Math.min(listRows.length, Math.ceil((top + listBox.clientHeight) / rowH) + OVERSCAN)
  if (!force && drawn === `${start}:${end}`) return
  drawn = `${start}:${end}`
  const pad = (n) => n > 0 ? `<tr class="pad" aria-hidden="true"><td colspan="${columns.length + 3}" style="height: ${n * rowH}px"></td></tr>` : ""
  $("rows").innerHTML = pad(start) + listRows.slice(start, end).map((t, k) => rowHtml(t, start + k)).join("") + pad(listRows.length - end)
  const first = $("rows").querySelector("tr[data-path]")
  const h = first && first.getBoundingClientRect().height
  if (h && Math.abs(h - rowH) > 0.5) { rowH = h; renderWindow(true) }
}
listBox.addEventListener("scroll", () => requestAnimationFrame(() => renderWindow()), { passive: true })
new ResizeObserver(() => renderWindow()).observe(listBox)
// A track out of view: scroll to it, then its row exists.
function scrollToTrack(path) {
  const i = listRows.findIndex((t) => t.path === path)
  if (i < 0) return
  const head = listBox.querySelector("thead").offsetHeight
  const y = head + i * rowH
  if (y < listBox.scrollTop + head) listBox.scrollTop = y - head
  else {
    // the dock floats over the bottom of the list: the row has to end above it
    const bottom = Math.min(listBox.getBoundingClientRect().bottom, $("dock").getBoundingClientRect().top - 8)
    const room = bottom - listBox.getBoundingClientRect().top
    if (y + rowH > listBox.scrollTop + room) listBox.scrollTop = y + rowH - room
  }
  renderWindow()
}

// Only some rows are drawn, so the columns cannot size themselves to their content: they get
// the width of their longest value among all the tracks of the list, as before (a width you
// dragged wins).
const measureCtx = document.createElement("canvas").getContext("2d")
let fitted = ""
function fitColumns() {
  const row = $("rows").querySelector("tr[data-path]")
  if (!row) return
  const cells = [...row.children]
  const rules = []
  columns.forEach((k, ci) => {
    if (colWidths[k]) return
    const td = cells[ci + 2], cs = getComputedStyle(td)
    measureCtx.font = cs.font
    const max = parseFloat(cs.maxWidth) || 280
    let w = 0
    for (const t of listRows) {
      const v = k === "fmt" ? t.fmt.toUpperCase() : k === "file" ? t.rel : (t.fields[k] || (k === "title" ? t.rel : ""))
      if (v) w = Math.max(w, measureCtx.measureText(v).width)
      if (w >= max) break
    }
    const pad = parseFloat(cs.paddingLeft) + parseFloat(cs.paddingRight)
    rules.push(`#rows td.col-${k} { width: ${Math.ceil(Math.min(max, w + pad))}px; }`)
  })
  // "Ottimizzazione": the longest list of what to fix
  const fixTd = cells[cells.length - 1], what = fixTd.querySelector(".fix-what")
  if (what) {
    measureCtx.font = getComputedStyle(what).font
    let w = 0
    for (const t of listRows) if (t.n_fix) w = Math.max(w, measureCtx.measureText(t.fix.join(", ")).width)
    const cs = getComputedStyle(fixTd)
    // badge, gaps and the pencil mark beside the text
    const full = Math.min(240, Math.ceil(w + 18 + 8 + 24 + parseFloat(cs.paddingLeft) + parseFloat(cs.paddingRight)))
    rules.push(`#rows td.c-fix { width: ${full}px; }`)
  }
  const css = rules.join("\n")
  if (css === fitted) return
  fitted = css
  let st = $("col-fit")
  if (!st) { st = document.createElement("style"); st.id = "col-fit"; document.head.prepend(st) }
  st.textContent = css
}

// While a search runs (store data, Recognize by sound, covers) the dock shows what it is doing
// and how far it got, as a bar: it follows the 1.2 s polling of /api/state.
function renderJob() {
  renderMetaDialog()
  const m = state.meta_job || {}, c = state.cover_job || {}
  const j = m.running ? m : c.running ? c : null
  $("dock-job").hidden = !j
  logo?.spin(!!j && !inMetaDialog(j))       // behind a window that already says it, it stays still
  syncDock()
  if (!j) return
  const what = j === m ? (m.kind === "recognize" ? T("Recognizing tracks") : T("Looking for data on online stores")) : T("Looking for covers")
  $("dock-job-label").innerHTML = `${esc(what)} <span class="n">${j.done}/${j.total}</span>`
  $("dock-prog").value = j.total ? Math.round((j.done / j.total) * 100) : 0
}

// The dock is there only when it has something to do: a search running, or changes to write.
// Apply too: it slides in only when the selection has something to apply.
let applyReady = false
function syncDock() {
  const dock = $("dock"), slot = $("apply-slot")
  // with a folder open the dock stays: Freaky lives there, next to Apply
  const was = dock.hasAttribute("data-open"), open = applyReady || !$("dock-job").hidden || !!state?.tracks?.length
  $("apply").tabIndex = applyReady ? 0 : -1
  // Apply opens its space only inside a dock that is already there: when the dock rises
  // or goes down it keeps its final width, so it moves in one piece and never slides sideways
  if (open && !was) {
    dock.classList.add("settling")
    slot.classList.toggle("off", !applyReady)
    dock.offsetWidth                                   // apply the width before the rise starts
    dock.classList.remove("settling")
  } else if (open) slot.classList.toggle("off", !applyReady)
  dock.toggleAttribute("data-open", open)
}

// "Apply" works on the selection: one track = straight away, several = confirm first.
function renderApply() {
  const ready = selTracks().filter((t) => t.n_changes)
  setEnabled($("apply"), ready.length > 0)
  applyReady = ready.length > 0
  $("apply").textContent = selected.size > 1 && ready.length ? Tn(ready.length, "Apply to 1 track…", "Apply to {n} tracks…") : T("Apply")
  syncDock()
}

async function selectionChanged() {
  renderRows()
  await renderPanel()
}

// Click = only this track; ⌘/Ctrl-click = add or remove; ⇧-click = range (as in the Finder).
$("rows").addEventListener("click", (e) => {
  const tr = e.target.closest("tr")
  if (!tr || e.target.closest("ui-checkbox")) return
  const path = tr.dataset.path
  if (e.shiftKey && anchor) {
    const rows = visible().map((t) => t.path)
    const [a, b] = [rows.indexOf(anchor), rows.indexOf(path)].sort((x, y) => x - y)
    if (a >= 0) {
      if (!(e.metaKey || e.ctrlKey)) selected.clear()
      rows.slice(a, b + 1).forEach((p) => selected.add(p))
    }
  } else if (e.metaKey || e.ctrlKey) {
    selected.has(path) ? selected.delete(path) : selected.add(path)
    anchor = path
  } else {
    selected = new Set([path])
    anchor = path
  }
  selectionChanged().catch(fail)
})
$("rows").addEventListener("mousedown", (e) => { if (e.shiftKey) e.preventDefault() })   // no text selection on ⇧-click
$("rows").addEventListener("checkedchange", (e) => {
  const tr = e.target.closest("tr")
  if (!tr) return
  e.detail.value ? selected.add(tr.dataset.path) : selected.delete(tr.dataset.path)
  anchor = tr.dataset.path
  selectionChanged().catch(fail)
}, { capture: true })
$("sel-all").addEventListener("checkedchange", (e) => {
  for (const t of visible()) e.detail.value ? selected.add(t.path) : selected.delete(t.path)
  selectionChanged().catch(fail)
})
// ↑/↓ move the selection when the list has the focus of the page.
document.addEventListener("keydown", (e) => {
  if (!["ArrowUp", "ArrowDown"].includes(e.key) || e.target.closest(`input, textarea, ${DIALOGS}, ui-tabs, ui-segmented-control, ui-toolbar`)) return
  const rows = visible().map((t) => t.path)
  if (!rows.length) return
  const cur = anchor && rows.includes(anchor) ? rows.indexOf(anchor) : -1
  const next = Math.max(0, Math.min(rows.length - 1, cur + (e.key === "ArrowDown" ? 1 : -1)))
  e.preventDefault()
  anchor = rows[next]
  selected = new Set([anchor])
  selectionChanged().then(() => scrollToTrack(anchor)).catch(fail)
})
$("q").addEventListener("input", () => { markSearch(); selectionChanged().catch(fail) })

// Search and filters side by side. When the row is too narrow for a readable search field
// (MIN_SEARCH px next to the filters), the field folds into a magnifier button: a click opens it
// over the whole row and hides the filters, leaving the field folds it back and the filters return.
const MIN_SEARCH = 180
const filtersRow = document.querySelector(".filters")
let filtersW = 0                        // natural width of the filters, measured while they show
function fitSearch() {
  const seg = $("filter"), cols = $("cols-open")
  if (seg.offsetWidth) filtersW = seg.offsetWidth
  const cs = getComputedStyle(filtersRow)
  const inner = filtersRow.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight)
  const gap = parseFloat(cs.columnGap) || 0
  const compact = inner < MIN_SEARCH + filtersW + (cols?.offsetWidth || 32) + 2 * gap
  if (compact !== filtersRow.classList.contains("compact")) {
    filtersRow.classList.toggle("compact", compact)
    if (!compact) filtersRow.classList.remove("searching")
  }
}
function markSearch() {
  const on = !!$("q").value.trim()
  $("q-open").classList.toggle("on", on)
  setTip($("q-open"), on ? T("Search: «{text}»", { text: $("q").value.trim() }) : T("Search artist, title, file (⌘F)"))
}
function openSearch() {
  if (filtersRow.classList.contains("compact")) filtersRow.classList.add("searching")
  $("q").focus()
}
$("q-open").addEventListener("click", openSearch)
filtersRow.addEventListener("focusout", () => setTimeout(() => {
  if (!filtersRow.querySelector("ui-input.q-field").contains(document.activeElement)) filtersRow.classList.remove("searching")
}))
$("q").addEventListener("keydown", (e) => {
  if (e.key === "Escape" && filtersRow.classList.contains("searching")) { e.stopPropagation(); $("q").blur() }
})
document.addEventListener("keydown", (e) => {
  if (!(e.metaKey || e.ctrlKey) || e.altKey || e.key.toLowerCase() !== "f") return
  if (dialogOpen()) return
  e.preventDefault()
  openSearch()
})
new ResizeObserver(fitSearch).observe(filtersRow)
new ResizeObserver(fitSearch).observe($("filter"))
$("filter").addEventListener("valuechange", async (e) => {
  filter = e.detail.value
  keepSelected = false                  // a new filter shows exactly what it says
  try { await selectionChanged() } catch (err) { fail(err) } finally { keepSelected = true }
})

// ------------------------------------------------------------------ panel


async function renderPanel() {
  renderOrgShown()
  const seq = ++panelSeq
  const tracks = selTracks()
  const n = tracks.length
  $("panel-empty").hidden = n > 0
  $("panel-body").hidden = n === 0
  if (n === 0) { setPlayer(null); return renderEmptyPanel() }

  const one = n === 1 ? tracks[0] : null
  const paths = tracks.map((t) => t.path)
  const [plan, plans, selection] = await Promise.all([
    one ? api(`/api/plan?path=${encodeURIComponent(one.path)}`) : null,
    one ? null : api("/api/plans", { paths }),
    api("/api/selection", { paths }),
  ])
  if (seq !== panelSeq) return          // the selection changed meanwhile
  common = selection.fields

  const ready = tracks.filter((t) => t.n_changes)
  const total = ready.reduce((a, t) => a + t.n_changes, 0)
  const pending = tracks.filter((t) => t.pending).length
  const manual = tracks.filter((t) => t.edited || t.new_cover || t.skipped || t.store)

  // header
  if (one) {
    $("d-title").textContent = `${one.fields.artist || "?"} – ${one.fields.title || "?"}`
    $("d-file").hidden = true             // the file name is in the list; here only what matters
  } else {
    $("d-title").textContent = T("{n} tracks selected", { n })
    const who = common.artist ? common.artist : T("various artists")
    const what = common.album ? common.album : ""
    $("d-file").textContent = [who, what].filter(Boolean).join(" · ")
    $("d-file").classList.remove("mono")
    $("d-file").hidden = false
  }

  renderDupBox(one)

  // covers
  $("cov-cur").hidden = !one || !one.has_cover
  $("mosaic").hidden = !!one && one.has_cover
  if (one) {
    if (one.has_cover) $("cov-cur").src = `/api/cover?size=300&path=${encodeURIComponent(one.path)}&m=${one.mtime}`
    else {
      $("cov-cur").removeAttribute("src")
      $("mosaic").className = "mosaic m1"
      $("mosaic").innerHTML = `<span class="nocover big"></span>`
    }
  } else {
    const withCover = tracks.filter((t) => t.has_cover).slice(0, 4)
    $("mosaic").className = `mosaic m${Math.max(1, withCover.length)}`
    $("mosaic").innerHTML = withCover.map((t) => `<img src="/api/cover?size=150&path=${encodeURIComponent(t.path)}&m=${t.mtime}" alt="">`).join("")
      || '<span class="nocover big"></span>'
  }
  const src = new Set(tracks.map((t) => t.cover_src))
  // the side-by-side only when the image really changes (found or chosen), not for a JPEG conversion;
  // where it comes from, the size and the format are in the preview below
  const newFor = one ? (plan.cover_action === "replace" && (plan.cover_src || one.new_cover) ? one : null)
    : (src.size === 1 && tracks[0].new_cover ? tracks[0] : null)
  $("cov-new-fig").hidden = !newFor
  // "Current" only says something next to a new cover; on its own the image is enough.
  // It keeps its line, so the panel below does not jump when a new cover arrives
  const count = tracks.filter((t) => t.has_cover).length
  $("cov-cur-cap").style.visibility = one && one.has_cover && !newFor ? "hidden" : ""
  $("cov-cur-cap").textContent = one ? (one.has_cover ? T("Current") : T("None"))
    : newFor ? T("Current · {count} of {n} with a cover", { count, n }) : T("{count} of {n} with a cover", { count, n })
  if (newFor) {
    $("cov-new").src = `/api/cover?new=1&size=300&path=${encodeURIComponent(newFor.path)}&r=${Math.random()}`
    $("cov-new-cap").textContent = one ? T("New") : T("New for all")
  }

  renderStoreLine(one, plan, tracks)
  setPlayer(one)
  // "Update data from…": the source is chosen in the menu each time;
  // a source whose search already found all the selected tracks opens its window instead,
  // to choose another version by hand
  const searching = !!(state.meta_job && state.meta_job.running)
  $("fill-online-label").textContent = n > 1 ? T("Online ({n} tracks)", { n }) : "Online"
  for (const it of document.querySelectorAll("#fill-list [data-source]")) {
    const src = (state.meta_sources || []).find((x) => x.key === it.dataset.source)
    const done = src && tracks.length && tracks.every((t) => t.store === src.title)
    const note = it.querySelector("small")
    note.dataset.base ??= note.textContent
    note.textContent = done && src.auto_pick ? T("already found: choose by hand") : note.dataset.base
    it.toggleAttribute("disabled", searching)
  }
  $("recognize").hidden = !state.acoustid_key

  setShown($("reset"), manual.length > 0)
  $("reset-text").textContent = one ? T("Reset track") : Tn(manual.length, "Reset 1 track", "Reset {n} tracks")

  renderSheet(tracks, one ? { [one.path]: plan.changes } : plans.plans, plan)

  // cover tools
  $("cover-scope").textContent = one ? "" : T("The cover you choose goes to all {n} selected tracks (same EP or album).", { n })
  $("cover-scope").hidden = one
  // Search boxes: filled with the cleaned values for one track; empty for several (you choose
  // what to search). Only when the selection changes, so a refresh never wipes what you typed.
  const key = paths.join("\n")
  if (key !== searchKey) {
    searchKey = key
    // several tracks: the release they share (album artist / artist + album)
    $("s-artist").value = one ? plan.target.artist || "" : common.album_artist || common.artist || ""
    $("s-title").value = one ? plan.target.title || "" : common.album || ""
  }
  updateCoverButtons()
  if ($("tpl").value.trim()) tplPreview()
}

function renderEmptyPanel() {
  const todo = visible().filter((t) => t.n_fix).length
  if (!state.tracks.length) {
    $("pe-title").textContent = T("No folder chosen")
    $("pe-text").textContent = T("Choose a folder: here you will see the preview, the tags and the covers of the selected tracks.")
    $("pe-actions").hidden = true
    return
  }
  $("pe-title").textContent = T("No track selected")
  $("pe-text").textContent = T("Click a track to see and edit it. For several tracks at once tick them, or use ⌘-click and ⇧-click as in the Finder.")
  $("pe-actions").hidden = false
  setShown($("pe-todo"), todo > 0)
  $("pe-todo").textContent = Tn(todo, "Select the only track to optimize", "Select the {n} tracks to optimize")
  setEnabled($("pe-all"), visible().length > 0)
}
$("pe-todo").addEventListener("click", () => {
  selected = new Set(visible().filter((t) => t.n_fix).map((t) => t.path))
  selectionChanged().catch(fail)
})
$("pe-all").addEventListener("click", () => {
  selected = new Set(visible().map((t) => t.path))
  selectionChanged().catch(fail)
})

// ------------------------------------------------------------------ the track sheet
// One view, no "automatic" and "manual": every field shows the value it will have after Apply.
// A click on the value and you type it; ↺ keeps what the file has; a proposal left out stays
// under its field ("Proposed … · Use"). Same sheet for one track or many.

// spaces you would not see (leading, trailing, doubled) are shown as ␣
const cell = (v) => v ? esc(v).replace(/^ +| +$| {2,}/g, (m) => `<span class="sp">${"␣".repeat(m.length)}</span>`)
  : `<span class="muted">${esc(T("empty"))}</span>`
const muted = (text) => `<span class="muted">${esc(text)}</span>`
const shown = (v) => v === null || v === undefined ? muted(T("Mixed values"))
  : v ? cell(v) : '<span class="muted">—</span>'
const howMany = (n, total) => n < total ? T("{n} of {total} tracks", { n, total }) : n === 2 ? T("Both tracks") : T("All {n} tracks", { n })
const trackName = (t) => `${t.fields.artist || "?"} – ${t.fields.title || t.rel}`
const baseName = (p) => p.split("/").pop()

// who proposed a value: a small chip next to it, the whole action in its tooltip.
// The server says it in c.source: "auto", "freaky", "filename" or a store's name.
const SOURCE = { freaky: "freaky", filename: "filename", you: "you", auto: "auto", mixed: "mixed" }
function sourceOf(c) {
  if (c.source === "freaky") return SOURCE.freaky
  if (c.source === "filename") return SOURCE.filename
  if (c.manual) return SOURCE.you
  return c.source && c.source !== "auto" ? c.source : SOURCE.auto
}
const sourceName = (s) => ({ freaky: "Freaky", filename: T("File name"), you: T("You"), auto: "Auto", mixed: T("Mixed") })[s] ?? s

let sheet = { tracks: [], one: null, plan: null, groups: new Map() }
let editing = null           // {name, paths, start} while a value is being typed

// the same change (same key) across the selected tracks
function groupChanges(tracks, plans) {
  const groups = new Map()
  for (const t of tracks) {
    for (const c of plans[t.path] || []) {
      if (!groups.has(c.key)) groups.set(c.key, { key: c.key, category: c.category, what: c.what, rows: [] })
      groups.get(c.key).rows.push({ t, c })
    }
  }
  for (const g of groups.values()) {
    g.live = g.rows.filter((r) => !r.c.excluded)
    g.off = g.rows.filter((r) => r.c.excluded)
    g.on = g.live.length > 0
    g.pending = g.rows.every((r) => r.c.pending)
    g.first = (g.live[0] || g.rows[0]).c
    const pool = g.on ? g.live : g.rows
    g.same = pool.every((r) => r.c.before === g.first.before && r.c.after === g.first.after)
    const srcs = new Set(pool.map((r) => sourceOf(r.c)))
    g.source = srcs.size === 1 ? [...srcs][0] : SOURCE.mixed
    g.action = new Set(pool.map((r) => r.c.action)).size === 1 ? g.first.action : ""
  }
  return groups
}

function chip(g) {
  const ic = g.source === SOURCE.freaky ? icon("sparkles") : g.source === SOURCE.you ? icon("pencil") : ""
  const name = sourceName(g.source)
  return `<span class="src-chip ${g.source === SOURCE.auto ? "" : "strong"}" title="${esc(g.action || name)}">${ic}${esc(name)}</span>`
}
const keepBtn = (g, label) => withTip(T("Keep the original (as it is in the file)"), `<button type="button" class="icon-btn"
  data-keep="${esc(g.key)}" data-what="${esc(label)}" aria-label="${esc(T("Keep the original: {field}", { field: label }))}">${icon("undo-2")}</button>`)

// the line under a value: what it was, or what is proposed and left out
function notes(g, total, label) {
  const many = total > 1
  if (!g) return ""
  if (g.pending) {
    return g.on ? `<span class="f-note">${esc(g.first.action)}${many ? ` · ${howMany(g.live.length, total)}` : ""}</span>`
      : `<span class="f-note">${esc(T("Ignored"))} <button type="button" class="link-btn" data-use="${esc(g.key)}">${esc(T("Put back"))}</button></span>`
  }
  if (!g.on) {
    const v = g.same ? `<span class="f-prop">${cell(g.first.after)}</span>` : esc(T("mixed values"))
    const what = many ? Tn(g.off.length, "Proposed for 1 track", "Proposed for {n} tracks") : T("Proposed")
    return `<span class="f-note">${esc(what)}: ${v}${g.action ? ` · ${esc(g.action)}` : ""}
      <button type="button" class="link-btn" data-use="${esc(g.key)}">${esc(T("Use"))}</button></span>`
  }
  const why = g.source === SOURCE.auto && g.action ? ` · ${esc(g.action)}` : ""
  const back = g.off.length ? ` · ${esc(Tn(g.off.length, "1 kept as it was", "{n} kept as they were"))} <button type="button" class="link-btn" data-use="${esc(g.key)}">${esc(T("Use for all"))}</button>` : ""
  if (!many) return `<span class="f-note">${g.first.before ? `<s>${cell(g.first.before)}</s>` : esc(T("empty before"))}${why}</span>`
  return `<details class="f-tracks"><summary>${howMany(g.live.length, total)}${why}</summary>
    <table class="diff">${g.rows.map(({ t, c }) => `<tr class="${c.excluded ? "off" : ""}"><td class="g-track">${esc(trackName(t))}</td>
      <td class="before">${cell(c.before)}</td><td class="after">${c.pending ? "" : cell(c.after)}</td></tr>`).join("")}</table>
  </details>${back ? `<span class="f-note">${back.slice(3)}</span>` : ""}`
}

// one row: field | value (click to change) + note | chip and ↺
function row({ label, value, edit, g, total, toggle, empty, idle }) {
  const changed = g && g.on && !g.pending
  const cls = ["frow", changed ? "changed" : "", g && g.pending && g.on ? "pending" : "", toggle && g && !g.on ? "off" : ""].join(" ")
  const val = edit
    ? `<button type="button" class="f-edit" data-edit="${edit}" aria-label="${esc(T("Change {field}", { field: label }))}">${value}</button>`
    : `<span class="f-text">${value}</span>`
  let side = ""
  if (toggle && g) {
    side = `<ui-switch data-toggle="${esc(g.key)}" ${g.on ? "default-checked" : ""} aria-label="${esc(g.first.action)}"><ui-switch-thumb></ui-switch-thumb></ui-switch>`
  } else if (g && g.pending && g.on) {
    side = withTip(T("Ignore"), `<button type="button" class="icon-btn" data-ignore="${esc(g.key)}" aria-label="${esc(T("Ignore"))}">${icon("x")}</button>`)
  } else if (changed) side = chip(g) + keepBtn(g, label)
  else side = idle || ""
  return `<div class="${cls}"><span class="f-label">${esc(label)}</span>
    <div class="f-val">${val}${toggle ? "" : notes(g, total, label)}${empty || ""}</div><span class="f-side">${side}</span></div>`
}
// a switch row (tag version, junk fields, cover format): before → after, the action under it
const toggleRow = (g, total) => row({
  label: g.what, g, total, toggle: true,
  // a field that goes away is shown struck through; anything else as before → after
  value: !g.same ? muted(T("mixed values"))
    : g.first.after === "—" ? `<s class="gone">${cell(g.first.before)}</s>`
    : `${cell(g.first.before)} <span class="arrow">→</span> ${cell(g.first.after)}`,
  empty: `<span class="f-note">${esc(g.first.action)}${total > 1 ? ` · ${howMany(g.rows.length, total)}` : ""}</span>`,
})

function renderSheet(tracks, plans, plan) {
  const keep = captureEditor()
  const one = tracks.length === 1 ? tracks[0] : null
  const total = tracks.length
  const groups = groupChanges(tracks, plans)
  sheet = { tracks, one, plan, groups, fileName: one ? baseName(one.path) : "" }
  const of = (fn) => [...groups.values()].filter(fn)

  // Cover: a chosen or found image, the format fix, what is missing; a click opens the tools
  const covers = of((g) => g.category === "cover")
  const main = covers.find((g) => ["cover:new", "cover:remove", "cover:found"].includes(g.key))
  // the format fix is "Format"; junk image fields keep their own name
  const coverHtml = covers.filter((g) => g !== main && !g.key.startsWith("cover:"))
    .map((g) => toggleRow(g.key === "cover" ? { ...g, what: T("Format") } : g, total))
  const pend = covers.filter((g) => g.key === "cover:small" || g.key === "cover:missing")
  // "Stays as it is" only when nothing else is said about the cover
  const mainRow = !main && (coverHtml.length || pend.length) ? "" : row({
    label: T("Cover"), edit: "cover", g: main, total,
    value: main && main.on ? (main.same ? cell(main.first.after) : muted(T("mixed values")))
      : one ? (one.has_cover ? muted(T("Stays as it is")) : muted(T("None")))
      : muted(T("Stays as it is")),
  })
  $("cover-rows").innerHTML = mainRow + pend.map((g) => row({ label: T("Cover"), edit: "cover", g, total,
    value: g.key === "cover:small" ? esc(g.same ? T("Small: {size}", { size: g.first.before }) : T("Small")) : esc(T("None")) })).join("") + coverHtml.join("")

  // Metadata: every field, changed or not
  const vals = one ? plan.target : common
  $("meta-rows").innerHTML = FIELDS.map(([k, label]) => row({ label, edit: k, value: shown(vals[k]), g: groups.get(`field:${k}`), total })).join("")

  // ID tag and clean-up: switches
  const tags = of((g) => g.category === "tag" || (g.category === "meta" && g.key.startsWith("extra:") && !g.first.manual))
  $("tag-rows").innerHTML = tags.map((g) => toggleRow(g, total)).join("") || `<p class="muted none">${esc(T("Nothing to clean up."))}</p>`

  // File name: written by hand on one track; on many only what the pattern proposes
  const ren = groups.get("file:rename")
  $("file-rows").innerHTML = one
    ? row({ label: T("Name"), edit: "filename", g: ren, total, value: cell(ren && ren.on ? ren.first.after : sheet.fileName) })
    : ren ? row({ label: T("Name"), g: ren, total, value: ren.on ? muted(Tn(ren.live.length, "1 new name", "{n} new names")) : muted(T("They stay as they are")) })
    : `<p class="muted none">${esc(T("The file names stay as they are."))}</p>`

  // what Apply will do, in one line
  const live = of((g) => g.on && !g.pending)
  const n = live.reduce((a, g) => a + g.live.length, 0)
  // nothing to do: the same double check as the list; otherwise how many changes Apply will write
  const hint = $("sheet-hint")
  hint.classList.toggle("done", !n)
  const done = esc(one ? T("Track optimized") : T("All optimized"))
  hint.innerHTML = !n
    ? `<span class="ok" role="img" aria-label="${done}" title="${done}">${icon("check-check")}</span>`
    : esc(one ? Tn(n, "1 change to apply.", "{n} changes to apply.") : Tn(n, "1 change to apply on the {total} tracks.", "{n} changes to apply on the {total} tracks.", { total }))
  if (!one) hint.insertAdjacentHTML("beforeend", ` ${muted(T("What you type in a field applies to all of them."))}`)

  if (!$("cover-tools").hidden) openCoverTools(true, false)   // the new cover value stays marked as open
  renderExtras(one, plan, groups)
  if (keep && editing) openEditor(keep.name, keep)
}

// Other fields (one track): text items change with a click, any item can be emptied
function renderExtras(one, plan, groups) {
  $("s-raw").hidden = !one
  if (!one) return
  const extras = plan.extras || []
  $("raw-title").textContent = T("Other fields ({n})", { n: extras.length })
  $("extras").innerHTML = extras.map((x) => {
    const k = `extra:${x.key}`, g = groups.get(k)
    const mine = g && g.first.manual ? g : null
    const gone = g && g.on && g.first.after === "—"
    const value = mine && gone ? muted(T("Emptied"))
      : gone ? `<s class="gone">${cell(x.value)}</s>`
      : mine ? cell(mine.first.after) : cell(x.editable ? x.text : x.value)
    const clear = gone ? "" : withTip(T("Empty (the field is removed)"), `<button type="button" class="icon-btn" data-clear="${esc(k)}"
      aria-label="${esc(T("Empty {field}", { field: x.label }))}">${icon("eraser")}</button>`)
    return row({ label: x.label, value, g: mine, total: 1, edit: x.editable && !(mine && gone) ? esc(k) : null,
      idle: mine ? "" : clear, empty: gone && !mine ? `<span class="f-note">${esc(g.first.action)}</span>` : "" })
  }).join("") || `<p class="muted none">${esc(T("No extra fields."))}</p>`
}

// ------------------------------------------------------------------ typing in a field

const EDITABLE = () => [...FIELDS.map(([k]) => k), ...(sheet.one ? ["filename"] : [])]
function captureEditor() {
  const el = $("sheet").querySelector(".f-input")
  if (!el || !editing) return null
  const paths = sheet.tracks.map((t) => t.path).join("\n")
  if (paths !== editing.paths.join("\n")) { editing = null; return null }
  return { name: editing.name, value: el.value, s: el.selectionStart, e: el.selectionEnd, focus: document.activeElement === el }
}
function startValue(name) {
  if (name === "filename") return sheet.fileName
  if (name.startsWith("extra:")) {
    const g = sheet.groups.get(name)
    if (g && g.first.manual && g.on) return g.first.after === "—" ? "" : g.first.after
    return (sheet.plan.extras || []).find((x) => `extra:${x.key}` === name)?.text ?? ""
  }
  return sheet.one ? sheet.plan.target[name] ?? "" : common[name]
}
function openEditor(name, keep) {
  if (name === "cover") return openCoverTools($("cover-tools").hidden)
  const btn = $("sheet").querySelector(`[data-edit="${CSS.escape(name)}"]`)
  if (!btn) return
  const box = btn.closest(".f-val")
  const start = startValue(name)
  const mixed = start === null || start === undefined
  const v = keep ? keep.value : mixed ? "" : name === "filename" && sheet.plan && sheet.groups.get("file:rename")?.on
    ? sheet.groups.get("file:rename").first.after : start
  editing = { name, paths: sheet.tracks.map((t) => t.path), start: mixed ? null : v }
  const ph = mixed ? `placeholder="${esc(T("Mixed values"))}"` : ""
  const aria = `aria-label="${esc(name === "filename" ? T("File name") : LABEL[name] || name.slice(6))}"`
  const control = name === "comment"
    ? `<ui-textarea><textarea class="f-input" rows="2" ${ph} ${aria}>${esc(v)}</textarea></ui-textarea>`
    : AC_FIELDS.includes(name)
    // values already used in the library are suggested while you type ("hou" -> House)
    ? `<ui-autocomplete inline-complete default-value="${esc(v)}">
        <ui-autocomplete-input><input class="f-input" ${ph} ${aria} value="${esc(v)}" autocomplete="off" spellcheck="false" /></ui-autocomplete-input>
        <ui-autocomplete-content hidden><ui-autocomplete-list></ui-autocomplete-list></ui-autocomplete-content>
        <template><ui-autocomplete-item><ui-autocomplete-item-text></ui-autocomplete-item-text></ui-autocomplete-item></template>
      </ui-autocomplete>`
    : `<ui-input><input class="f-input" ${ph} ${aria} value="${esc(v)}" autocomplete="off" spellcheck="false" /></ui-input>`
  btn.hidden = true
  box.closest(".frow").classList.add("editing")
  box.insertAdjacentHTML("afterbegin", `<div class="f-editor">${control}</div>`)
  const el = box.querySelector(".f-input")
  if (AC_FIELDS.includes(name)) setSuggestions(el.closest("ui-autocomplete"), name)
  if (keep && !keep.focus) return
  el.focus()
  if (keep) el.setSelectionRange(keep.s, keep.e)
  // the file name like the Finder: the name is selected, the extension is not
  else if (name === "filename" && /\.[^.]+$/.test(el.value)) el.setSelectionRange(0, el.value.lastIndexOf("."))
  else el.select()
}
async function setSuggestions(ac, f) {
  await customElements.whenDefined("ui-autocomplete")
  if (!vocab._loaded) await loadVocab()
  // artists are shared between Artista, Artista album and Remixer
  ac.items = ["artist", "album_artist", "remixer"].includes(f)
    ? [...new Set([...(vocab[f] || []), ...(vocab.artist || []), ...(vocab.album_artist || []), ...(vocab.remixer || [])])]
    : vocab[f] || []
}
function closeEditor() {
  editing = null
  const row = $("sheet").querySelector(".frow.editing")
  if (!row) return
  row.classList.remove("editing")
  row.querySelector(".f-editor")?.remove()
  const b = row.querySelector(".f-edit")
  if (b) b.hidden = false
}
let committing = null
async function commitEdit(move = 0) {
  const ed = editing
  if (!ed) return
  const el = $("sheet").querySelector(".f-input")
  let v = el ? el.value : ed.start ?? ""
  if (el && AC_FIELDS.includes(ed.name)) v = snapValue(ed.name, v)
  const changed = ed.start === null ? v.trim() !== "" : v !== ed.start
  const next = move ? EDITABLE()[EDITABLE().indexOf(ed.name) + move] : null
  closeEditor()
  if (changed) {
    committing = api("/api/edit", { paths: ed.paths, fields: { [ed.name]: v } })
    try { await committing; await refresh() } catch (e) { fail(e) } finally { committing = null }
  }
  if (next && ed.paths.join("\n") === sheet.tracks.map((t) => t.path).join("\n")) openEditor(next)
}
function cancelEdit() {
  const name = editing?.name
  closeEditor()
  $("sheet").querySelector(`[data-edit="${CSS.escape(name)}"]`)?.focus()
}
const acOpen = (el) => {
  const c = el?.closest("ui-autocomplete")?.querySelector("ui-autocomplete-content")
  return !!c && !c.hidden && c.hasAttribute("data-open")
}
$("sheet").addEventListener("keydown", (e) => {
  const el = e.target.closest(".f-input")
  if (!el || !editing) return
  if (e.key === "Escape") {
    if (acOpen(el)) return                     // first Esc closes the suggestions
    e.preventDefault(); e.stopPropagation(); cancelEdit()
  } else if (e.key === "Enter" && !(el.tagName === "TEXTAREA" && e.shiftKey)) {
    e.preventDefault()
    setTimeout(() => commitEdit(0))            // after the suggestion picked with Enter is in the field
  } else if (e.key === "Tab") {
    e.preventDefault()
    setTimeout(() => commitEdit(e.shiftKey ? -1 : 1))
  }
})
$("sheet").addEventListener("focusout", (e) => {
  const el = e.target.closest(".f-input")
  if (!el || !editing) return
  // a click on a suggestion: the list takes the click, then the value is in the field
  setTimeout(() => {
    if (!editing || document.activeElement === el || acOpen(el)) return
    commitEdit(0)
  }, 120)
})
$("sheet").addEventListener("click", async (e) => {
  const b = e.target.closest("button")
  if (!b || !$("sheet").contains(b)) return
  const g = sheet.groups.get(b.dataset.keep || b.dataset.use || b.dataset.ignore)
  try {
    if (b.dataset.edit) return openEditor(b.dataset.edit)
    if (b.dataset.clear) {
      await api("/api/edit", { paths: [sheet.one.path], fields: { [b.dataset.clear]: "" } })
      return await refresh()
    }
    if (!g) return
    if (b.dataset.keep) await api("/api/keep", { paths: g.live.map((r) => r.t.path), key: g.key, what: b.dataset.what })
    else if (b.dataset.use) await api("/api/skip", { paths: g.off.map((r) => r.t.path), key: g.key, skip: false })
    else if (b.dataset.ignore) await api("/api/skip", { paths: g.rows.map((r) => r.t.path), key: g.key, skip: true })
    await refresh()
  } catch (err) { fail(err) }
})
// switches: Tag ID, junk fields, cover format
$("sheet").addEventListener("checkedchange", async (e) => {
  const g = sheet.groups.get(e.target.closest("[data-toggle]")?.dataset.toggle)
  if (!g) return
  try {
    await api("/api/skip", { paths: g.rows.map((r) => r.t.path), key: g.key, skip: !e.detail.value })
    await refresh()
  } catch (err) { fail(err) }
}, { capture: true })

// ------------------------------------------------------------------ suggestions while typing

const AC_FIELDS = ["artist", "album_artist", "remixer", "album", "label", "genre", "grouping"]
let vocab = {}
// same name written another way: case, accents, "&" / "and", punctuation (as "Make tracks consistent")
// and letters of every alphabet kept: name_key in rules.py does the same
const normKey = (s) => {
  const text = String(s || "")
  return text.normalize("NFKD").toLowerCase().replace(/&/g, " and ")
    .replace(/([a-z])[\u0300-\u036f]+/g, "$1").normalize("NFC").replace(/[^\p{L}\p{N}\p{M}]+/gu, "") || text.trim()
}
async function loadVocab() {
  try { vocab = await api("/api/values"); vocab._loaded = true } catch { /* no suggestions */ }
}
// "Magnetic": a value that differs from a known one only in how it is written becomes the known one
function snapValue(f, value) {
  if (!AC_FIELDS.includes(f) || !value.trim()) return value
  const pool = ["artist", "album_artist", "remixer"].includes(f)
    ? [...(vocab.artist || []), ...(vocab.album_artist || []), ...(vocab.remixer || [])] : vocab[f] || []
  const k = normKey(value)
  // MusicBrainz aliases of an artist ("Kerri 'Kaoz 6:23' Chandler") lead to its usual name
  const alias = pool === vocab[f] ? "" : Object.entries(vocab._aliases || {}).find(([a]) => normKey(a) === k)?.[1]
  return pool.find((x) => normKey(x) === k) || alias || value
}

// ------------------------------------------------------------------ cover tools, "Update data from…"

// the cover opens like any other field: a click on its value (or on the picture); a second click,
// the × or Esc close it
function openCoverTools(open = true, scroll = true) {
  $("cover-tools").hidden = !open
  $("s-cover").classList.toggle("editing", open)
  $("s-cover").querySelectorAll('[data-edit="cover"]').forEach((b) => b.setAttribute("aria-expanded", String(open)))
  if (open && scroll) requestAnimationFrame(() => $("s-cover").scrollIntoView({ block: "start", behavior: scrollMode() }))
}
$("cover-tools-close").addEventListener("click", () => {
  openCoverTools(false)
  $("s-cover").querySelector('[data-edit="cover"]')?.focus()
})
$("cover-tools").addEventListener("keydown", (e) => {
  if (e.key !== "Escape" || e.target.closest("input, [data-slot='input']")) return
  e.stopPropagation(); $("cover-tools-close").click()
})
for (const fig of ["cov-cur-fig", "cov-new-fig"]) {
  const el = $(fig)
  el.addEventListener("click", () => openCoverTools())
  el.addEventListener("dragover", (e) => { e.preventDefault(); el.classList.add("over") })
  el.addEventListener("dragleave", () => el.classList.remove("over"))
  el.addEventListener("drop", (e) => { e.preventDefault(); el.classList.remove("over"); dropped(e) })
}
$("cover-remove").addEventListener("click", async () => {
  const paths = sel()
  if (!paths.length) return
  try {
    await api("/api/cover_set", { paths, action: "remove" })
    await refresh()
    toast.success(Tn(paths.length, "Cover removed", "Cover removed from {n} tracks"),
      { description: T("It leaves the file with Apply."), ...undoAction() })
  } catch (e) { fail(e) }
})
$("fill-name").addEventListener("click", () => {
  $("from-name").hidden = false
  $("from-name").open = true
  requestAnimationFrame(() => { $("from-name").scrollIntoView({ block: "nearest", behavior: scrollMode() }); $("tpl").focus() })
})
$("from-name").addEventListener("toggle", () => { if (!$("from-name").open) $("from-name").hidden = true })

// ------------------------------------------------------------------ folder / settings

function renderFolder() {
  const f = state.folder || ""
  const parts = f.replace(/\/+$/, "").split("/")
  const name = parts.pop() || f
  const parent = parts.join("/").replace(/^\/Users\/[^/]+/, "~")
  $("folder-name").hidden = !f
  $("folder-name").title = f
  $("folder-name").innerHTML = f ? `<strong>${esc(name)}</strong><span class="muted">${esc(parent)}</span>` : ""
  setShown($("rescan"), !!f)
}

async function chooseFolder() {
  try { return (await api("/api/choose_folder", {})).folder }
  catch (e) { fail(e) }
}
$("pick").addEventListener("click", async () => {
  const folder = await chooseFolder()
  if (folder) scan(folder, false)
})
// Re-read the open folder (files changed by another app); edits not written yet are kept.
$("rescan").addEventListener("click", () => state.folder && scan(state.folder, true))

// A folder dropped on the window while the list is empty: it opens, as with "Choose folder…". The page
// never learns the path of what is dropped; the window does and hands it over (accept_folders in
// app.py). It shows the hint when it can: in the browser there is no such window, so nothing reacts.
window.folderDrop = {
  open(folder) {
    if (state?.tracks.length && !tour) return
    if (folder && tour) return tour.finish(folder)
    folder ? scan(folder, false) : toast.info(T("Drag a folder, not single files"))
  },
}
const lit = (on) => [$("empty"), $("onboarding")].forEach((el) => el.classList.toggle("over", on))
const folderOver = (e) => !$("empty-drop").hidden && !!state && (tour || !state.tracks.length) && e.dataTransfer.types.includes("Files")
document.addEventListener("dragover", (e) => {
  if (!folderOver(e)) return
  e.preventDefault()
  lit(true)
})
document.addEventListener("dragleave", (e) => {
  // going from one element to another inside the window is not leaving
  if (e.clientX <= 0 || e.clientY <= 0 || e.clientX >= innerWidth || e.clientY >= innerHeight) lit(false)
})
document.addEventListener("drop", (e) => {
  lit(false)
  if (!folderOver(e)) return
  e.preventDefault()
  // pywebview turns the whole event into text, its target included: from here that is the entire page,
  // megabytes of it. So it listens to the hint, which gets just the names.
  const files = Array.from(e.dataTransfer.files, ({ name }) => ({ name }))
  $("empty-drop").dispatchEvent(Object.assign(new Event("drop"), { dataTransfer: { files } }))
})

async function scan(folder, keep) {
  const id = toast.loading(keep ? T("Reading the folder again…") : T("Reading the folder…"), { description: folder })
  try {
    const r = await api("/api/scan", { folder, keep })
    if (!keep) { selected.clear(); anchor = null; filter = "all"; $("filter").value = "all" }
    await refresh()
    finish(id, "success", Tn(r.count, "1 track read", "{n} tracks read"), keep
      ? T("The changes not written yet are still there.")
      : T("Nothing was written: select the tracks and check the preview."))
  } catch (e) { finish(id, "error", T("Reading failed"), e.message) }
}


function renderRules() {
  $("notation").innerHTML = (state.notations || []).map((x) => `
    <label class="row"><ui-radio value="${esc(x.key)}"><ui-radio-indicator></ui-radio-indicator></ui-radio>${esc(x.title)}</label>`).join("")
  $("notation").setAttribute("value", state.key_notation || "camelot")
  // one tab per group: Tags and key, Text, Covers, Online stores, File name
  const byKey = Object.fromEntries(state.rules.map((r) => [r.key, r]))
  for (const g of state.groups || []) {
    const box = document.querySelector(`#rules-dlg .rules[data-group="${g.key}"]`)
    if (!box) continue
    box.innerHTML = g.rules.map((k) => byKey[k]).filter(Boolean).map((r) => `
    <label class="rule">
      <ui-switch data-rule="${esc(r.key)}" ${r.on ? "default-checked" : ""}><ui-switch-thumb></ui-switch-thumb></ui-switch>
      <span class="rule-text"><strong>${esc(r.title)}</strong><span class="muted">${esc(r.desc)}</span></span>
    </label>`).join("")
  }
  $("name-pattern").value = state.name_pattern || ""
  $("name-pattern").placeholder = localizePattern("{artist} - {title}")
  $("name-fields").textContent = T("If a track lacks a field of the pattern, its name does not change. Fields: {fields}.", { fields: state.name_fields })
  renderLanguage()
  nameExample()
  if (document.activeElement !== $("acoustid-key")) $("acoustid-key").value = state.acoustid_key || ""
  acoustidNote()
}
// File name pattern: saved while you type (no button), with an example from a track of the list.
// {fields} in English or Italian: state.name_tokens has every spelling (see tokens.py)
const NAME_FIELDS = ["artist", "title", "remixer", "album", "label", "year", "track", "bpm", "key", "catalog", "genre"]
const nameToken = (tok) => (state.name_tokens || {})[tok.trim().toLowerCase()]
// "{artist} - {title}" with the tokens of the interface language
const localizePattern = (p) => p.replace(/\{([^{}]+)\}/g, (m, tok) => {
  const canon = nameToken(tok)
  return canon ? `{${tokenName(canon)}}` : m
})
const tokenName = (canon) => Object.entries(state.name_tokens || {}).find(([k, v]) => v === canon && k !== canon && lang !== "en")?.[0] || canon
function nameExample() {
  const pat = $("name-pattern").value.trim() || localizePattern("{artist} - {title}")
  const toks = [...pat.matchAll(/\{([^{}]+)\}/g)].map((m) => m[1].trim())
  const bad = toks.find((tok) => !NAME_FIELDS.includes(nameToken(tok)))
  if (bad !== undefined) { $("name-example").textContent = T("{token} is not a field.", { token: `{${bad}}` }); return }
  const used = toks.map(nameToken)
  const value = (t, f) => {
    const v = String((t.target || t.fields)[f] || "").trim()
    return f === "track" ? (/\d+/.test(v) ? String(parseInt(v.match(/\d+/)[0], 10)).padStart(2, "0") : "") : v
  }
  const full = (t) => used.every((f) => value(t, f))
  // the selected track if it has every field of the pattern, otherwise one that does
  const sel = selTracks()[0]
  const t = (sel && full(sel) ? sel : state.tracks.find(full)) || sel || state.tracks[0]
  if (!t) { $("name-example").textContent = ""; return }
  const miss = used.find((f) => !value(t, f))
  if (miss) {
    $("name-example").textContent = T("No track has {token} filled in: with this pattern the files stay as they are.", { token: `{${tokenName(miss)}}` })
    return
  }
  const name = pat.replace(/\{([^{}]+)\}/g, (m, tok) => {
    const f = nameToken(tok)
    return f ? value(t, f).replace(/[/:\\"*?<>|]/g, "-") : ""
  })
  const ext = t.rel.includes(".") ? t.rel.slice(t.rel.lastIndexOf(".")) : ""
  $("name-example").textContent = T("Example: {name}", { name: name.replace(/\s+/g, " ").trim() + ext })
}
// A setting saved while you type. Returns the function that saves now what is still waiting.
function savedTyping(input, key, done, failed) {
  let timer = 0
  const save = async () => {
    if (!timer) return
    clearTimeout(timer)
    timer = 0
    try {
      await saveOptions({ [key]: input.value })
      await done()
    } catch (err) { failed(err) }
  }
  input.addEventListener("input", () => {
    clearTimeout(timer)
    timer = setTimeout(save, 600)
  })
  return save
}
$("name-pattern").addEventListener("input", nameExample)
const savePattern = savedTyping($("name-pattern"), "name_pattern", refresh,
  (err) => { $("name-example").textContent = err.message })
// Settings → Language: "auto" follows the Mac. The page reloads in the new language.
function renderLanguage() {
  const names = { auto: T("Automatic (language of the Mac)"), ...languages }
  $("language").innerHTML = Object.entries(names).map(([k, name]) => `
    <label class="row"><ui-radio value="${esc(k)}"><ui-radio-indicator></ui-radio-indicator></ui-radio>${esc(name)}</label>`).join("")
  $("language").setAttribute("value", state.language || "auto")
}
$("language").addEventListener("valuechange", async (e) => {
  if (!e.detail.value || e.detail.value === (state.language || "auto")) return
  try {
    await saveTyped()                        // the page is about to reload
    await saveOptions({ language: e.detail.value })
    location.reload()
  } catch (err) { fail(err) }
})
async function openRules(tab) {
  saveTyped()                                // before the fields are filled in again
  renderRules()
  await customElements.whenDefined("ui-dialog")
  if (tab) $("rules-tabs").value = tab
  $("rules-dlg").api.open()
}
$("rules-open").addEventListener("click", () => openRules().catch(fail))
// AcoustID key: saved while you type, like the name pattern
function acoustidNote() {
  $("acoustid-note").textContent = !state.fpcalc ? T("fpcalc (Chromaprint) is missing: the downloaded app has it already; from source install it with brew install chromaprint.")
    : state.acoustid_key ? T("Key saved: “Recognize by sound” is in Update data from…, under the waveform.") : ""
}
const saveAcoustid = savedTyping($("acoustid-key"), "acoustid_key", async () => {
  await loadState()
  acoustidNote()
  $("recognize").hidden = !state.acoustid_key
}, (err) => { $("acoustid-note").textContent = err.message })
const saveTyped = () => Promise.all([savePattern(), saveAcoustid()])
$("licenses-btn").addEventListener("click", async () => {
  const box = $("licenses")
  try { box.textContent ||= (await api("/api/licenses")).text } catch (err) { return fail(err) }
  box.hidden = !box.hidden
  if (!box.hidden) box.scrollIntoView({ block: "nearest" })
})
const REPO = "https://github.com/francescocolombo/cratefreak"
$("source-btn").addEventListener("click", () => api("/api/open", { url: REPO }).catch(fail))
$("tour-btn").addEventListener("click", () => {
  $("rules-dlg").api.close()
  startTour()
})
// Only the versions are filled in: no folder, file name or tag of the user
$("report-btn").addEventListener("click", () => {
  const body = [T("What happened, and what did you expect?"), "", "", T("File format and DJ software:"), "", "",
    `cratefreak ${state.version} · macOS ${state.macos || "?"}`].join("\n")
  api("/api/open", { url: `${REPO}/issues/new?${new URLSearchParams({ body })}` }).catch(fail)
})
$("acoustid").addEventListener("click", (e) => {
  const a = e.target.closest("a[data-open]")
  if (!a) return
  e.preventDefault()
  api("/api/open", { url: a.dataset.open }).catch(fail)
})
$("rules-dlg").addEventListener("checkedchange", async (e) => {
  const key = e.target.closest("[data-rule]")?.dataset.rule
  if (!key) return
  try {
    await saveOptions({ rules: { [key]: e.detail.value } })
    await refresh()
  } catch (err) { fail(err); renderRules() }
}, { capture: true })   // checkedchange does not bubble
async function setNotation(value) {
  if (!value || value === state.key_notation) return
  try {
    await saveOptions({ key_notation: value })
    await refresh()
  } catch (err) { fail(err); renderRules() }
}
$("notation").addEventListener("valuechange", (e) => setNotation(e.detail.value))

// ------------------------------------------------------------------ apply / reset

$("reset").addEventListener("click", async () => {
  const paths = selTracks().filter((t) => t.edited || t.new_cover || t.skipped || t.store).map((t) => t.path)
  if (!paths.length) return
  try {
    await api("/api/reset", { paths })
    await refresh()
    toast.success(Tn(paths.length, "Track reset", "{n} tracks reset"),
      { description: T("Only the automatic optimizations are left."), ...undoAction() })
  } catch (e) { fail(e) }
})

// After writing, show every track so the ones just fixed do not vanish from the list.
function showAllTracks() {
  if (filter === "all") return
  filter = "all"
  $("filter").value = "all"
}

// A file renamed by Apply stays selected under its new name
function followRename(from, to) {
  if (!to || to === from) return
  if (selected.delete(from)) selected.add(to)
  if (anchor === from) anchor = to
}

async function applyOne() {
  const t = selTracks()[0]
  if (!t || !t.n_changes || selected.size !== 1) return
  const backup = backupOn()
  setEnabled($("apply"), false)
  const id = toast.loading(T("Writing the changes…"), { description: t.rel })
  try {
    const r = await api("/api/apply_one", { path: t.path, backup, batch: String(Date.now()) })
    await api("/api/apply_done", {})
    if (!r.ok) throw new Error(r.error)
    followRename(t.path, r.new_path)
    showAllTracks()
    await refresh()
    finish(id, "success", T("Track updated"),
      Tn(r.changes, "1 change written.", "{n} changes written.") + (backup ? " " + T("The original is in {folder}.", { folder: state.backup }) : ""),
      backup ? undoAction() : {})
  } catch (e) {
    finish(id, "error", T("Changes not written"), e.message)
    refresh().catch(() => {})
  }
}

$("apply").addEventListener("click", async () => {
  if (editing) await commitEdit(0)           // what you are typing is part of this Apply
  else if (committing) await committing.catch(() => {})
  if (selected.size === 1) return applyOne()
  const ready = selTracks().filter((t) => t.n_changes)
  if (!ready.length) return
  const n = ready.reduce((a, t) => a + t.n_changes, 0)
  $("confirm-desc").textContent = T("{files}, {changes} in all: only those in the preview. The tracks already fine stay as they are.", {
    files: Tn(ready.length, "1 file", "{n} files"), changes: Tn(n, "1 change", "{n} changes") })
  const ren = ready.filter((t) => t.renames).length
  $("confirm-rename").hidden = !ren
  $("confirm-rename").textContent = ren ? Tn(ren,
    "1 file also gets a new name. If it is already in Traktor, Apple Music or another program, that program will look for the old name and will not find it.",
    "{n} files also get a new name. If they are already in Traktor, Apple Music or another program, that program will look for the old names and will not find them.") : ""
  await customElements.whenDefined("ui-alert-dialog")
  $("confirm").api.open()
})
// The window that writes files, for Apply and Organize. Files go out a group at a time: when one group
// is enough there is nothing to count, and the turning record says it all.
function progOpen(title) {
  $("prog-title").textContent = title
  $("prog-desc").textContent = ""
  $("prog-errors").innerHTML = ""
  $("prog").hidden = true
  $("prog-undo").hidden = true
  $("prog-close").disabled = true
  progDisc(true)
  $("progress").api.open()
}
// done: files already written; file: the first of the group being written
function progStep(done, total, group, file) {
  $("prog").hidden = total <= group
  $("prog").value = Math.round((done / total) * 100)
  $("prog-desc").textContent = total > group ? T("{n} of {total} · {file}", { n: done, total, file }) : ""
}
function progDone(desc, errors, canUndo) {
  $("prog-title").textContent = errors.length ? Tn(errors.length, "Done, with 1 error", "Done, with {n} errors") : T("Done")
  $("prog-desc").textContent = desc
  $("prog-errors").innerHTML = errors.map((x) => `<li>${esc(x)}</li>`).join("")
  $("prog").value = 100
  $("prog-undo").hidden = !canUndo
  $("prog-close").disabled = false
  $("prog-close").focus()                     // Enter closes it
  progDisc(false, errors.length > 0)
}
$("prog-undo").addEventListener("click", () => historyGo("undo"))

$("confirm-ok").addEventListener("click", async () => {
  const items = selTracks().filter((t) => t.n_changes)
  await customElements.whenDefined("ui-dialog")
  progOpen(Tn(items.length, "Writing the changes to 1 file…", "Writing the changes to {n} files…"))
  let ok = 0, changes = 0
  const errors = []
  const batch = String(Date.now())       // one Apply = one step to undo
  // a few files per request, written at the same time by the app: much faster on big folders
  const CHUNK = 12
  const rel = new Map(items.map((t) => [t.path, t.rel]))
  for (let i = 0; i < items.length; i += CHUNK) {
    const part = items.slice(i, i + CHUNK)
    progStep(i, items.length, CHUNK, part[0].rel)
    try {
      const { results } = await api("/api/apply_many", { paths: part.map((t) => t.path), backup: backupOn(), batch })
      for (const r of results) {
        if (r.skipped) continue
        if (r.ok) { ok++; changes += r.changes || 0; followRename(r.path, r.new_path) } else errors.push(`${rel.get(r.path) || r.path}: ${r.error}`)
      }
    } catch (e) { part.forEach((t) => errors.push(`${t.rel}: ${e.message}`)) }
  }
  await api("/api/apply_done", {}).catch(() => {})
  showAllTracks()
  await refresh()
  progDone(T("{files}, {changes}.", { files: Tn(ok, "1 file updated", "{n} files updated"), changes: Tn(changes, "1 change written", "{n} changes written") }) +
    (backupOn() ? " " + T("The originals are in {folder}.", { folder: state.backup }) : ""), errors, backupOn() && ok > 0)
})

// ------------------------------------------------------------------ covers (always for the whole selection)

function updateCoverButtons() {
  const q = ($("s-artist").value + $("s-title").value).trim()
  for (const b of document.querySelectorAll("button[data-pick]")) setEnabled(b, !!q)
  const srcs = String($("srcs").value || "").split(",").filter(Boolean)
  setEnabled($("search"), !!q && srcs.length > 0)
  setEnabled($("img-url-use"), /^https?:\/\/\S+/.test($("img-url").value.trim()))
}
for (const id of ["s-artist", "s-title", "img-url"]) $(id).addEventListener("input", updateCoverButtons)
$("srcs").addEventListener("valuechange", () => setTimeout(updateCoverButtons))

$("search").addEventListener("click", search)
for (const id of ["s-artist", "s-title"]) $(id).addEventListener("keydown", (e) => e.key === "Enter" && search())

async function search() {
  const first = sel()[0]
  if (!first) return
  const srcs = String($("srcs").value || "").split(",").filter(Boolean)
  $("s-status").textContent = T("Searching {sites}…", { sites: srcs.join(", ") })
  $("results").innerHTML = ""
  try {
    const r = await api("/api/search", { path: first, artist: $("s-artist").value, title: $("s-title").value, sources: srcs })
    lastResults = r.candidates
    const errs = Object.entries(r.errors).map(([k, v]) => `${k}: ${v}`)
    $("s-status").textContent = Tn(r.candidates.length, "1 result for “{query}”", "{n} results for “{query}”", { query: r.query }) + (errs.length ? ` · ${errs.join(" · ")}` : "")
    $("open-links").hidden = false
    $("open-links").innerHTML = muted(T("Open the search in the browser:")) +
      Object.entries(r.links).map(([k, u]) => `<ui-button><button type="button" data-open="${esc(u)}">${esc(k)}</button></ui-button>`).join("")
    $("results").innerHTML = r.candidates.map((c, i) => `
      <div class="card">
        <img loading="lazy" src="${c.thumb ? `/api/img?url=${encodeURIComponent(c.thumb)}&ref=${encodeURIComponent(c.url)}` : ""}" alt="">
        <div class="card-body">
          <strong>${esc(c.artist)}</strong>
          <span>${esc(c.title)}${c.mix ? ` (${esc(c.mix)})` : ""}</span>
          <span class="muted">${esc([c.label, c.year, c.genre, c.bpm && c.bpm + " BPM", c.key].filter(Boolean).join(" · "))}</span>
          <span class="muted">${esc(c.source)} · ${esc(T("similarity {n}%", { n: Math.round(c.score * 100) }))}</span>
        </div>
        <ui-button><button type="button" data-use="${i}" data-variant="solid">${esc(T("Use"))}</button></ui-button>
        ${c.url ? `<a href="${esc(c.url)}" target="_blank" rel="noreferrer" class="muted">${esc(T("open"))}</a>` : ""}
      </div>`).join("")
  } catch (e) { $("s-status").textContent = T("Search failed: {error}", { error: e.message }) }
}

const coverDone = (r, paths) => Tn(paths.length, "1 track · you see it in the preview, not written yet.", "{n} tracks · you see it in the preview, not written yet.")

$("results").addEventListener("click", async (e) => {
  const b = e.target.closest("button[data-use]")
  if (!b) return
  const c = lastResults[+b.dataset.use]
  const paths = sel()
  const id = toast.loading(T("Downloading the cover…"))
  try {
    const r = await api("/api/choose_cover", { candidate: c, paths, take_metadata: $("take-meta").checked })
    await refresh()
    finish(id, "success", T("Cover {size} ready", { size: r.size }), coverDone(r, paths), undoAction())
  } catch (err) { finish(id, "error", T("Cover not downloaded"), err.message) }
})

document.querySelector(".pick").addEventListener("click", async (e) => {
  const b = e.target.closest("button[data-pick]")
  const paths = sel()
  if (!b || !paths.length) return
  try {
    const r = await api("/api/open_picker", { source: b.dataset.pick, artist: $("s-artist").value,
      title: $("s-title").value, paths })
    if (!r.window) toast.info(T("Opened in the browser"), { description: T("Copy the image address and paste it below.") })
  } catch (err) { fail(err) }
})
// Called by the store window when a track's data is picked there.
window.mmMetaPicked = async () => {
  await refresh()
  toast.success(T("Track data ready"), { description: T("You see them in the preview, not written yet."), ...undoAction() })
}
// Called by the store window when a cover is picked there.
window.mmCoverPicked = async (paths) => {
  await refresh()
  toast.success(T("Cover ready"), { description: coverDone(null, paths || []), ...undoAction() })
}

$("open-links").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-open]")
  if (b) api("/api/open", { url: b.dataset.open }).catch(fail)
})

async function useCover(path, body) {
  const paths = sel()
  if (!paths.length) return
  const id = toast.loading(T("Preparing the cover…"))
  try {
    const r = await api(path, { ...body, paths })
    await refresh()
    finish(id, "success", T("Cover {size} ready", { size: r.size }), coverDone(r, paths), undoAction())
  } catch (e) { finish(id, "error", T("Cover not used"), e.message) }
}
$("img-url-use").addEventListener("click", () => useCover("/api/cover_from_url", { url: $("img-url").value }))
async function useFile(file) {
  if (!file || !selected.size) return
  const buf = new Uint8Array(await file.arrayBuffer())
  let bin = ""; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000))
  useCover("/api/cover_upload", { data: btoa(bin), name: file.name })
}
$("img-file").addEventListener("change", (e) => useFile(e.target.files[0]))
const drop = $("drop")
drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over") })
drop.addEventListener("dragleave", () => drop.classList.remove("over"))
drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); dropped(e) })
// an image file, or an image dragged from a web page (its address)
function dropped(e) {
  const f = e.dataTransfer.files[0]
  if (f) return useFile(f)
  const url = e.dataTransfer.getData("text/uri-list") || e.dataTransfer.getData("text/plain")
  if (url) useCover("/api/cover_from_url", { url })
}

// ------------------------------------------------------------------ updates

let update = null
async function checkUpdate() {
  try { update = await api("/api/update") } catch { return }
  if (!update.available) return
  $("update-text").textContent = T("New version {version}", { version: update.latest })
  $("update").hidden = false
  $("update-btn").hidden = !update.can_install
}
$("update-btn").addEventListener("click", async () => {
  const id = toast.loading(T("Downloading cratefreak {version}…", { version: update.latest }), { description: T("The app will reopen by itself.") })
  try { await api("/api/update/install", {}) }
  catch (e) { finish(id, "error", T("Update failed"), e.message) }
})

// ------------------------------------------------------------------ introduction and what's new

// The introduction covers the app and keeps the keyboard; the app under it waits. It opens by itself on
// the first start, then from Settings → About and from the card shown after an update.
let tour = null
async function startTour(first = false) {
  if (tour) return
  const under = document.querySelectorAll("body > header, body > main, body > .dock, body > .news")
  const latest = (first && state.whats_new?.[0]) || null
  await brandReady
  under.forEach((el) => { el.inert = true })
  tour = startOnboarding($("onboarding"), {
    brand: $("brand"), news: latest, notation: state.key_notation, drop: () => !$("empty-drop").hidden,
    calm: () => calm.matches, choose: chooseFolder, setKey: setNotation,
    done(folder) {
      tour = null
      under.forEach((el) => { el.inert = false })
      $("pick").focus({ preventScroll: true, focusVisible: false })
      if (first) api("/api/intro_seen", {}).catch(() => {})
      if (folder) scan(folder, false)
    },
  })
}

// First start after an update: the server gives the version just installed; once closed it remembers
function showNews([latest]) {
  if (!latest) return
  $("news-title").textContent = T("What's new in {version}", { version: latest.version })
  $("news-list").innerHTML = latest.items.map((i) => `<li>${esc(i)}</li>`).join("")
  $("news").hidden = false
}
function closeNews() {
  $("news").hidden = true
  api("/api/news_seen", {}).catch(() => {})
}
$("news-close").addEventListener("click", closeNews)
$("news-tour").addEventListener("click", () => { closeNews(); startTour() })
// Settings → Changelog: every version, newest first
function newsHtml(entries) {
  return entries.map((e) => `<section><h3>${esc(e.version)}</h3>` +
    `<ul>${e.items.map((i) => `<li>${esc(i)}</li>`).join("")}</ul></section>`).join("")
}
api("/api/changelog").then((r) => { $("news-tab").innerHTML = newsHtml(r.entries) }).catch(() => {})

// toasts sit just above the dock: keep its height in --cf-dock-h
new ResizeObserver(() => document.documentElement.style.setProperty("--cf-dock-h", `${document.querySelector(".dock").offsetHeight}px`))
  .observe(document.querySelector(".dock"))

refresh().then(() => {
  firstStart ? startTour(true) : showNews(state.whats_new)
  // the folder of last time opens by itself, as you left it
  if (!state.folder && state.last_folder) scan(state.last_folder, false)
}).catch(fail)
checkUpdate()

// ------------------------------------------------------------------ store data ("Update data from…")

function renderStoreLine(one, plan, tracks) {
  // where the store data come from: a small chip next to the file info; the details open in a popover
  const pop = $("store-pop"), chip = $("store-chip-text"), title = $("store-pop-title"), body = $("d-store"), acts = $("store-pop-actions")
  let show = false
  acts.innerHTML = ""
  if (one) {
    const st = plan.store || {}
    if (st.source) {
      show = true
      chip.textContent = st.recognized ? T("Recognized · {source}", { source: st.source }) : st.source
      title.textContent = st.recognized ? T("Recognized by sound, data from {source}", { source: st.source }) : T("Data from {source}", { source: st.source })
      body.innerHTML = `<strong>${esc(st.artist)} – ${esc(st.title)}${st.mix ? ` (${esc(st.mix)})` : ""}</strong><br>` +
        esc(T("Similarity with your track: {n}%", { n: Math.min(100, Math.round((st.score || 0) * 100)) }))
      acts.innerHTML = (st.url ? `<ui-button><button type="button" data-open="${esc(st.url)}">${icon("external-link")}${esc(T("Open on the store"))}</button></ui-button>` : "") +
        `<ui-button><button type="button" data-forget>${icon("x")}${esc(T("Not this one"))}</button></ui-button>`
    } else if (plan.store_miss) {
      show = true
      // "not_found", "not_recognized", or why the stores could not answer
      const rec = plan.store_miss === "not_recognized"
      chip.textContent = rec ? T("Not recognized") : T("Not found")
      title.textContent = rec ? T("Not recognized by sound") : T("Not found on the online stores")
      body.textContent = rec ? T("AcoustID does not know this track.")
        : plan.store_miss !== "not_found" ? plan.store_miss : T("No track with a similar artist and title.")
    }
  } else {
    const found = tracks.filter((t) => t.store).length
    const miss = tracks.filter((t) => t.store_miss).length
    if (found || miss) {
      show = true
      chip.textContent = T("Store: {n} of {total}", { n: found, total: tracks.length })
      title.textContent = T("Data from the online stores")
      body.textContent = miss ? T("Found for {n} of {total} tracks, {missed} not found.", { n: found, total: tracks.length, missed: miss })
        : T("Found for {n} of {total} tracks.", { n: found, total: tracks.length })
    }
  }
  pop.hidden = !show
}
$("store-pop-actions").addEventListener("click", async (e) => {
  const b = e.target.closest("button")
  if (!b) return
  try {
    if (b.dataset.open) return api("/api/open", { url: b.dataset.open })
    if ("forget" in b.dataset) { $("store-pop").api?.close?.(); await api("/api/forget_meta", { paths: sel() }); await refresh() }
  } catch (err) { fail(err) }
})

// while it runs the dock shows the progress; a toast only for the result
document.querySelectorAll("#fill-list [data-source]").forEach((it) => it.addEventListener("click", async () => {
  const src = (state.meta_sources || []).find((x) => x.key === it.dataset.source)
  const tracks = selTracks()
  if (!src || !tracks.length) return
  // the tracks not found yet on this store; all found already: its window, to choose by hand
  let paths = tracks.filter((t) => t.store !== src.title).map((t) => t.path)
  try {
    if (!paths.length && (src.auto_pick || src.pick)) {
      const w = await api("/api/open_meta_picker", { paths: tracks.map((t) => t.path), source: src.key })
      if (!w.window) toast.info(T("This needs the app window"), { description: T("This search opens in a cratefreak window: it doesn't work in the preview in Chrome.") })
      return
    }
    if (!paths.length) paths = tracks.map((t) => t.path)
    const r = await api("/api/find_meta", { paths, source: src.key })
    if (!r.started) return toast.info(T("Already searching"), { description: T("Wait for the search in progress to finish.") })
    await loadState()
    renderRows()
    watchCovers()
  } catch (e) { fail(e) }
}))
// "Recognize by sound" exists only once the free AcoustID key is in Settings → Online stores
$("recognize").addEventListener("click", async () => {
  const paths = sel()
  if (!paths.length) return
  if (!state.acoustid_key) {
    toast.info(T("The AcoustID key is needed"), { description: T("It's free: add it in Settings → Online stores.") })
    return openRules("store")
  }
  try {
    const r = await api("/api/find_meta", { paths, recognize: true })
    if (!r.started) return toast.info(T("Already searching"), { description: T("Wait for the search in progress to finish.") })
    await loadState()
    renderRows()
    watchCovers()
  } catch (e) { fail(e) }
})
// ------------------------------------------------------------------ "Data from Beatport" progress
// The search runs in a hidden window: the user sees this instead, and can stop it. When it
// ends with tracks to pick by hand (not found, or Beatport wanted a person), it stays open
// and offers the store window.
let metaMissed = null
const inMetaDialog = (j) => j.running && j.pick_missed && !j.auto
// The arrow goes down again and again while data comes in. It stops only between one time and the
// next, when it is back in its place, so it is never cut half way.
let metaComing = false
function metaArrow(on) {
  metaComing = on
  if (on) $("meta-mark").toggleAttribute("data-on", true)
}
$("meta-mark").addEventListener("animationiteration", () => $("meta-mark").toggleAttribute("data-on", metaComing))
function renderMetaDialog() {
  const j = state.meta_job || {}
  const dlg = $("meta-dlg")
  if (!inMetaDialog(j)) return
  metaMissed = null
  $("meta-title").textContent = T("Data from {source}", { source: j.source || "Beatport" })
  $("meta-desc").textContent = T("Looking for data and cover of each track. At the end you'll find everything in the preview: nothing is written to the files until you press Apply.")
  $("meta-now").textContent = j.current ? T("{n} of {total} · {file}", { n: j.done + 1 > j.total ? j.total : j.done + 1, total: j.total, file: j.current })
    : T("{n} of {total}", { n: 0, total: j.total })
  $("meta-prog").value = j.total ? Math.round((j.done / j.total) * 100) : 0
  $("meta-prog").querySelector("ui-progress-value").hidden = false
  setShown($("meta-stop"), true); setEnabled($("meta-stop"), !j.stop)
  setShown($("meta-later"), false); setShown($("meta-manual"), false)
  metaArrow(true)
  if (!dlg.open) dlg.api.open()
}
function metaDialogDone(j, missed) {
  metaMissed = { paths: missed, source: j.source_key }
  const n = missed.length, src = j.source || "Beatport"
  $("meta-title").textContent = T("Found {n} of {total}", { n: j.found, total: j.total })
  $("meta-desc").textContent = (j.needs_user
    ? T("{source} asks for a check that must be done by hand, so the automatic search stopped.", { source: src })
    : Tn(n, "1 track not found automatically.", "{n} tracks not found automatically.")) + " " +
    T("Go on in the {source} window: open the right track and press “Use this track's data”.", { source: src })
  $("meta-now").textContent = Tn(n, "1 track to choose by hand", "{n} tracks to choose by hand")
  $("meta-prog").value = j.total ? Math.round((j.found / j.total) * 100) : 0
  $("meta-prog").querySelector("ui-progress-value").hidden = true     // the bar shows what was found
  setShown($("meta-stop"), false)
  setShown($("meta-later"), true); setShown($("meta-manual"), true)
  if (!$("meta-dlg").open) $("meta-dlg").api.open()
}
$("meta-stop").addEventListener("click", () => {
  setEnabled($("meta-stop"), false)
  api("/api/stop_meta", {}).catch(fail)
})
$("meta-later").addEventListener("click", () => $("meta-dlg").api.close())
$("meta-manual").addEventListener("click", async () => {
  const m = metaMissed
  $("meta-dlg").api.close()
  if (!m) return
  try {
    const w = await api("/api/open_meta_picker", { paths: m.paths, source: m.source })
    if (!w.window) toast.info(T("This needs the app window"), { description: T("This search opens in a cratefreak window: it doesn't work in the preview in Chrome.") })
  } catch (e) { fail(e) }
})

function metaFinished() {
  metaArrow(false)
  const j = state.meta_job
  const rec = j.kind === "recognize"
  const errs = Object.entries(j.errors || {}).filter(([k]) => k).map(([k, v]) => `${k}: ${v}`)
  const desc = (j.found ? T("Check the preview: nothing is written to the files yet.")
    : rec ? T("No track recognized: AcoustID does not know this sound.") : T("No track found with a similar artist and title.")) +
    (errs.length ? ` ${errs.join(" · ")}` : "")
  const title = rec ? Tn(j.total, "Recognized {found} of 1 track", "Recognized {found} of {n} tracks", { found: j.found })
    : Tn(j.total, "Data found for {found} of 1 track", "Data found for {found} of {n} tracks", { found: j.found })
  // Beatport: what the search could not find (or all that is left, if Beatport wanted a person)
  // waits in the progress window, with "Choose by hand"
  const missed = (j.pick_missed && !j.auto && !j.stop && j.missed) || []
  if (j.pick_missed && !j.auto) {
    if (missed.length) {
      metaDialogDone(j, missed)
      if (j.found) toast.success(title, { description: desc, ...undoAction() })
      return renderPanel().catch(fail)
    }
    $("meta-dlg").api.close()
  }
  toast[j.found ? "success" : "warning"](title, { description: desc, ...(j.found ? undoAction() : {}) })
  renderPanel().catch(fail)
}

// ------------------------------------------------------------------ listen (space bar)

const audio = $("audio")
let audioPath = null
let seeking = false
const mmss = (t) => (isFinite(t) ? `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}` : "0:00")

function setPlayer(one) {
  $("player").hidden = !one
  if (!one) {
    if (!audio.paused) audio.pause()
    return
  }
  if (one.path === audioPath) return
  // the player follows the selection: if it was playing, the new track plays too
  const wasPlaying = audioPath && !audio.paused
  audioPath = one.path
  audio.src = `/api/audio?path=${encodeURIComponent(one.path)}`
  drawTime()
  if (wasPlaying) audio.play().catch(() => {})
  showWave(one)
}
function drawTime() {
  const d = audio.duration, t = audio.currentTime || 0
  $("ptime").textContent = `${mmss(t)} / ${mmss(d)}`
  const f = isFinite(d) && d > 0 ? Math.min(1, t / d) : 0
  // only transforms: the waveform itself is drawn once per track
  $("wave-played").style.transform = `scaleX(${f})`
  $("wave-cursor").style.transform = `translateX(${f * $("wave").clientWidth}px)`
  $("wave").setAttribute("aria-valuemax", String(Math.round(d) || 0))
  $("wave").setAttribute("aria-valuenow", String(Math.round(t)))
  $("wave").setAttribute("aria-valuetext", T("{n} of {total}", { n: mmss(t), total: mmss(d) }))
}
function drawPlay() {
  $("play").innerHTML = icon(audio.paused ? "play" : "pause")
  const what = audio.paused ? T("Play (space bar)") : T("Pause (space bar)")
  $("play").setAttribute("aria-label", what)
  setTip($("play"), what)
}
function togglePlay() {
  if (!audioPath) return
  audio.paused ? audio.play().catch((e) => fail(new Error(T("Can't play this file: {error}", { error: e.message })))) : audio.pause()
}
audio.addEventListener("timeupdate", drawTime)
audio.addEventListener("loadedmetadata", drawTime)
audio.addEventListener("play", drawPlay)
audio.addEventListener("pause", drawPlay)
audio.addEventListener("ended", drawPlay)
$("play").addEventListener("click", togglePlay)
// click or drag on the waveform: there
function seekTo(e) {
  const r = $("wave").getBoundingClientRect(), d = audio.duration
  if (!isFinite(d) || !d || !r.width) return
  audio.currentTime = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * d
  drawTime()
}
$("wave").addEventListener("pointerdown", (e) => {
  seeking = true
  $("wave").setPointerCapture(e.pointerId)
  seekTo(e)
})
$("wave").addEventListener("pointermove", (e) => { if (seeking) seekTo(e) })
$("wave").addEventListener("pointerup", () => { seeking = false })
$("wave").addEventListener("keydown", (e) => {
  if (e.key !== "Home" && e.key !== "End") return
  e.preventDefault()
  if (isFinite(audio.duration)) audio.currentTime = e.key === "Home" ? 0 : audio.duration - 1
})

// ------------------------------------------------------------------ waveform
// Overview of the whole track in three bands (lows, mids, highs), like the DJ apps. Decoded by
// the web view's own audio engine at a low sample rate: ~0.3 s for 4 minutes of MP3, no library.
// Only for the track you stop on (not while you run through the list), kept in memory after.

const WAVE_BINS = 1000
const WAVE_MAX_SECONDS = 20 * 60     // a long DJ mix would take hundreds of MB to decode: just the line
const waveCache = new Map()          // path -> Float32Array(bins * 3): low, mid, high (tags don't change the sound)
let waveFor = "", waveTimer = 0, waveBusy = null

function showWave(one) {
  const key = one.path
  waveFor = key
  clearTimeout(waveTimer)
  const peaks = waveCache.get(key)
  drawWave(peaks || null)
  if (peaks || one.secs > WAVE_MAX_SECONDS) return
  waveTimer = setTimeout(async () => {
    if (waveBusy) await waveBusy.catch(() => {})          // one decode at a time
    if (waveFor !== key || waveCache.has(key)) return drawWave(waveCache.get(key) || null)
    waveBusy = wavePeaks(one.path)
    try {
      const p = await waveBusy
      waveCache.set(key, p)
      if (waveCache.size > 300) waveCache.delete(waveCache.keys().next().value)
      if (waveFor === key) drawWave(p)
    } catch { /* format the web view cannot decode: the flat line stays */ }
    finally { waveBusy = null }
  }, 250)
}

async function wavePeaks(path) {
  const buf = await (await fetch(`/api/audio?path=${encodeURIComponent(path)}`)).arrayBuffer()
  let ab
  for (const rate of [11025, 22050, 44100]) {          // the lowest rate the engine accepts
    try { ab = await new OfflineAudioContext(1, 1, rate).decodeAudioData(buf.slice(0)); break } catch (e) {
      if (rate === 44100) throw e
    }
  }
  const fs = ab.sampleRate, n = ab.length
  const L = ab.getChannelData(0), R = ab.numberOfChannels > 1 ? ab.getChannelData(1) : null
  const aLow = 1 - Math.exp(-2 * Math.PI * 180 / fs)    // one-pole filters: < 180 Hz, > 2.5 kHz
  const aHigh = 1 - Math.exp(-2 * Math.PI * 2500 / fs)
  const out = new Float32Array(WAVE_BINS * 3)
  let low = 0, lp = 0, b = 0
  const step = n / WAVE_BINS
  for (let i = 0; i < WAVE_BINS; i++) {
    const end = Math.min(n, Math.round((i + 1) * step))
    let sl = 0, sm = 0, sh = 0, c = 0
    for (; b < end; b++, c++) {
      const x = R ? (L[b] + R[b]) * 0.5 : L[b]
      low += aLow * (x - low)
      lp += aHigh * (x - lp)
      const high = x - lp, mid = lp - low
      sl += low * low; sm += mid * mid; sh += high * high
    }
    c = c || 1
    out[i * 3] = Math.sqrt(sl / c); out[i * 3 + 1] = Math.sqrt(sm / c); out[i * 3 + 2] = Math.sqrt(sh / c)
  }
  return out
}

function drawWave(peaks) {
  const box = $("wave"), cv = $("wave-canvas")
  const w = box.clientWidth, h = box.clientHeight, dpr = window.devicePixelRatio || 1
  if (!w || !h) return
  cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr)
  const g = cv.getContext("2d")
  g.setTransform(dpr, 0, 0, dpr, 0, 0)
  g.clearRect(0, 0, w, h)
  const css = getComputedStyle(box)
  const mid = h / 2
  box.classList.toggle("ready", !!peaks)
  if (!peaks) {                        // not ready (or not decodable): a thin line
    g.fillStyle = css.getPropertyValue("--wave-line").trim() || "gray"
    g.fillRect(0, mid - 0.5, w, 1)
    return
  }
  // the three bands share one scale: a track without highs shows no highs
  const gain = [1, 1.4, 1.9]
  let top = 0
  for (let i = 0; i < peaks.length; i += 3) top = Math.max(top, peaks[i] * gain[0], peaks[i + 1] * gain[1], peaks[i + 2] * gain[2])
  top = top || 1
  const colors = ["--wave-low", "--wave-mid", "--wave-high"].map((v) => css.getPropertyValue(v).trim())
  const bar = 2, gap = 1, cols = Math.floor(w / (bar + gap))
  const v = [0, 0, 0], order = [0, 1, 2]
  for (let x = 0; x < cols; x++) {
    // the loudest bin under this bar: peaks stay visible however narrow the panel
    const from = Math.floor((x / cols) * WAVE_BINS), to = Math.max(from + 1, Math.floor(((x + 1) / cols) * WAVE_BINS))
    v[0] = v[1] = v[2] = 0
    for (let i = from; i < to; i++) for (let b = 0; b < 3; b++) v[b] = Math.max(v[b], peaks[i * 3 + b] * gain[b])
    // the tallest band first, so each one shows as a layer around the next
    order.sort((a, b) => v[b] - v[a])
    for (const b of order) {
      const y = Math.max(b === order[0] ? 0.5 : 0, (v[b] / top) * (mid - 1))
      if (y <= 0) continue
      g.fillStyle = colors[b]
      g.fillRect(x * (bar + gap), mid - y, bar, y * 2)
    }
  }
}
new ResizeObserver(() => {
  const k = waveFor
  if (k && !$("player").hidden) { drawWave(waveCache.get(k) || null); drawTime() }
}).observe($("wave"))
// Space = play / pause; ← → = 10 seconds back / ahead (not while typing)
document.addEventListener("keydown", (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey) return
  if (e.target.closest(`input, textarea, select, [contenteditable], ${DIALOGS}, ui-tabs, ui-segmented-control, ui-slider, ui-radio-group, ui-toolbar`)) return
  if (e.key === " " && !e.target.closest("button")) {
    if (!audioPath || $("player").hidden) return
    e.preventDefault()
    togglePlay()
  } else if ((e.key === "ArrowRight" || e.key === "ArrowLeft") && audioPath && !$("player").hidden) {
    e.preventDefault()
    audio.currentTime = Math.max(0, (audio.currentTime || 0) + (e.key === "ArrowRight" ? 10 : -10))
  }
})

// ------------------------------------------------------------------ undo / redo

// One history for everything: ↶ ↷ at the top, ⌘Z / ⇧⌘Z, and Undo in the toast after each action.
// Changes to the preview go back at once; Apply and Organize changed files, so they ask first.
function renderUndo() {
  const h = state.history || {}
  setEnabled($("undo-btn"), !!h.undo)
  setEnabled($("redo-btn"), !!h.redo)
  setTip($("undo-btn"), h.undo ? T("Undo: {what}", { what: h.undo.label }) + " (⌘Z)" : T("Nothing to undo"))
  setTip($("redo-btn"), h.redo ? T("Redo: {what}", { what: h.redo.label }) + " (⇧⌘Z)" : T("Nothing to redo"))
  $("undo-btn").setAttribute("aria-label", h.undo ? T("Undo: {what}", { what: h.undo.label }) : T("Undo"))
  $("redo-btn").setAttribute("aria-label", h.redo ? T("Redo: {what}", { what: h.redo.label }) : T("Redo"))
}

let historyBusy = false
async function historyGo(action, fromToast = false) {
  const h = state.history || {}
  const st = action === "undo" ? h.undo : h.redo
  if (!st || historyBusy) return
  if (action === "undo" && st.kind === "disk") {
    // files change: say what happens and ask, like before
    $("undo-title").textContent = T("Undo “{what}”?", { what: st.label })
    $("undo-ok").textContent = st.disk === "apply" ? T("Put the originals back") : T("Undo Organize")
    $("undo-desc").textContent = st.disk === "apply"
      ? T("The files go back as they were, from the backup copies. The changes return to the preview, to apply again if you want. A file changed afterwards by another app stays as it is.")
      : T("The copies are removed, or the moved tracks go back where they were. The folders created disappear if they are left empty. A file changed afterwards stays where it is.")
    await customElements.whenDefined("ui-alert-dialog")
    return $("undo-dlg").api.open()
  }
  await historyRun(action)
}

async function historyRun(action) {
  historyBusy = true
  const id = toast.loading(action === "undo" ? T("Undoing…") : T("Redoing…"))
  try {
    if (!audio.paused && (state.history?.undo || {}).kind === "disk") audio.pause()
    const r = await api("/api/history", { action })
    if (!r.ok) return finish(id, "info", action === "undo" ? T("Nothing to undo") : T("Nothing to redo"), "")
    await refresh()
    const sk = (r.skipped || []).map((x) => `${x.file}: ${x.why}`).join(" · ")
    if (r.kind === "disk") {
      const what = r.disk === "apply" ? Tn(r.done, "1 file put back as it was", "{n} files put back as they were")
        : r.mode === "move" ? Tn(r.done, "1 track put back where it was", "{n} tracks put back where they were") : Tn(r.done, "1 copy removed", "{n} copies removed")
      return finish(id, r.skipped.length ? "warning" : "success", T("Undone: {what}", { what: r.label }), sk ? `${what}. ${sk}` : `${what}.`)
    }
    finish(id, "success", action === "undo" ? T("Undone: {what}", { what: r.label }) : T("Redone: {what}", { what: r.label }), "",
      action === "undo" ? { action: { label: T("Redo"), onAction: () => { historyGo("redo") } } } : undoAction())
  } catch (e) { finish(id, "error", action === "undo" ? T("Undo failed") : T("Redo failed"), e.message) }
  finally { historyBusy = false }
}
$("undo-btn").addEventListener("click", () => historyGo("undo"))
$("redo-btn").addEventListener("click", () => historyGo("redo"))
$("undo-ok").addEventListener("click", () => historyRun("undo"))
// ⌘Z / ⇧⌘Z (Ctrl on other systems). Inside a text field the field keeps its own undo.
document.addEventListener("keydown", (e) => {
  if (!(e.metaKey || e.ctrlKey) || e.altKey || e.key.toLowerCase() !== "z") return
  if (e.target.closest("input, textarea, [contenteditable]") || dialogOpen()) return
  e.preventDefault()
  historyGo(e.shiftKey ? "redo" : "undo")
})

// ------------------------------------------------------------------ tags from the file name

let tplTimer = 0
async function tplPreview() {
  const tpl = $("tpl").value.trim()
  const paths = sel()
  setEnabled($("tpl-use"), false)
  if (!tpl || !paths.length) { $("tpl-preview").innerHTML = ""; return }
  try {
    const r = await api("/api/name_preview", { paths, template: tpl })
    if (tpl !== $("tpl").value.trim()) return
    const ex = r.examples.map((x) => `<li><span class="mono">${esc(x.file)}</span> → ${Object.entries(x.fields).map(([k, v]) => `${esc(LABEL[k] || k)}: <strong>${esc(v)}</strong>`).join(" · ")}</li>`).join("")
    const miss = r.miss_examples.map((f) => `<li class="miss"><span class="mono">${esc(f)}</span> → ${esc(T("doesn't match"))}</li>`).join("")
    $("tpl-preview").innerHTML = `<p>${esc(T("{n} of {total} names match.", { n: r.matched, total: r.matched + r.missed }))}</p><ul>${ex}${miss}</ul>`
    setEnabled($("tpl-use"), r.matched > 0)
  } catch (e) { $("tpl-preview").textContent = e.message }
}
$("tpl").addEventListener("input", () => { clearTimeout(tplTimer); tplTimer = setTimeout(tplPreview, 300) })
$("name-presets").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-tpl]")
  if (!b) return
  $("tpl").value = localizePattern(b.dataset.tpl)
  tplPreview()
})
$("tpl-use").addEventListener("click", async () => {
  const paths = sel()
  try {
    const r = await api("/api/from_name", { paths, template: $("tpl").value.trim() })
    await refresh()
    toast.success(Tn(r.matched, "Fields taken from the name of 1 file", "Fields taken from the name of {n} files"), {
      description: T("You see them in the preview: only Apply writes them to the files.") + (r.missed ? " " + Tn(r.missed, "1 name didn't match.", "{n} names didn't match.") : ""),
      ...undoAction(),
    })
  } catch (e) { fail(e) }
})

// ------------------------------------------------------------------ ⌘A, columns

// ⌘A (Ctrl+A) selects every track in the list, except while typing in a field
document.addEventListener("keydown", (e) => {
  if (!(e.metaKey || e.ctrlKey) || e.altKey || e.key.toLowerCase() !== "a") return
  if (e.target.closest(`input, textarea, [contenteditable], ${DIALOGS}`)) return
  e.preventDefault()
  selected = new Set(visible().map((t) => t.path))
  selectionChanged().catch(fail)
})

// List and detail side by side, resizable (the width is remembered); stacked on narrow windows
const narrow = matchMedia("(max-width: 860px)")
function layoutSplit() {
  const split = $("split")
  split.setAttribute("orientation", narrow.matches ? "vertical" : "horizontal")
  split.setAttribute("auto-save-id", narrow.matches ? "cratefreak-split-v" : "cratefreak-split")
}
narrow.addEventListener("change", layoutSplit)
layoutSplit()

renderHead()
buildColumnMenu()

// ------------------------------------------------------------------ duplicates

const mb = (b) => `${(b / 1048576).toFixed(1)} MB`

// One track with copies elsewhere in the folder: list them, to choose which one to keep
function renderDupBox(one) {
  const box = $("dup-box")
  const copies = one && one.dup ? state.tracks.filter((t) => t.dup === one.dup) : []
  box.hidden = copies.length < 2
  if (box.hidden) return
  const reveal = T("Show in Finder")
  box.innerHTML = `<p class="dup-title">${icon("copy")}<span>${esc(T("This track is in the folder {n} times", { n: copies.length }))}</span></p>
    <ul>${copies.map((t) => `<li class="${t.path === one.path ? "me" : ""}">
      <span class="dup-file mono" title="${esc(t.rel)}">${esc(t.rel)}</span>
      <span class="muted">${esc(t.fmt.toUpperCase())} · ${t.secs ? mmss(t.secs) : "?"} · ${mb(t.size)}${t.path === one.path ? ` · ${esc(T("this one"))}` : ""}</span>
      ${withTip(reveal, `<button type="button" data-reveal="${esc(t.path)}" aria-label="${esc(reveal)}">${icon("folder-search")}</button>`)}
    </li>`).join("")}</ul>`
}
$("dup-box").addEventListener("click", (e) => {
  const b = e.target.closest("[data-reveal]")
  if (b) api("/api/reveal", { path: b.dataset.reveal }).catch(fail)
})

// ------------------------------------------------------------------ Freaky

// Simple commands in English or Italian ("remove the year and the bpm") become edits in the
// preview, on the selected tracks or, with "on all tracks", on every track in the list.
function freakyScope() {
  const n = selected.size
  $("freaky-scope").textContent = n
    ? Tn(n, "Write what to change: I'm working on the selected track.", "Write what to change: I'm working on the {n} selected tracks.")
    : T("Write what to change. No track selected: add “on all tracks” for the whole list.")
}
$("freaky-open").addEventListener("click", () => {
  freakyScope()
  $("freaky-reply").hidden = true
  setTimeout(() => $("freaky-text").focus(), 50)
})
$("freaky-examples").addEventListener("click", (e) => {
  const b = e.target.closest("button.chip")
  if (!b) return
  $("freaky-text").value = b.textContent
  $("freaky-text").focus()
})
$("freaky-form").addEventListener("submit", async (e) => {
  e.preventDefault()
  const text = $("freaky-text").value.trim()
  if (!text) return
  const reply = $("freaky-reply")
  reply.hidden = false
  reply.className = "freaky-reply muted"
  reply.textContent = T("Thinking…")
  setEnabled($("freaky-send"), false)
  try {
    const r = await api("/api/freaky", { text, paths: [...selected], all: visible().map((t) => t.path) })
    if (r.ok) {
      // done: the popover closes, a toast says what changed, the preview shows it
      reply.hidden = true
      $("freaky-text").value = ""
      $("freaky-pop").api?.close?.()
      toast.success(r.message, { description: T("Check the preview and press Apply."), ...undoAction() })
      selected = new Set(r.paths)
      keepSelected = true
      await refresh()
    } else {
      reply.className = "freaky-reply warn"
      reply.textContent = r.empty ? T("Select some tracks in the list, or write “on all tracks”.")
        : r.hint === "cover" ? T("I can remove the cover; a new one is chosen by clicking the cover.")
        : T("I didn't understand “{text}”. Try “remove …”, “clear …” or “set … to …”.", { text: r.hint && r.hint !== text ? r.hint : text })
    }
  } catch (err) { fail(err) } finally { setEnabled($("freaky-send"), true) }
})

// ------------------------------------------------------------------ Organize: copy / move into ordered folders
// The selected tracks (or all of them) go into folders named after their tags, in a folder
// other than the source: "{genre}/{artist}" → Destination/House/Kerri Chandler/…
// Tokens in English or Italian (state.name_tokens): the labels go by the canonical one.
const ORG_LABELS = { genre: T("Genre"), artist: T("Artist"), label: T("Label"), year: T("Year"), key: "Key", bpm: "BPM",
  album: "Album", remixer: "Remixer", catalog: T("Catalog"), initial: T("Initial"), format: T("Format") }
const orgLabel = (tok) => ORG_LABELS[nameToken(tok)] || tok
let org = { dest: "", paths: [], ok: false, seq: 0, timer: 0 }
const orgPattern = () => $("org-pattern").value.trim()
const orgMode = () => ($("org-mode").value === "move" ? "move" : "copy")
const orgName = (pat) => pat.split("/").map((lv) => lv.replace(/\{([^{}]+)\}/g, (_, t) => orgLabel(t)).trim())
  .filter(Boolean).join(" › ")

function renderOrgShown() {
  // only on the selected tracks: with nothing selected it stays off, so it never takes the whole folder by surprise
  setShown($("org-open"), state.tracks.length > 0)
  setEnabled($("org-open"), selected.size > 0)
  setTip($("org-open"), selected.size
    ? Tn(selected.size, "Copy or move the selected track into folders by genre, artist…", "Copy or move the {n} selected tracks into folders by genre, artist…")
    : T("Select the tracks to organize: copy or move them into folders by genre, artist…"))
}

function renderOrgPresets() {
  const o = state.organize || {}
  const pat = orgPattern()
  const chip = (p, custom) => {
    const pick = `<button type="button" class="chip${p.pattern === pat ? " on" : ""}" data-pattern="${esc(p.pattern)}"
      aria-pressed="${p.pattern === pat}" title="${esc(p.pattern)}">${esc(p.name)}</button>`
    const remove = T("Remove {name}", { name: p.name })
    return custom ? `<span class="chip-pair">${pick}${withTip(remove, `<button type="button" class="chip-x" data-remove="${esc(p.pattern)}"
      aria-label="${esc(remove)}">${icon("x")}</button>`)}</span>` : pick
  }
  $("org-presets").innerHTML = (o.builtin || []).map((p) => chip(p, false)).join("") + (o.presets || []).map((p) => chip(p, true)).join("")
  const known = [...(o.builtin || []), ...(o.presets || [])].some((p) => p.pattern === pat)
  setEnabled($("org-save"), !!pat && !known && org.ok)
}

function renderOrgDest() {
  const parts = org.dest.replace(/^\/Users\/[^/]+/, "~").split("/"), name = parts.pop()
  $("org-dest").innerHTML = org.dest ? `<strong>${esc(name)}</strong> <span class="muted">${esc(parts.join("/"))}</span>` : esc(T("No folder chosen"))
  $("org-dest").title = org.dest
  $("org-dest").classList.toggle("muted", !org.dest)
}

function renderOrgGo(total) {
  const n = total ?? org.paths.length
  $("org-go").textContent = orgMode() === "move" ? Tn(n, "Move 1 track", "Move {n} tracks") : Tn(n, "Copy 1 track", "Copy {n} tracks")
  setEnabled($("org-go"), org.ok && n > 0)
}

// what Organize works on: the selection, or the whole list (again after an undo)
function orgScope() {
  const scope = selTracks()
  org.paths = scope.map((t) => t.path)
  $("org-desc").textContent = Tn(scope.length, "The selected track goes into ordered folders, in a folder other than the source one.",
    "The {n} selected tracks go into ordered folders, in a folder other than the source one.")
  const pending = scope.filter((t) => t.n_changes).length
  $("org-pending").hidden = !pending
  $("org-pending").textContent = pending
    ? Tn(pending, "1 track has changes not written yet: the folders follow the tags in the file now. To use the new ones, press Apply first.",
      "{n} tracks have changes not written yet: the folders follow the tags in the file now. To use the new ones, press Apply first.")
    : ""
}

$("org-open").addEventListener("click", async () => {
  if (!selected.size) return
  const o = state.organize || {}
  orgScope()
  org.dest = o.dest || ""
  org.ok = false
  $("org-pattern").value = o.pattern || localizePattern("{genre}")
  $("org-pattern").placeholder = localizePattern("{genre}/{artist}")
  $("org-mode").setAttribute("value", "copy")          // always Copy first: moving is a choice each time
  $("org-tokens").innerHTML = (o.tokens || []).map((t) => `<button type="button" class="chip" data-token="${esc(t)}">${esc(orgLabel(t))}</button>`).join("")
  renderOrgDest(); renderOrgPresets(); renderOrgGo()
  await customElements.whenDefined("ui-dialog")
  $("org-dlg").api.open()
  orgPreview()
})

function orgPreviewSoon() {
  clearTimeout(org.timer)
  org.ok = false
  renderOrgGo()
  org.timer = setTimeout(orgPreview, 250)
}

function orgTree(nodes, depth = 0) {
  if (!nodes.length) return ""
  return `<ul${depth ? "" : ' role="tree"'}>` + nodes.map((n) => {
    const head = `${icon("folder")}<span class="org-name">${esc(n.name)}</span><span class="badge secondary">${n.count}</span>`
    if (!n.children.length) return `<li class="org-leaf">${head}</li>`
    return `<li><details${depth === 0 && nodes.length <= 12 ? " open" : ""}><summary>${head}</summary>${orgTree(n.children, depth + 1)}</details></li>`
  }).join("") + "</ul>"
}

async function orgPreview() {
  const seq = ++org.seq
  const pat = orgPattern()
  renderOrgPresets()
  $("org-notes").innerHTML = ""
  if (!org.dest) {
    $("org-status").textContent = T("Choose the destination folder to see where each track goes.")
    $("org-tree").innerHTML = ""
    org.ok = false
    return renderOrgGo()
  }
  try {
    const r = await api("/api/organize_preview", { paths: org.paths, dest: org.dest, pattern: pat })
    if (seq !== org.seq) return
    org.ok = true
    const root = org.dest.split("/").filter(Boolean).pop() || org.dest
    $("org-status").textContent = T("{tracks} in {folders}, inside {root}.", {
      tracks: Tn(r.total, "1 track", "{n} tracks"), folders: Tn(r.folders, "1 folder", "{n} folders"), root })
    $("org-tree").innerHTML = orgTree(r.tree)
    const notes = r.missing.map((m) => esc(Tn(m.count, "1 track without the field: it goes into “{folder}”.", "{n} tracks without the field: they go into “{folder}”.", { folder: m.label })))
    if (r.renamed) notes.push(esc(Tn(r.renamed, "1 track has the same name as another file in the same folder: it becomes “Name (2)”, no file is overwritten.",
      "{n} tracks have the same name as another file in the same folder: they become “Name (2)”, no file is overwritten.")) +
      (r.renamed_examples.length ? ` <span class="muted">${esc(T("E.g. {list}", { list: r.renamed_examples.join(", ") }))}</span>` : ""))
    $("org-notes").innerHTML = notes.map((x) => `<li>${x}</li>`).join("")
    renderOrgPresets()
    renderOrgGo(r.total)
  } catch (e) {
    if (seq !== org.seq) return
    org.ok = false
    $("org-status").textContent = e.message.charAt(0).toUpperCase() + e.message.slice(1)
    $("org-tree").innerHTML = ""
    renderOrgPresets()
    renderOrgGo()
  }
}

$("org-pattern").addEventListener("input", orgPreviewSoon)
$("org-mode").addEventListener("valuechange", () => renderOrgGo())
$("org-dest-pick").addEventListener("click", async () => {
  try {
    const { folder } = await api("/api/choose_folder", { prompt: T("Choose where to put the organized tracks") })
    if (!folder) return
    org.dest = folder.replace(/\/+$/, "")
    renderOrgDest()
    orgPreview()
  } catch (e) { fail(e) }
})
$("org-presets").addEventListener("click", async (e) => {
  const rm = e.target.closest("[data-remove]")
  if (rm) {
    e.preventDefault()
    const presets = (state.organize.presets || []).filter((p) => p.pattern !== rm.dataset.remove)
    try { state.organize.presets = (await api("/api/organize_presets", { presets })).presets } catch (err) { return fail(err) }
    return renderOrgPresets()
  }
  const b = e.target.closest("[data-pattern]")
  if (!b) return
  $("org-pattern").value = b.dataset.pattern
  orgPreview()
})
$("org-tokens").addEventListener("click", (e) => {
  const b = e.target.closest("[data-token]")
  if (!b) return
  const inp = $("org-pattern"), tok = `{${b.dataset.token}}`
  const v = inp.value, at = inp.selectionStart ?? v.length, end = inp.selectionEnd ?? at
  // at the end of the schema a field is a new level (a sub-folder); elsewhere it goes where the cursor is
  const add = at === v.length && v.trim() && !v.trimEnd().endsWith("/") ? `/${tok}` : tok
  inp.value = v.slice(0, at) + add + v.slice(end)
  inp.focus()
  inp.setSelectionRange(at + add.length, at + add.length)
  orgPreview()
})
$("org-save").addEventListener("click", async () => {
  const pattern = orgPattern()
  const presets = [...(state.organize.presets || []), { name: orgName(pattern), pattern }]
  try {
    state.organize.presets = (await api("/api/organize_presets", { presets })).presets
    renderOrgPresets()
    toast.success(T("Schema saved"), { description: T("“{name}” is with the ready-made schemas.", { name: orgName(pattern) }) })
  } catch (e) { fail(e) }
})

$("org-go").addEventListener("click", async () => {
  if (!org.ok) return
  const mode = orgMode(), pattern = orgPattern(), dest = org.dest, paths = [...org.paths]
  $("org-dlg").api.close()
  if (!audio.paused && mode === "move") audio.pause()
  const into = dest.split("/").pop()
  progOpen(mode === "move" ? Tn(paths.length, "Moving 1 track to {folder}…", "Moving {n} tracks to {folder}…", { folder: into })
    : Tn(paths.length, "Copying 1 track to {folder}…", "Copying {n} tracks to {folder}…", { folder: into }))
  const batch = String(Date.now())        // one Organize = one step to undo
  const rel = new Map(state.tracks.map((t) => [t.path, t.rel]))
  const CHUNK = 20
  let ok = 0
  const errors = []
  for (let i = 0; i < paths.length; i += CHUNK) {
    const part = paths.slice(i, i + CHUNK)
    progStep(i, paths.length, CHUNK, rel.get(part[0]) || part[0])
    try {
      const { results } = await api("/api/organize_run", { paths: part, dest, pattern, mode, batch })
      for (const r of results) r.ok ? ok++ : errors.push(`${rel.get(r.path) || r.path}: ${r.error}`)
    } catch (e) { part.forEach((p) => errors.push(`${rel.get(p) || p}: ${e.message}`)) }
  }
  await api("/api/organize_done", { mode }).catch(() => {})
  if (mode === "move") selected.clear()
  await refresh()
  const done = mode === "move" ? Tn(ok, "1 track moved", "{n} tracks moved") : Tn(ok, "1 track copied", "{n} tracks copied")
  progDone(T("{done} to {folder}.", { done, folder: dest.replace(/^\/Users\/[^/]+/, "~") }), errors, ok > 0)
})
