// A small thank you in Settings → About. The picture is asked for only when it is needed.
const NAME = "Matthew Tronca"
const TIME = 2000
// The picture is cut at the bottom: it stays low enough to never show that edge.
const at = (y, turn, offset, easing = "ease-in-out") => ({ transform: `translateY(${y}%) rotate(${turn}deg)`, offset, easing })
const POP = [
  at(106, 8, 0, "cubic-bezier(0.23, 1, 0.32, 1)"),
  at(0, -4, 0.2),
  at(5, 2, 0.32), at(1, -3, 0.45), at(5, 2, 0.58), at(1, -2, 0.7),      // two nods, on the beat
  at(3, 0, 0.8), at(0, -1, 0.86, "cubic-bezier(0.55, 0, 1, 0.45)"),
  at(106, 6, 1),
]
const FADE = [{ opacity: 0 }, { opacity: 1, offset: 0.1 }, { opacity: 1, offset: 0.9 }, { opacity: 0 }]

/** Makes the name inside `line` clickable (after the translation: it is the same in every language). */
export function befriend(line, isCalm) {
  const text = [...line.childNodes].find((n) => n.nodeType === Node.TEXT_NODE && n.nodeValue.includes(NAME))
  if (!text) return
  const name = text.splitText(text.nodeValue.indexOf(NAME))
  name.splitText(NAME.length)
  const button = document.createElement("button")
  button.type = "button"
  button.className = "friend-name"
  name.replaceWith(button)
  button.append(name)

  let busy = false
  button.addEventListener("click", async () => {
    if (busy) return
    busy = true
    const img = new Image()
    img.className = "friend"
    img.alt = ""
    img.src = "friend.webp"
    try {
      await img.decode()
      line.closest('[data-slot$="dialog-content"]').append(img)
      await img.animate(isCalm() ? FADE : POP, { duration: TIME, fill: "both" }).finished
    } catch { /* only a detail: nothing to report */ } finally {
      img.remove()
      busy = false
    }
  })
}
