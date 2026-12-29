// Interface language: the page is written in English and translated here with the catalog the
// app serves (/api/i18n, the same one the server uses; see cratefreak/i18n.py).
//   T("Track updated")                          -> "Brano aggiornato"
//   T("Data from {source}", { source })         -> "Dati da Beatport"
//   Tn(n, "{n} track", "{n} tracks")            -> "3 brani"
// Plurals are keyed by the English plural form. Keep the English text in a plain "…" string
// literal inside T() / Tn(): the tests read the strings from the code to check the catalog.

let data = { lang: "en", messages: {} }
try { data = await (await fetch("/api/i18n")).json() } catch { /* English */ }
const messages = data.messages || {}

export const lang = data.lang || "en"
export const languages = data.languages || { en: "English", it: "Italiano" }

const fill = (text, params) => params
  ? text.replace(/\{(\w+)\}/g, (m, k) => (k in params ? String(params[k]) : m))
  : text

export function T(text, params) {
  const got = messages[text]
  return fill(typeof got === "string" ? got : text, params)
}

export function Tn(n, one, other, params) {
  const got = messages[other]
  const form = got && typeof got === "object" ? got[n === 1 ? "one" : "other"] : null
  return fill(form || (n === 1 ? one : other), { n, ...params })
}

// Numbers and sorting follow the language too
export const collator = new Intl.Collator(lang, { numeric: true, sensitivity: "base" })

// The static page: every text and title / aria-label / placeholder / payload is its own English key.
const ATTRS = ["title", "aria-label", "placeholder", "payload"]   // payload: the text of a tooltip
function translateNode(root) {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode: (n) => n.parentElement?.closest("script, style, code") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT,
  })
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const key = n.nodeValue.replace(/\s+/g, " ").trim()
    const got = key && messages[key]
    if (typeof got === "string") n.nodeValue = n.nodeValue.replace(/\S(?:[\s\S]*\S)?/, got)
  }
  for (const el of root.querySelectorAll(ATTRS.map((a) => `[${a}]`).join(","))) {
    for (const a of ATTRS) {
      const v = el.getAttribute(a)
      const got = v && messages[v.replace(/\s+/g, " ").trim()]
      if (typeof got === "string") el.setAttribute(a, got)
    }
  }
}

export function translatePage() {
  document.documentElement.lang = lang
  if (Object.keys(messages).length) {
    translateNode(document.body)
    for (const t of document.querySelectorAll("template")) translateNode(t.content)
  }
  document.documentElement.classList.remove("i18n-pending")
}
