import { getInitialFilter, switchTab } from "./tabs.js"

function updateChipCounts(panelSelector, items, filterTests) {
  const chips = document.querySelectorAll(panelSelector)
  for (const chip of chips) {
    const badge = chip.querySelector(".chip-count")
    if (!badge) continue
    const filter = chip.dataset.filter
    const test = filterTests[filter]
    if (!test) continue
    let count = 0
    for (const item of items) if (test(item)) count++
    badge.textContent = count ? `(${count})` : ""
  }
}

/**
 * Show the ``items`` that one of their ``fields`` (data attributes, in lower case) holds the search
 * (``searchId``'s field) in and that pass the active chip's test (``chipSelector``'s chips; no test, or
 * "all", passes every item). Each chip with a test counts the items the search leaves that pass it.
 */
function applyPanelFilter({ items, searchId, chipSelector, fields, tests = {} }) {
  const search = document.getElementById(searchId)?.value.toLowerCase() || ""
  const active = chipSelector ? document.querySelector(`${chipSelector}.active`)?.dataset.filter : null
  const passes = tests[active] || (() => true)
  const searched = []
  for (const item of items) {
    const found = fields.some(field => (item.dataset[field] || "").includes(search))
    if (found) searched.push(item)
    item.style.display = found && passes(item) ? "" : "none"
  }
  if (chipSelector) updateChipCounts(chipSelector, searched, { all: () => true, ...tests })
}

const hasTags = item => item.dataset.hastags === "yes"
const hasOverride = item => item.dataset.hasoverride === "yes"
const isBlacklisted = item => item.dataset.blacklisted === "yes"
const TAG_TESTS = { "has-tags": hasTags, "no-tags": item => !hasTags(item) }

function filterTracks() {
  applyPanelFilter({
    items: document.querySelectorAll("#playlistTracks .track-item"),
    searchId: "playlistSearch",
    chipSelector: ".filter-chip:not([data-panel])",
    fields: ["artist", "title", "tags", "videoid"],
    tests: {
      override: item => item.dataset.overridden === "yes" || item.dataset.source === "override",
      blacklisted: isBlacklisted,
      pending: item => item.dataset.pending === "yes",
      ...TAG_TESTS,
    },
  })
}

function filterNotFound() {
  applyPanelFilter({ items: document.querySelectorAll(".notfound-item"), searchId: "notfoundSearch", fields: ["artist", "title", "tags"] })
}

function filterCache() {
  applyPanelFilter({
    items: document.querySelectorAll(".cache-item"),
    searchId: "cacheSearch",
    chipSelector: '.filter-chip[data-panel="cache"]',
    fields: ["artist", "title", "tags", "videoid"],
    tests: {
      "has-override": hasOverride,
      "no-override": item => !hasOverride(item) && !isBlacklisted(item),
      blacklisted: isBlacklisted,
      ...TAG_TESTS,
    },
  })
}

function filterTags() {
  applyPanelFilter({
    items: document.querySelectorAll(".tag-item"),
    searchId: "tagsSearch",
    chipSelector: '.filter-chip[data-panel="tags"]',
    fields: ["artist", "title", "tags"],
    tests: {
      "has-override": hasOverride,
      ...TAG_TESTS,
      "not-found": item => item.dataset.found === "no",
      "track-tags": item => (item.dataset.tagsource || "").includes("track"),
      "artist-tags": item => (item.dataset.tagsource || "").includes("artist"),
    },
  })
}

// The tabs whose lists load when they are shown, and how: their modules register here (they import this one).
const tabLoaders = {}

/** Load ``tab``'s list (``load``) each time the tab is shown. */
export function loadWhenShown(tab, load) {
  tabLoaders[tab] = load
}

export function filterByTab(tabContext) {
  if (tabContext === "cache") filterCache()
  else if (tabContext === "notfound") filterNotFound()
  else if (tabContext === "tags") filterTags()
  else if (tabLoaders[tabContext]) tabLoaders[tabContext]()
  else filterTracks()
}

export function goToFilter(tabId, filter = null) {
  switchTab(tabId)
  if (filter && tabId === "playlist") {
    const chip = document.querySelector(`.filter-chip:not([data-panel])[data-filter="${filter}"]`)
    if (chip) {
      for (const c of document.querySelectorAll(".filter-chip:not([data-panel])")) c.classList.remove("active")
      chip.classList.add("active")
      filterTracks()
    }
    const url = new URL(window.location)
    url.searchParams.set("filter", filter)
    history.replaceState({}, "", url)
  }
}

export function initFilters() {
  document.addEventListener("input", e => {
    if (e.target.classList.contains("search-input")) {
      e.target.closest(".search-wrapper")?.classList.toggle("has-value", e.target.value.length > 0)
    }
    if (e.target.id === "playlistSearch") {
      filterTracks()
    } else if (e.target.id === "notfoundSearch") {
      filterNotFound()
    } else if (e.target.id === "cacheSearch") {
      filterCache()
    } else if (e.target.id === "tagsSearch") {
      filterTags()
    }
  })

  document.addEventListener("click", e => {
    const clearBtn = e.target.closest(".search-clear")
    if (!clearBtn) return
    const inputId = clearBtn.dataset.for
    const input = document.getElementById(inputId)
    if (!input) return
    input.value = ""
    clearBtn.closest(".search-wrapper")?.classList.remove("has-value")
    input.dispatchEvent(new Event("input", { bubbles: true }))
  })

  document.addEventListener("click", e => {
    const chip = e.target.closest(".filter-chip")
    if (!chip) return

    const panel = chip.dataset.panel
    if (panel === "cache") {
      for (const c of document.querySelectorAll('.filter-chip[data-panel="cache"]')) c.classList.remove("active")
      chip.classList.add("active")
      filterCache()
    } else if (panel === "tags") {
      for (const c of document.querySelectorAll('.filter-chip[data-panel="tags"]')) c.classList.remove("active")
      chip.classList.add("active")
      filterTags()
    } else if (!panel && chip.dataset.filter) {
      for (const c of document.querySelectorAll(".filter-chip:not([data-panel])[data-filter]")) c.classList.remove("active")
      chip.classList.add("active")
      filterTracks()
    }
  })

  const initialFilter = getInitialFilter()
  if (initialFilter) {
    const chip = document.querySelector(`.filter-chip:not([data-panel])[data-filter="${initialFilter}"]`)
    if (chip) {
      for (const c of document.querySelectorAll(".filter-chip:not([data-panel])[data-filter]")) c.classList.remove("active")
      chip.classList.add("active")
    }
  }

  filterTracks()
  filterCache()
  filterTags()
}
