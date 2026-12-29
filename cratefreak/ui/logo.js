// The logo in motion. The groove of the record and the "c" of the name are the same shape, so they
// move as one piece: same angle, same speed, same moment. While they turn the groove opens into that
// "c"; as they slow down it goes back to the smile, and the hole winks. Both turn on their own
// center, which never moves: it is the rest of the name that makes room for the "c".
//
// It moves to say something: the app is working (steady turn), it is done (back to the smile). Every
// movement starts from the current angle and speed, so one can take over from another without a jump.
// With "Reduce motion" on nothing turns: while the app works the record fades gently instead.

const RPM = 200                          // degrees per second: 33⅓ turns a minute, as an LP
const TILT = 60.65                       // the "c" in the record is turned this much from the one in the name
const ROOM = 16                          // between the turning "c" and the "r", in units of the whole logo
// Radii in the 288-unit box of the record: the groove is a little wider in the small sizes, up to 40 px
const SMALL = { hole: 36, inner: 71, outer: 115 }, LARGE = { hole: 33, inner: 72, outer: 114 }
const MIDDLE = 93                        // of the groove, the same in both
// The two ends of the groove: angle of each end and direction of its cut, in degrees, clockwise from 3 o'clock
const SMILE = [19.7, 0, 219, 225]
const LETTER = [-21.15, -15.65, 259.85, 254.35]

const rad = (deg) => (deg * Math.PI) / 180
const clamp = (x) => Math.min(1, Math.max(0, x))
const smooth = (x) => { x = clamp(x); return x * x * x * (10 + x * (6 * x - 15)) }
// Pulls away gently and comes to rest slowly, like a record let go by hand
const glide = (x) => { x = clamp(x); return 1 - (1 - x) ** 4 * (1 + 4 * x) }
// Uses up a speed that is already there: starts at 1, slows to 0 and comes back to where it was
const coast = (x) => { x = clamp(x); return x * (1 + x * x * (-6 + x * (8 - 3 * x))) }
const wink = (t) => (t > 0 && t < 0.26 ? Math.sin((Math.PI * t) / 0.26) ** 2 : 0)

// Where the straight cut through the groove at angle `at`, in direction `cut`, meets the circle of radius r
function corner(at, cut, r) {
  const x = MIDDLE * Math.cos(rad(at)), y = MIDDLE * Math.sin(rad(at))
  const dx = Math.cos(rad(cut)), dy = Math.sin(rad(cut))
  const b = x * dx + y * dy
  const k = -b + Math.sqrt(b * b + r * r - MIDDLE * MIDDLE)
  return `${(144 + x + k * dx).toFixed(2)} ${(144 + y + k * dy).toFixed(2)}`
}
const circle = (r) => `M${144 + r} 144A${r} ${r} 0 1 1 ${144 - r} 144A${r} ${r} 0 1 1 ${144 + r} 144Z`

/** Outline of the record; open: 0 the smile, 1 the "c" of the name. Drawn with the even-odd rule. */
export function record(open, { hole, inner, outer } = SMALL) {
  const [a, cutA, b, cutB] = SMILE.map((v, i) => v + (LETTER[i] - v) * open)
  return `${circle(144)}${circle(hole)}M${corner(a, cutA, outer)}A${outer} ${outer} 0 1 1 ${corner(b, cutB, outer)}` +
    `L${corner(b, cutB, inner)}A${inner} ${inner} 0 1 0 ${corner(a, cutA, inner)}Z`
}

/** The record inside `box` (two .brand-lid and a .brand-disc), at `angle` degrees and with the lids down by `lid`. */
function painter(box, cut) {
  const disc = box.querySelector(".brand-disc"), [top, bottom] = box.querySelectorAll(".brand-lid")
  let drawn = 0
  return (angle, open, lid) => {
    disc.setAttribute("transform", `rotate(${(angle + TILT * open).toFixed(2)} 144 144)`)
    if (open !== drawn) disc.setAttribute("d", record(open, cut))      // while it turns the shape stays the same
    drawn = open
    top.setAttribute("height", 42 * lid)
    bottom.setAttribute("height", 42 * lid)
    bottom.setAttribute("y", 184 - 42 * lid)
  }
}

/** Moves what `pose(angle, open, lid)` draws. `disc` is what fades when `calm()` says less motion. */
function turntable(pose, disc, calm) {
  let angle = 0, speed = 0                 // of the "c"
  let open = 0, pace = 0                   // how much the groove is a "c", and how fast that changes
  let move = null, began = 0, shown = 0, last = 0, turning = false, fade = null

  function rest() {
    angle = speed = open = pace = 0
    move = null
    pose(0, 0, 0)
  }
  function frame(now) {
    if (!move) return
    if (calm()) { rest(); if (turning) breathe(); return }     // turned on while it moves
    shown = now
    const t = Math.max(0, (now - began) / 1000)
    const [a, o, lid = 0, done = false] = move(t)
    if (t > last) { speed = (a - angle) / (t - last); pace = (o - open) / (t - last) }
    last = t
    angle = a
    open = o
    if (done) return rest()
    pose(angle, open, lid)
    requestAnimationFrame(frame)
  }
  function play(next) {
    if (calm()) return
    const idle = !move
    move = next
    began = idle ? performance.now() : shown     // no frame stands still when a movement takes over
    last = 0
    if (idle) requestAnimationFrame(frame)
  }
  function breathe() {
    fade = disc.animate({ opacity: [1, 0.45, 1] }, { duration: 2000, iterations: Infinity, easing: "ease-in-out" })
  }

  return {
    /** One turn when the app opens: the record starts as the "c" and stops on the smile. */
    start() {
      const time = 1.7
      play((t) => {
        const left = 1 - glide(t / time)
        return [-360 * left, left, wink(t - 1.42), t >= time]
      })
    },
    /** A quick touch, there and back: for what happens often. Only from rest. */
    nudge() {
      if (move) return
      const time = 0.32
      play((t) => { const x = clamp(t / time); return [-15 * 6.75 * x * (1 - x) ** 2, 0, 0, t >= time] })
    },
    /** On: turns at 33⅓ rpm. Off: slows down and lands upright, on the smile; `quick` when you are waiting for it. */
    spin(on, quick = false) {
      if (on === turning) return
      turning = on
      if (on && calm()) return breathe()
      if (fade) {                          // ends the breath it is in, then stays solid
        fade.effect.updateTiming({ iterations: fade.effect.getComputedTiming().currentIteration + 1 })
        fade.updatePlaybackRate(3)
        fade = null
      }
      angle %= 360
      const from = angle, was = open, push = speed, drift = pace
      if (on) {
        const lag = 0.35, time = 0.7
        play((t) => [
          from + RPM * t + (push - RPM) * lag * (1 - Math.exp(-t / lag)),
          was + (1 - was) * smooth(t / time) + drift * time * coast(t / time),
        ])
      } else if (move) {
        // quick: the shortest way for the eye, which sees the groove lean by TILT as it closes
        const time = quick ? 0.6 : 1.6, close = quick ? glide : smooth, blink = quick ? 0.44 : 1.34
        const way = quick ? (from > 120 ? 360 : 0) - from : 360 - from + (from > 200 ? 360 : 0)
        play((t) => {
          const x = t / time
          return [from + way * close(x) + push * time * coast(x), was * (1 - close(x)) + drift * time * coast(x),
            wink(t - blink), t >= Math.max(time, blink + 0.26)]
        })
      }
    },
  }
}

/** Makes the logo in `svg` (brand-wide.svg) move. `calm()` tells if the Mac asks for less motion. */
export function animateLogo(svg, calm = () => false) {
  const letter = svg.querySelector(".brand-c"), rest = svg.querySelector(".brand-rest"), paint = painter(svg, SMALL)
  const [cx, cy] = letter.dataset.center.split(" ")
  return turntable((angle, open, lid) => {
    paint(angle, open, lid)
    letter.setAttribute("transform", `rotate(${angle.toFixed(2)} ${cx} ${cy})`)
    // turned round, the "c" would nearly touch the "r": the other letters stay a little to the right
    // as long as it turns, and come back as it gets upright
    const room = ROOM * (1 - (1 - open) * ((1 + Math.cos(rad(angle))) / 2) ** 12)
    rest.setAttribute("transform", `translate(${room.toFixed(2)} 0)`)
  }, svg.querySelector(".brand-disc"), calm)
}

/** Puts the record alone in `box`, `size` px wide, and makes it move with the same movements. */
export function animateDisc(box, size, calm = () => false) {
  const cut = size > 40 ? LARGE : SMALL
  box.innerHTML = `<svg viewBox="0 0 288 288" width="${size}" height="${size}" fill="var(--brand-freak)" aria-hidden="true">` +
    `<path class="brand-disc" fill-rule="evenodd" d="${record(0, cut)}"/>` +
    `<rect class="brand-lid" x="104" y="104" width="80" height="0"/><rect class="brand-lid" x="104" y="184" width="80" height="0"/></svg>`
  return turntable(painter(box, cut), box.querySelector(".brand-disc"), calm)
}
