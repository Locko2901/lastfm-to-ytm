/**
 * Settings: each setting shows its name and its control; its explanation sits in a tip behind a small
 * question mark beside the name (as reel's Settings do).
 *
 * Words marked with data-docs ("<page>#<anchor>" in the docs) move into a tip that opens on hover or
 * keyboard focus. A click or a tap keeps it open until Esc or a click elsewhere; one is open at a
 * time, always inside the window and the dialog. It ends with "More in the docs", the setting's own
 * entry. The question mark goes beside the row's name (its label, or a group's name), beside the
 * heading for data-tip-at="section" or "subsection", or beside the element data-tip-for names in its
 * section. What tells the current state (connected, configured, warnings) has no data-docs and stays.
 */
import { _ } from "./i18n.js"

const ICON =
  '<svg class="tip-icon" viewBox="0 0 16 16" aria-hidden="true" focusable="false"><circle cx="8" cy="8" r="6.25"/><path d="M6.3 6.4a1.75 1.75 0 1 1 2.45 1.6c-.47.21-.75.6-.75 1.1v.35"/><path d="M8 11.45v.05"/></svg>'

const CLOSE_DELAY_MS = 180
const TIP_WIDTH = 320

let count = 0
let open = null
let closeTimer = 0
let quiet = false
let bound = false

/** The docs address of "<page>#<anchor>", under the app's docs (data-docs-url on the page). */
export function docsHref(where) {
  const base = document.body.dataset.docsUrl || ""
  const [page, anchor] = String(where).split("#")
  return `${base}${page}/${anchor ? `#${anchor}` : ""}`
}

function text(el) {
  return (el?.textContent || "").replace(/\s+/g, " ").trim()
}

function control(group) {
  return group?.querySelector('input:not([type="hidden"]), select, textarea') || null
}

/** Where the question mark goes for these words, and the control they describe. */
function placeFor(words) {
  const section = words.closest(".settings-section") || document
  if (words.dataset.tipFor) {
    const target = section.querySelector(words.dataset.tipFor)
    return target ? { name: target, insert: tip => target.after(...tip), describes: target } : null
  }
  if (words.dataset.tipAt === "section") {
    const heading = words.closest(".settings-section")?.querySelector(":scope > .settings-section-title")
    if (!heading) return null
    const name = heading.querySelector(".settings-section-toggle") || heading
    const chevron = heading.querySelector(".settings-section-chevron")
    return { name, insert: tip => (chevron ? chevron.before(...tip) : heading.append(...tip)) }
  }
  if (words.dataset.tipAt === "subsection") {
    const heading = words.closest(".settings-subsection")?.querySelector(":scope > .settings-subsection-title")
    return heading ? { name: heading, insert: tip => heading.append(...tip) } : null
  }
  const group = words.closest(".form-group")
  const label = group?.querySelector(":scope > label")
  if (label) {
    const wrap = document.createElement("div")
    wrap.className = "setting-name"
    const box = group.classList.contains("form-group-checkbox") ? label.querySelector('input[type="checkbox"]') : null
    if (box) {
      // The checkbox leaves its label (which now points at it), so the question mark can sit by the name.
      wrap.classList.add("setting-check")
      if (!box.id) box.id = `tip-box-${count}`
      label.htmlFor = box.id
    }
    return {
      name: label,
      insert: tip => {
        label.before(wrap)
        wrap.append(label, ...tip)
        if (box) wrap.append(box)
      },
      describes: box || control(group),
    }
  }
  const strong = words.closest(".data-mgmt-label")?.querySelector(":scope > strong")
  if (strong) {
    const wrap = document.createElement("span")
    wrap.className = "setting-name"
    return {
      name: strong,
      insert: tip => {
        strong.before(wrap)
        wrap.append(strong, ...tip)
      },
    }
  }
  return null
}

/** Words that are not a span (a paragraph) become one, so the tip fits beside a heading too. */
function asSpan(words) {
  if (words.tagName === "SPAN") return words
  const span = document.createElement("span")
  span.className = words.className
  for (const [key, value] of Object.entries(words.dataset)) span.dataset[key] = value
  span.append(...words.childNodes)
  words.replaceWith(span)
  return span
}

/** Every explanation under ``root`` marked with data-docs gets its question mark (once). */
export function enhanceTips(root = document) {
  for (const marked of root.querySelectorAll("[data-docs]:not(.tip-words)")) {
    const where = placeFor(marked)
    if (!where) continue
    count += 1
    const id = `tip-${count}`
    const words = asSpan(marked)
    words.classList.add("tip-words")
    words.removeAttribute("style")
    words.id = words.id || `${id}-words`

    const btn = document.createElement("button")
    btn.type = "button"
    btn.className = "tip-btn"
    btn.innerHTML = ICON
    btn.setAttribute("aria-label", _("About %(name)s", { name: text(where.name) }))
    btn.setAttribute("aria-expanded", "false")
    btn.setAttribute("aria-controls", id)
    btn.setAttribute("aria-describedby", words.id)

    const tip = document.createElement("span")
    tip.className = "tip"
    tip.id = id
    const more = document.createElement("a")
    more.className = "tip-more"
    more.href = docsHref(words.dataset.docs)
    more.target = "_blank"
    more.rel = "noopener noreferrer"
    more.textContent = _("More in the docs")
    tip.append(words, more)

    where.insert([btn, tip])
    if (where.describes && where.describes !== btn) {
      const ids = (where.describes.getAttribute("aria-describedby") || "").split(/\s+/).filter(Boolean)
      where.describes.setAttribute("aria-describedby", [...ids, words.id].join(" "))
    }
  }
}

/** The area a tip stays inside: the window, and the dialog when it is in one. */
function bounds(btn) {
  const vw = document.documentElement.clientWidth
  const margin = vw < 600 ? 12 : 8
  const box = { left: margin, top: margin, right: vw - margin, bottom: window.innerHeight - margin }
  const dialog = btn.closest(".modal")
  if (dialog) {
    const r = dialog.getBoundingClientRect()
    box.left = Math.max(box.left, r.left + margin)
    box.top = Math.max(box.top, r.top + margin)
    box.right = Math.min(box.right, r.right - margin)
    box.bottom = Math.min(box.bottom, r.bottom - margin)
  }
  return box
}

function place(btn, tip) {
  const box = bounds(btn)
  const width = Math.max(160, Math.min(TIP_WIDTH, box.right - box.left))
  tip.style.width = `${width}px`
  const r = btn.getBoundingClientRect()
  const height = tip.offsetHeight
  const left = Math.min(Math.max(box.left, r.left - 10), box.right - width)
  let top = r.bottom + 6
  if (top + height > box.bottom) {
    top = r.top - 6 - height >= box.top ? r.top - 6 - height : Math.max(box.top, box.bottom - height)
  }
  tip.style.left = `${Math.round(left)}px`
  tip.style.top = `${Math.round(top)}px`
}

/** True while the question mark is in sight in its scrolling area (it can scroll out under an open tip). */
function inSight(btn) {
  const area = btn.closest(".settings-pages, .modal-body")
  if (!area) return true
  const a = area.getBoundingClientRect()
  const r = btn.getBoundingClientRect()
  return r.bottom > a.top && r.top < a.bottom && r.width > 0
}

function show(btn, pinned) {
  clearTimeout(closeTimer)
  const tip = document.getElementById(btn.getAttribute("aria-controls"))
  if (!tip) return
  if (open && open.btn !== btn) hide()
  const keep = Boolean(pinned) || Boolean(open && open.btn === btn && open.pinned)
  tip.classList.add("open")
  btn.setAttribute("aria-expanded", "true")
  btn.classList.toggle("pinned", keep)
  open = { btn, tip, pinned: keep }
  place(btn, tip)
}

export function hideTip() {
  hide()
}

function hide() {
  clearTimeout(closeTimer)
  if (!open) return
  open.tip.classList.remove("open")
  open.btn.setAttribute("aria-expanded", "false")
  open.btn.classList.remove("pinned")
  open = null
}

// A short wait, so the pointer can cross from the question mark to the tip's link.
function later() {
  clearTimeout(closeTimer)
  closeTimer = setTimeout(() => {
    if (open && !open.pinned) hide()
  }, CLOSE_DELAY_MS)
}

const tipOf = target => target?.closest?.(".tip")
const btnOf = target => target?.closest?.(".tip-btn")

export function bindTips() {
  if (bound) return
  bound = true
  document.addEventListener("pointerover", e => {
    if (e.pointerType !== "mouse") return
    const btn = btnOf(e.target)
    if (btn) {
      if (!open || open.btn !== btn) show(btn, false)
      else clearTimeout(closeTimer)
      return
    }
    if (open && tipOf(e.target) === open.tip) clearTimeout(closeTimer)
  })
  document.addEventListener("pointerout", e => {
    if (e.pointerType !== "mouse" || !open || open.pinned) return
    const from = btnOf(e.target) || tipOf(e.target)
    const to = btnOf(e.relatedTarget) || tipOf(e.relatedTarget)
    if (from && (from === open.btn || from === open.tip) && to !== open.btn && to !== open.tip) later()
  })
  document.addEventListener("click", e => {
    const btn = btnOf(e.target)
    if (btn) {
      e.preventDefault()
      if (open && open.btn === btn && open.pinned) hide()
      else show(btn, true)
      return
    }
    if (open && tipOf(e.target) !== open.tip) hide()
  })
  document.addEventListener("focusin", e => {
    const btn = btnOf(e.target)
    if (btn && quiet) {
      quiet = false
      return
    }
    if (btn?.matches(":focus-visible")) {
      show(btn, false)
      return
    }
    if (open && !open.pinned && tipOf(e.target) !== open.tip && e.target !== open.btn) hide()
  })
  document.addEventListener("focusout", e => {
    if (!open || open.pinned) return
    const to = e.relatedTarget
    if (to && (to === open.btn || open.tip.contains(to))) return
    if (e.target === open.btn || open.tip.contains(e.target)) later()
  })
  document.addEventListener(
    "keydown",
    e => {
      if (e.key !== "Escape" || !open) return
      const back = open.tip.contains(document.activeElement) ? open.btn : null
      hide()
      // Back on the question mark, without opening its tip again; the dialog stays open.
      if (back) {
        quiet = true
        back.focus()
        quiet = false
      }
      e.stopPropagation()
      e.preventDefault()
    },
    true,
  )
  const follow = () => {
    if (!open) return
    if (inSight(open.btn)) place(open.btn, open.tip)
    else hide()
  }
  document.addEventListener("scroll", follow, { capture: true, passive: true })
  window.addEventListener("resize", follow)
}
