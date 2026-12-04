/**
 * The app's tooltip component: one look (tooltips.css), two kinds.
 *
 * - The simple tooltip: an element with data-tooltip="text" (a title attribute becomes one) shows its
 *   text on hover after a short delay, in the one shared element with role="tooltip".
 * - The rich tip: a button with data-tooltip-rich whose aria-controls names an element of class
 *   "tooltip tooltip-rich" beside it (tips.js makes both). Its words may hold a link. It opens on hover
 *   and on keyboard focus; a click or a tap keeps it open until Esc or a click elsewhere.
 *
 * One is open at a time: a rich tip closes the simple tooltip, and no simple tooltip shows while a rich
 * tip is open. Both stay inside the window, a rich tip also inside its dialog, and the arrow points at
 * what they belong to. Esc closes an open rich tip before anything else (the dialog stays open).
 */

let tooltipElement = null
let showTimeout = null
let hideTimeout = null
const SHOW_DELAY = 400
const HIDE_DELAY = 100
const OFFSET = 8
const RICH_CLOSE_DELAY = 180
const RICH_MAX_WIDTH = 320

let rich = null
let richCloseTimer = null
let quiet = false

function ensureTooltipElement() {
  if (!tooltipElement) {
    tooltipElement = document.createElement("div")
    tooltipElement.className = "tooltip"
    tooltipElement.setAttribute("role", "tooltip")
    document.body.appendChild(tooltipElement)
  }
  return tooltipElement
}

function windowBounds() {
  return { left: OFFSET, top: OFFSET, right: window.innerWidth - OFFSET, bottom: window.innerHeight - OFFSET }
}

/** The window, and the dialog when ``target`` is in one. */
function dialogBounds(target) {
  const bounds = windowBounds()
  const dialog = target.closest(".modal")
  if (dialog) {
    const r = dialog.getBoundingClientRect()
    bounds.left = Math.max(bounds.left, r.left + OFFSET)
    bounds.top = Math.max(bounds.top, r.top + OFFSET)
    bounds.right = Math.min(bounds.right, r.right - OFFSET)
    bounds.bottom = Math.min(bounds.bottom, r.bottom - OFFSET)
  }
  return bounds
}

/**
 * Place ``tooltip`` (position: fixed) by ``target`` inside ``bounds``: on the ``prefer``red side of
 * it (above or below), on the other one when it doesn't fit there, beside it when neither fits.
 */
function placeTooltip(tooltip, target, bounds, prefer = "top") {
  const rect = target.getBoundingClientRect()
  const box = tooltip.getBoundingClientRect()
  const above = rect.top - box.height - OFFSET
  const below = rect.bottom + OFFSET
  const fits = { top: above >= bounds.top, bottom: below + box.height <= bounds.bottom }
  const other = prefer === "top" ? "bottom" : "top"
  let position = ""
  if (fits[prefer]) position = prefer
  else if (fits[other]) position = other
  let left = rect.left + (rect.width - box.width) / 2
  let top = position === "top" ? above : below

  if (!position) {
    top = rect.top + (rect.height - box.height) / 2
    left = rect.right + OFFSET
    position = "right"
    if (left + box.width > bounds.right) {
      left = rect.left - box.width - OFFSET
      position = "left"
    }
  }

  const clampedLeft = Math.max(bounds.left, Math.min(left, bounds.right - box.width))
  top = Math.max(bounds.top, Math.min(top, bounds.bottom - box.height))

  tooltip.style.left = `${clampedLeft}px`
  tooltip.style.top = `${top}px`
  tooltip.setAttribute("data-position", position)

  if (position === "top" || position === "bottom") {
    const targetCenter = rect.left + rect.width / 2
    const arrowOffset = targetCenter - clampedLeft
    const clamped = Math.max(12, Math.min(arrowOffset, box.width - 12))
    tooltip.style.setProperty("--arrow-offset", `${clamped}px`)
  } else {
    tooltip.style.removeProperty("--arrow-offset")
  }
}

function showTooltip(target) {
  const text = target.getAttribute("data-tooltip")
  if (!text || rich) return

  clearTimeout(hideTimeout)

  showTimeout = setTimeout(() => {
    if (rich) return
    const tooltip = ensureTooltipElement()
    tooltip.textContent = text

    tooltip.style.visibility = "hidden"
    tooltip.classList.add("visible")

    requestAnimationFrame(() => {
      placeTooltip(tooltip, target, windowBounds())
      tooltip.style.visibility = ""
    })
  }, SHOW_DELAY)
}

function hideTooltip() {
  clearTimeout(showTimeout)

  hideTimeout = setTimeout(() => {
    if (tooltipElement) {
      tooltipElement.classList.remove("visible")
    }
  }, HIDE_DELAY)
}

function hideTooltipNow() {
  clearTimeout(showTimeout)
  if (tooltipElement) {
    tooltipElement.classList.remove("visible")
  }
}

function convertTitleAttributes() {
  const elements = document.querySelectorAll("[title]")
  for (const el of elements) {
    const title = el.getAttribute("title")
    if (title && !el.hasAttribute("data-tooltip")) {
      el.setAttribute("data-tooltip", title)
      el.removeAttribute("title")
    }
  }
}

// The rich tip

function placeRich(btn, tip) {
  const bounds = dialogBounds(btn)
  tip.style.maxWidth = `${Math.min(RICH_MAX_WIDTH, bounds.right - bounds.left)}px`
  placeTooltip(tip, btn, bounds, "bottom")
}

function scrollingArea(el) {
  for (let parent = el.parentElement; parent; parent = parent.parentElement) {
    const overflow = getComputedStyle(parent).overflowY
    if ((overflow === "auto" || overflow === "scroll") && parent.scrollHeight > parent.clientHeight) return parent
  }
  return null
}

/** True while ``btn`` is in sight in its scrolling area (it can scroll away under an open tip). */
function inSight(btn) {
  const area = scrollingArea(btn)
  if (!area) return true
  const a = area.getBoundingClientRect()
  const r = btn.getBoundingClientRect()
  return r.width > 0 && r.bottom > a.top && r.top < a.bottom
}

function openRich(btn, pinned) {
  clearTimeout(richCloseTimer)
  const tip = document.getElementById(btn.getAttribute("aria-controls"))
  if (!tip) return
  if (rich && rich.btn !== btn) closeRichTip()
  hideTooltipNow()
  const keep = Boolean(pinned) || Boolean(rich && rich.btn === btn && rich.pinned)
  btn.setAttribute("aria-expanded", "true")
  btn.classList.toggle("pinned", keep)
  rich = { btn, tip, pinned: keep }
  placeRich(btn, tip)
  tip.classList.add("visible")
}

/** Close the open rich tip, if there is one. */
export function closeRichTip() {
  clearTimeout(richCloseTimer)
  if (!rich) return
  rich.tip.classList.remove("visible")
  rich.btn.setAttribute("aria-expanded", "false")
  rich.btn.classList.remove("pinned")
  rich = null
}

// A short wait, so the pointer can cross from the button to the tip's link.
function closeRichLater() {
  clearTimeout(richCloseTimer)
  richCloseTimer = setTimeout(() => {
    if (rich && !rich.pinned) closeRichTip()
  }, RICH_CLOSE_DELAY)
}

const richTipOf = target => target?.closest?.(".tooltip-rich")
const richButtonOf = target => target?.closest?.("[data-tooltip-rich]")

function bindRichTips() {
  document.addEventListener("pointerover", e => {
    if (e.pointerType !== "mouse") return
    const btn = richButtonOf(e.target)
    if (btn) {
      if (!rich || rich.btn !== btn) openRich(btn, false)
      else clearTimeout(richCloseTimer)
      return
    }
    if (rich && richTipOf(e.target) === rich.tip) clearTimeout(richCloseTimer)
  })
  document.addEventListener("pointerout", e => {
    if (e.pointerType !== "mouse" || !rich || rich.pinned) return
    const from = richButtonOf(e.target) || richTipOf(e.target)
    const to = richButtonOf(e.relatedTarget) || richTipOf(e.relatedTarget)
    if (from && (from === rich.btn || from === rich.tip) && to !== rich.btn && to !== rich.tip) closeRichLater()
  })
  document.addEventListener("click", e => {
    const btn = richButtonOf(e.target)
    if (btn) {
      e.preventDefault()
      if (rich && rich.btn === btn && rich.pinned) closeRichTip()
      else openRich(btn, true)
      return
    }
    if (rich && richTipOf(e.target) !== rich.tip) closeRichTip()
  })
  document.addEventListener("focusin", e => {
    const btn = richButtonOf(e.target)
    if (btn && quiet) {
      quiet = false
      return
    }
    if (btn?.matches(":focus-visible")) {
      openRich(btn, false)
      return
    }
    if (rich && !rich.pinned && richTipOf(e.target) !== rich.tip && e.target !== rich.btn) closeRichTip()
  })
  document.addEventListener("focusout", e => {
    if (!rich || rich.pinned) return
    const to = e.relatedTarget
    if (to && (to === rich.btn || rich.tip.contains(to))) return
    if (e.target === rich.btn || rich.tip.contains(e.target)) closeRichLater()
  })
  document.addEventListener(
    "keydown",
    e => {
      if (e.key !== "Escape" || !rich) return
      const back = rich.tip.contains(document.activeElement) ? rich.btn : null
      closeRichTip()
      // Back on the button, without opening its tip again; the dialog stays open.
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
    if (!rich) return
    if (inSight(rich.btn)) placeRich(rich.btn, rich.tip)
    else closeRichTip()
  }
  document.addEventListener("scroll", follow, { capture: true, passive: true })
  window.addEventListener("resize", follow)
}

export function initTooltips() {
  convertTitleAttributes()
  bindRichTips()

  document.addEventListener(
    "mouseenter",
    e => {
      if (!e.target?.closest) return
      const target = e.target.closest("[data-tooltip]")
      if (target) {
        showTooltip(target)
      }
    },
    true,
  )

  document.addEventListener(
    "mouseleave",
    e => {
      if (!e.target?.closest) return
      const target = e.target.closest("[data-tooltip]")
      if (target) {
        hideTooltip()
      }
    },
    true,
  )

  document.addEventListener("scroll", hideTooltip, true)

  document.addEventListener("click", hideTooltipNow, true)

  const observer = new MutationObserver(mutations => {
    let shouldConvert = false
    for (const mutation of mutations) {
      if (mutation.type === "childList" && mutation.addedNodes.length) {
        shouldConvert = true
        break
      }
      if (mutation.type === "attributes" && mutation.attributeName === "title") {
        shouldConvert = true
        break
      }
    }
    if (shouldConvert) {
      convertTitleAttributes()
    }
  })

  observer.observe(document.body, {
    childList: true,
    subtree: true,
    attributes: true,
    attributeFilter: ["title"],
  })
}
