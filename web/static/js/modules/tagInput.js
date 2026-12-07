import { _ } from "./i18n.js"
import { escapeHtml } from "./utils.js"

/**
 * ``load()`` run once and kept. ``get()`` starts it (callers while it runs share the one request) and
 * resolves to its value; ``value()`` is that value once it is here, else undefined; ``reset()`` makes the
 * next ``get()`` load again. ``load`` handles its own errors: it resolves to a fallback.
 */
export function loadOnce(load) {
  let promise = null
  let loaded
  return {
    get() {
      promise ??= load().then(value => {
        loaded = value
        return value
      })
      return promise
    },
    value: () => loaded,
    reset() {
      promise = null
    },
  }
}

const sources = new Map()

function getSource(url, key) {
  let source = sources.get(url)
  if (!source) {
    source = loadOnce(() =>
      fetch(url)
        .then(r => (r.ok ? r.json() : {}))
        .then(data => data[key] || [])
        .catch(() => []),
    )
    sources.set(url, source)
  }
  return source
}

export function invalidateTagSuggestions() {
  sources.get("/api/tags/suggestions")?.reset()
}

const instances = new Map()

export function initTagInput(inputId, sourceUrl = "/api/tags/suggestions", sourceKey = "tags") {
  const original = document.getElementById(inputId)
  if (!original || instances.has(inputId)) return

  const wrapper = document.createElement("div")
  wrapper.className = "tag-input-wrapper"

  const pillContainer = document.createElement("div")
  pillContainer.className = "tag-input-pills"

  const typingInput = document.createElement("input")
  typingInput.type = "text"
  typingInput.className = "tag-input-field"
  typingInput.placeholder = original.placeholder || _("Add a tag...")
  typingInput.autocomplete = "off"

  pillContainer.appendChild(typingInput)
  wrapper.appendChild(pillContainer)

  const dropdown = document.createElement("div")
  dropdown.className = "tag-input-dropdown"
  wrapper.appendChild(dropdown)

  original.style.display = "none"
  original.insertAdjacentElement("afterend", wrapper)

  const state = {
    tags: [],
    inputId,
    original,
    typingInput,
    pillContainer,
    dropdown,
    wrapper,
    selectedIndex: -1,
    source: getSource(sourceUrl, sourceKey),
  }
  instances.set(inputId, state)

  const existing = original.value
    .split(",")
    .map(t => t.trim().toLowerCase())
    .filter(Boolean)
  for (const t of existing) addTag(state, t, false)
  syncToOriginal(state)

  typingInput.addEventListener("input", () => onInput(state))
  typingInput.addEventListener("keydown", e => onKeydown(state, e))
  typingInput.addEventListener("focus", () => onInput(state))

  closeOnClickOutside(state, wrapper)

  pillContainer.addEventListener("click", () => typingInput.focus())
}

export function setTagInputValue(inputId, commaSeparated) {
  const state = instances.get(inputId)
  if (!state) return
  state.tags = []
  for (const p of state.pillContainer.querySelectorAll(".tag-input-pill")) p.remove()
  const tags = commaSeparated
    .split(",")
    .map(t => t.trim().toLowerCase())
    .filter(Boolean)
  for (const t of tags) addTag(state, t, false)
  syncToOriginal(state)
}

export function getTagInputValue(inputId) {
  const state = instances.get(inputId)
  return state ? state.tags.join(", ") : ""
}

function addTag(state, tag, focus = true) {
  tag = tag.trim().toLowerCase()
  if (!tag || state.tags.includes(tag)) return

  state.tags.push(tag)

  const pill = makePill(tag, () => {
    state.tags = state.tags.filter(t => t !== tag)
    pill.remove()
    syncToOriginal(state)
  })
  state.pillContainer.insertBefore(pill, state.typingInput)
  syncToOriginal(state)

  if (focus) {
    state.typingInput.value = ""
    state.typingInput.focus()
    closeDropdown(state)
  }
}

function syncToOriginal(state) {
  state.original.value = state.tags.join(", ")
}

async function onInput(state) {
  const allTags = await state.source.get()
  const query = state.typingInput.value.trim().toLowerCase()
  renderDropdown(state, query, allTags)
}

function onKeydown(state, e) {
  const addTyped = () => {
    const val = state.typingInput.value.trim()
    if (val) addTag(state, val)
  }
  const removeLast = () => {
    if (state.tags.length > 0) {
      state.tags.pop()
      const pills = state.pillContainer.querySelectorAll(".tag-input-pill")
      if (pills.length) pills[pills.length - 1].remove()
      syncToOriginal(state)
    }
  }
  if (dropdownKeydown(state, e, { onEnter: addTyped, onBackspace: removeLast })) return
  if (e.key === ",") {
    e.preventDefault()
    addTyped()
  }
}

function renderDropdown(state, query, allTags) {
  state.selectedIndex = -1
  const { dropdown, tags: currentTags } = state

  const filtered = allTags.filter(t => {
    const lower = t.toLowerCase()
    return !currentTags.includes(lower) && (!query || lower.includes(query))
  })
  const showCustom = query && !allTags.some(t => t.toLowerCase() === query) && !currentTags.includes(query)

  if (filtered.length === 0 && !showCustom) {
    closeDropdown(state)
    return
  }

  let html = ""

  for (const tag of filtered) {
    const safeTag = escapeHtml(tag)
    html += `<div class="tag-input-option" data-tag="${safeTag}">${safeTag}</div>`
  }

  if (showCustom) {
    const safeQuery = escapeHtml(query)
    html += `<div class="tag-input-option tag-input-option-custom" data-tag="${safeQuery}">${_("Add")} "<strong>${safeQuery}</strong>"</div>`
  }

  dropdown.innerHTML = html
  dropdown.classList.add("open")

  for (const opt of dropdown.querySelectorAll(".tag-input-option")) {
    opt.addEventListener("mousedown", e => {
      e.preventDefault()
      addTag(state, opt.dataset.tag)
    })
  }
}

/** A chosen value's pill, with a button that calls ``onRemove``. */
export function makePill(label, onRemove) {
  const pill = document.createElement("span")
  pill.className = "tag-input-pill"
  pill.textContent = label
  const removeBtn = document.createElement("button")
  removeBtn.type = "button"
  removeBtn.className = "tag-input-pill-remove"
  removeBtn.setAttribute("aria-label", _("Remove"))
  removeBtn.innerHTML =
    '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>'
  removeBtn.addEventListener("click", e => {
    e.stopPropagation()
    onRemove()
  })
  pill.appendChild(removeBtn)
  return pill
}

/**
 * Move the keyboard selection in a dropdown's ``items`` one ``step`` (1 down, -1 up) from ``index``,
 * staying in the list, and mark it. Returns the new index.
 */
function moveOptionSelection(items, index, step) {
  const next = step > 0 ? Math.min(index + 1, items.length - 1) : Math.max(index - 1, 0)
  for (const [i, item] of [...items].entries()) item.classList.toggle("selected", i === next)
  return next
}

/**
 * The keys of a typing field with a dropdown (``state.dropdown`` and its ``state.selectedIndex``): the
 * arrows move through the options, Enter picks the highlighted one or else calls ``onEnter``, Escape
 * closes the dropdown, and Backspace in an empty field calls ``onBackspace``. False for another key.
 */
export function dropdownKeydown(state, e, { onEnter, onBackspace } = {}) {
  const options = state.dropdown.querySelectorAll(".tag-input-option")
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault()
    state.selectedIndex = moveOptionSelection(options, state.selectedIndex, e.key === "ArrowDown" ? 1 : -1)
  } else if (e.key === "Enter") {
    e.preventDefault()
    const option = state.selectedIndex >= 0 ? options[state.selectedIndex] : null
    // An option is picked on mousedown (so the field keeps its focus): Enter sends it one.
    if (option) option.dispatchEvent(new MouseEvent("mousedown", { cancelable: true }))
    else onEnter?.()
  } else if (e.key === "Backspace" && !e.target.value) {
    onBackspace?.()
  } else if (e.key === "Escape") {
    closeDropdown(state)
  } else {
    return false
  }
  return true
}

/** Close the dropdown and forget its highlighted option. */
export function closeDropdown(state) {
  const { dropdown } = state
  if (!dropdown) return
  dropdown.classList.remove("open")
  dropdown.innerHTML = ""
  state.selectedIndex = -1
}

/** Close the dropdown when a click lands outside ``wrapper`` (its field and itself). */
export function closeOnClickOutside(state, wrapper) {
  document.addEventListener("mousedown", e => {
    if (!wrapper.contains(e.target)) closeDropdown(state)
  })
}
