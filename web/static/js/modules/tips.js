/**
 * Settings and the dialogs: each setting shows its name and its control; its explanation sits in a
 * rich tip behind a small question mark beside the name (as reel's Settings do).
 *
 * Words marked with data-docs ("<page>#<anchor>" in the docs) move into a tip that ends with "More in
 * the docs", the setting's own entry. The question mark goes beside the row's name (its label, or a
 * group's name), beside the heading for data-tip-at="section" or "subsection", or beside the element
 * data-tip-for names in its section. What tells the current state (connected, configured, warnings)
 * has no data-docs and stays. Opening, closing, placing and the look are the tooltip component's
 * (tooltips.js, data-tooltip-rich).
 */
import { _ } from "./i18n.js"

const ICON =
  '<svg class="tip-icon" viewBox="0 0 16 16" aria-hidden="true" focusable="false"><circle cx="8" cy="8" r="6.25"/><path d="M6.3 6.4a1.75 1.75 0 1 1 2.45 1.6c-.47.21-.75.6-.75 1.1v.35"/><path d="M8 11.45v.05"/></svg>'

let count = 0

/**
 * The docs address of "<page>#<anchor>". The server's docs_href builds it: the page carries its address
 * for "{page}#{anchor}" (data-docs-href), filled in here, without the anchor when there is none.
 */
export function docsHref(where) {
  const [page, anchor] = String(where).split("#")
  const pattern = document.body.dataset.docsHref || ""
  return pattern.replace("{page}", page).replace("#{anchor}", anchor ? `#${anchor}` : "")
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
    btn.dataset.tooltipRich = ""
    btn.innerHTML = ICON
    btn.setAttribute("aria-label", _("About %(name)s", { name: text(where.name) }))
    btn.setAttribute("aria-expanded", "false")
    btn.setAttribute("aria-controls", id)
    btn.setAttribute("aria-describedby", words.id)

    const tip = document.createElement("span")
    tip.className = "tip tooltip tooltip-rich"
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
