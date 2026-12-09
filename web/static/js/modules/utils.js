import { _ } from "./i18n.js"
import { pushNotification } from "./notifications.js"
import { registerPoller, unregisterPoller } from "./visibility.js"

let _cachedSettings = null

const SWITCH_DEFAULTS = window.__switchDefaults__ || {}

export function switchDefault(key) {
  return Boolean(SWITCH_DEFAULTS[key])
}

async function getCachedSettings() {
  if (_cachedSettings !== null) return _cachedSettings
  try {
    _cachedSettings = await fetchJson("/api/settings")
  } catch (_e) {}
  return _cachedSettings
}

export function invalidateSettingsCache() {
  _cachedSettings = null
}

export async function getUse24HourClock() {
  const settings = await getCachedSettings()
  return settings ? Boolean(settings.USE_24_HOUR_CLOCK) : switchDefault("USE_24_HOUR_CLOCK")
}

export async function getDateFormat() {
  const settings = await getCachedSettings()
  const value = settings?.DATE_FORMAT
  if (value === "DMY" || value === "MDY") return value
  return "auto"
}

export async function getDateTimePrefs() {
  return {
    use24Hour: await getUse24HourClock(),
    dateFormat: await getDateFormat(),
  }
}

export function getDateTimePrefsSync() {
  const dateFormat = _cachedSettings?.DATE_FORMAT === "DMY" || _cachedSettings?.DATE_FORMAT === "MDY" ? _cachedSettings.DATE_FORMAT : "auto"
  return {
    use24Hour: _cachedSettings ? Boolean(_cachedSettings.USE_24_HOUR_CLOCK) : switchDefault("USE_24_HOUR_CLOCK"),
    dateFormat,
  }
}

export function formatClockTime(date, use24Hour = switchDefault("USE_24_HOUR_CLOCK")) {
  return date.toLocaleTimeString(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: !use24Hour,
  })
}

export async function updateSystemClock() {
  const clockEl = document.getElementById("systemClock")
  if (!clockEl) return

  const use24Hour = await getUse24HourClock()
  const timeSpan = clockEl.querySelector(".clock-time")
  if (timeSpan) {
    timeSpan.textContent = formatClockTime(new Date(), use24Hour)
  }
}

/** The scheduler's status (enabled, next run), or null when the server does not give it. */
export async function fetchSchedulerStatus() {
  try {
    return await fetchJson("/api/scheduler/status")
  } catch (_error) {
    return null
  }
}

/** The header's auto-sync indicator for the scheduler's ``status``: shown with the next run while it is on. */
export async function showAutoSyncIndicator(status) {
  const indicator = document.getElementById("autoSyncIndicator")
  if (!indicator) return
  if (!status?.enabled) {
    indicator.classList.add("hidden")
    return
  }
  indicator.classList.remove("hidden")
  let tooltip = _("Auto-sync enabled")
  if (status.next_run) {
    const prefs = await getDateTimePrefs()
    tooltip += _(" • Next: %(time)s", { time: formatDateTime(new Date(status.next_run), prefs) })
  }
  indicator.setAttribute("data-tooltip", tooltip)
}

export async function updateAutoSyncIndicator() {
  if (!document.getElementById("autoSyncIndicator")) return
  await showAutoSyncIndicator(await fetchSchedulerStatus())
}

export function formatDateTime(date, prefsOrUse24Hour = true) {
  const prefs = _coercePrefs(prefsOrUse24Hour)
  const opts = {
    hour: "2-digit",
    minute: "2-digit",
    hour12: !prefs.use24Hour,
  }
  if (prefs.dateFormat === "DMY" || prefs.dateFormat === "MDY") {
    opts.day = "2-digit"
    opts.month = "2-digit"
  } else {
    opts.month = "short"
    opts.day = "numeric"
  }
  const locale = _localeForDateFormat(prefs.dateFormat)
  return date.toLocaleString(locale, opts)
}

function _coercePrefs(prefsOrUse24Hour) {
  if (typeof prefsOrUse24Hour === "object" && prefsOrUse24Hour !== null) {
    return {
      use24Hour: Boolean(prefsOrUse24Hour.use24Hour),
      dateFormat: prefsOrUse24Hour.dateFormat || "auto",
    }
  }
  return { use24Hour: Boolean(prefsOrUse24Hour), dateFormat: "auto" }
}

function _localeForDateFormat(dateFormat) {
  if (dateFormat === "DMY") return "en-GB"
  if (dateFormat === "MDY") return "en-US"
  return undefined
}

let _nowPlayingSettings = null

let _currentNowPlaying = { track: null, artist: null, image: null }

let _nowPlayingUpdateInProgress = false
let _nowPlayingAbortController = null
let _nowPlayingRequestId = 0
let _nowPlayingScrollHandler = null

function extractDominantColor(img) {
  return new Promise(resolve => {
    try {
      const canvas = document.createElement("canvas")
      const ctx = canvas.getContext("2d")

      const size = 50
      canvas.width = size
      canvas.height = size

      ctx.drawImage(img, 0, 0, size, size)

      const imageData = ctx.getImageData(0, 0, size, size)
      const data = imageData.data

      const colorBuckets = new Map()

      for (let i = 0; i < data.length; i += 16) {
        const r = data[i]
        const g = data[i + 1]
        const b = data[i + 2]
        const a = data[i + 3]

        if (a < 128) continue

        const brightness = (r + g + b) / 3
        if (brightness < 25 || brightness > 230) continue

        const bucketR = Math.floor(r / 32)
        const bucketG = Math.floor(g / 32)
        const bucketB = Math.floor(b / 32)
        const key = `${bucketR},${bucketG},${bucketB}`

        const existing = colorBuckets.get(key)
        if (existing) {
          existing.count++
          existing.rSum += r
          existing.gSum += g
          existing.bSum += b
        } else {
          colorBuckets.set(key, { count: 1, rSum: r, gSum: g, bSum: b })
        }
      }

      if (colorBuckets.size === 0) {
        resolve(null)
        return
      }

      let maxCount = 0
      let dominantBucket = null
      for (const bucket of colorBuckets.values()) {
        if (bucket.count > maxCount) {
          maxCount = bucket.count
          dominantBucket = bucket
        }
      }

      const avgR = Math.round(dominantBucket.rSum / dominantBucket.count)
      const avgG = Math.round(dominantBucket.gSum / dominantBucket.count)
      const avgB = Math.round(dominantBucket.bSum / dominantBucket.count)

      const bgR = Math.round(avgR * 0.5)
      const bgG = Math.round(avgG * 0.5)
      const bgB = Math.round(avgB * 0.5)

      const isWarm = avgR > avgB
      const eqR = isWarm ? 255 : 245
      const eqG = 250
      const eqB = isWarm ? 245 : 255

      resolve({
        bg: `${bgR}, ${bgG}, ${bgB}`,
        eq: `${eqR}, ${eqG}, ${eqB}`,
      })
    } catch (_e) {
      resolve(null)
    }
  })
}

function applyNowPlayingColors(widget, colors) {
  if (colors) {
    widget.style.setProperty("--np-bg-tint-local", colors.bg)
    widget.style.setProperty("--np-eq-color-local", colors.eq)
  } else {
    resetNowPlayingColors(widget)
  }
}

function resetNowPlayingColors(widget) {
  widget.style.removeProperty("--np-bg-tint-local")
  widget.style.removeProperty("--np-eq-color-local")
}

async function getNowPlayingSettings() {
  if (_nowPlayingSettings !== null) return _nowPlayingSettings
  const settings = await getCachedSettings()
  if (settings) {
    const enabled = Boolean(settings.NOW_PLAYING_ENABLED ?? switchDefault("NOW_PLAYING_ENABLED"))
    _nowPlayingSettings = {
      enabled: enabled,
      interval: parseInt(settings.NOW_PLAYING_INTERVAL, 10) || 15,
    }
  } else {
    _nowPlayingSettings = { enabled: switchDefault("NOW_PLAYING_ENABLED"), interval: 15 }
  }
  return _nowPlayingSettings
}

async function updateNowPlaying() {
  const widget = document.getElementById("nowPlayingWidget")
  if (!widget) return

  if (_nowPlayingUpdateInProgress) return
  _nowPlayingUpdateInProgress = true

  _nowPlayingRequestId++
  const currentRequestId = _nowPlayingRequestId

  if (_nowPlayingAbortController) {
    _nowPlayingAbortController.abort()
  }
  _nowPlayingAbortController = new AbortController()
  const signal = _nowPlayingAbortController.signal

  try {
    const response = await fetch("/api/now-playing")
    if (!response.ok) {
      widget.classList.add("hidden")
      _currentNowPlaying = { track: null, artist: null, image: null }
      return
    }

    const data = await response.json()

    if (data.playing) {
      const trackEl = document.getElementById("nowPlayingTrack")
      const artistEl = document.getElementById("nowPlayingArtist")
      const artEl = document.getElementById("nowPlayingArt")
      const artFallback = document.getElementById("nowPlayingArtFallback")

      const songChanged = data.track !== _currentNowPlaying.track || data.artist !== _currentNowPlaying.artist
      const imageChanged = data.image !== _currentNowPlaying.image

      if (songChanged) {
        if (trackEl) trackEl.textContent = data.track || ""
        if (artistEl) artistEl.textContent = data.artist || ""
      }

      if (artEl && artFallback) {
        if (imageChanged) {
          if (data.image) {
            const proxiedUrl = `/api/image-proxy?url=${encodeURIComponent(data.image)}`

            artEl.classList.add("hidden")
            artFallback.classList.remove("hidden")

            try {
              const imgController = new AbortController()
              const timeoutId = setTimeout(() => imgController.abort(), 10000)

              if (signal.aborted) {
                imgController.abort()
              } else {
                signal.addEventListener("abort", () => imgController.abort(), { once: true })
              }

              const imgResponse = await fetch(proxiedUrl, { signal: imgController.signal })
              clearTimeout(timeoutId)

              if (!imgResponse.ok) throw new Error("Image fetch failed")

              const blob = await imgResponse.blob()
              const blobUrl = URL.createObjectURL(blob)

              if (artEl._blobUrl) {
                URL.revokeObjectURL(artEl._blobUrl)
              }
              artEl._blobUrl = blobUrl

              artEl.onload = async () => {
                if (currentRequestId !== _nowPlayingRequestId) return

                artEl.classList.remove("hidden")
                artFallback.classList.add("hidden")

                try {
                  const colors = await extractDominantColor(artEl)
                  applyNowPlayingColors(widget, colors)
                } catch (_e) {
                  resetNowPlayingColors(widget)
                }

                widget.classList.remove("hidden")
              }

              artEl.onerror = () => {
                if (currentRequestId !== _nowPlayingRequestId) return

                artEl.classList.add("hidden")
                artFallback.classList.remove("hidden")
                resetNowPlayingColors(widget)
                widget.classList.remove("hidden")
              }

              artEl.src = blobUrl
            } catch (e) {
              if (e.name === "AbortError") throw e
              artEl.classList.add("hidden")
              artFallback.classList.remove("hidden")
              resetNowPlayingColors(widget)
              widget.classList.remove("hidden")
            }
          } else {
            artEl.classList.add("hidden")
            artFallback.classList.remove("hidden")
            resetNowPlayingColors(widget)
            widget.classList.remove("hidden")
          }
        } else {
          widget.classList.remove("hidden")
        }
      } else {
        widget.classList.remove("hidden")
      }

      _currentNowPlaying = {
        track: data.track,
        artist: data.artist,
        image: data.image,
      }
    } else {
      widget.classList.add("hidden")
      _currentNowPlaying = { track: null, artist: null, image: null }
    }
  } catch (error) {
    if (error.name !== "AbortError") {
      widget.classList.add("hidden")
    }
  } finally {
    _nowPlayingUpdateInProgress = false
  }
}

export async function initNowPlaying() {
  const settings = await getNowPlayingSettings()

  unregisterPoller("nowPlaying")

  const widget = document.getElementById("nowPlayingWidget")

  if (!settings.enabled) {
    if (widget) widget.classList.add("hidden")
    return
  }

  setupNowPlayingContextMenu()

  updateNowPlayingPosition()

  const intervalMs = Math.max(5, Math.min(120, settings.interval)) * 1000

  registerPoller("nowPlaying", {
    callback: updateNowPlaying,
    intervalMs,
    runOnVisible: true,
    runImmediately: true,
  })
}

export async function restartNowPlaying() {
  invalidateSettingsCache()
  _nowPlayingSettings = null
  await initNowPlaying()
}

export function updateNowPlayingPosition() {
  const widget = document.getElementById("nowPlayingWidget")
  const drawer = document.getElementById("syncDrawer")
  if (!widget || !drawer) return

  const spacing = 8

  const drawerRect = drawer.getBoundingClientRect()
  const drawerHeight = window.innerHeight - drawerRect.top

  widget.style.bottom = `${drawerHeight + spacing}px`
}

export function initNowPlayingScrollHide() {
  const widget = document.getElementById("nowPlayingWidget")
  if (!widget) return

  if (_nowPlayingScrollHandler) {
    window.removeEventListener("scroll", _nowPlayingScrollHandler)
  }

  _nowPlayingScrollHandler = () => {
    const scrollBottom = window.scrollY + window.innerHeight
    const docHeight = document.documentElement.scrollHeight
    const distanceFromBottom = docHeight - scrollBottom

    const widgetHeight = widget.offsetHeight || 70
    const threshold = widgetHeight + 20

    if (distanceFromBottom < threshold) {
      widget.classList.add("scroll-hidden")
    } else {
      widget.classList.remove("scroll-hidden")
    }
  }

  window.addEventListener("scroll", _nowPlayingScrollHandler, { passive: true })

  _nowPlayingScrollHandler()
}

let _contextMenuInitialized = false
function setupNowPlayingContextMenu() {
  if (_contextMenuInitialized) return
  _contextMenuInitialized = true

  const widget = document.getElementById("nowPlayingWidget")
  const menu = document.getElementById("nowPlayingContextMenu")
  if (!widget || !menu) return

  widget.addEventListener("contextmenu", e => {
    e.preventDefault()

    const x = Math.min(e.clientX, window.innerWidth - 180)
    const y = Math.min(e.clientY, window.innerHeight - 100)
    menu.style.left = `${x}px`
    menu.style.top = `${y}px`
    menu.classList.remove("hidden")
  })

  document.addEventListener("click", e => {
    if (!menu.contains(e.target)) {
      menu.classList.add("hidden")
    }
  })

  document.addEventListener(
    "scroll",
    () => {
      menu.classList.add("hidden")
    },
    true,
  )
}

export async function hideNowPlaying() {
  const widget = document.getElementById("nowPlayingWidget")
  const menu = document.getElementById("nowPlayingContextMenu")

  if (widget) widget.classList.add("hidden")
  if (menu) menu.classList.add("hidden")

  unregisterPoller("nowPlaying")

  try {
    await fetchOk("/api/settings", jsonBody("POST", { NOW_PLAYING_ENABLED: false }))
    invalidateSettingsCache()
    _nowPlayingSettings = null
    showToast(_("Now Playing disabled. Re-enable in Settings → Display"), "success")
  } catch (_error) {}
}

export async function formatRelativeTime(isoString) {
  if (!isoString) return _("Never")

  const date = new Date(isoString)
  const now = new Date()
  const diffMs = now - date
  const diffSec = Math.floor(diffMs / 1000)
  const diffMin = Math.floor(diffSec / 60)
  const diffHour = Math.floor(diffMin / 60)
  const diffDay = Math.floor(diffHour / 24)

  if (diffSec < 60) return _("Just now")
  if (diffMin < 60) return _("%(count)sm ago", { count: diffMin })
  if (diffHour < 24) return _("%(count)sh ago", { count: diffHour })
  if (diffDay < 7) return _("%(count)sd ago", { count: diffDay })

  const dateFormat = await getDateFormat()
  const locale = _localeForDateFormat(dateFormat)
  if (dateFormat === "DMY" || dateFormat === "MDY") {
    return date.toLocaleDateString(locale, { month: "2-digit", day: "2-digit" })
  }
  return date.toLocaleDateString(locale, { month: "short", day: "numeric" })
}

export async function updateLastSyncDisplay() {
  const el = document.querySelector(".stat-value-time")
  if (!el) return

  const timestamp = el.dataset.timestamp
  const timeSpan = el.querySelector(".last-sync-time")
  if (timeSpan && timestamp) {
    timeSpan.textContent = await formatRelativeTime(timestamp)
    const prefs = await getDateTimePrefs()
    el.setAttribute("data-tooltip", formatDateTime(new Date(timestamp), prefs))
  }
}

export async function refreshStats() {
  try {
    const stats = await fetchJson("/api/stats")

    const updateStat = (valueEl, newValue) => {
      const currentValue = valueEl.textContent.trim()
      if (currentValue !== String(newValue)) {
        valueEl.textContent = newValue
        valueEl.classList.add("updated")
        setTimeout(() => valueEl.classList.remove("updated"), 300)
      }
    }

    // The header's cards, each named by the stats key it shows (data-stat), in any language.
    for (const card of document.querySelectorAll(".stat-card[data-stat]")) {
      const valueEl = card.querySelector(".stat-value")
      if (card.dataset.stat !== "last_sync") {
        updateStat(valueEl, stats[card.dataset.stat])
      } else if (stats.last_sync) {
        const timeSpan = valueEl.querySelector(".last-sync-time")
        valueEl.dataset.timestamp = stats.last_sync
        // biome-ignore lint/performance/noAwaitInLoops: settings are cached, await is effectively synchronous
        const relative = await formatRelativeTime(stats.last_sync)
        if (timeSpan) {
          timeSpan.textContent = relative
        } else {
          valueEl.innerHTML = `<span class="last-sync-time">${relative}</span>`
        }
      }
    }

    const tabBadges = {
      playlist: stats.resolved,
      overrides: stats.overrides,
      blacklist: stats.blacklist,
      notfound: stats.not_found,
      cache: stats.cached,
      tags: stats.tag_cached,
      custompl: stats.custom_playlists,
    }

    for (const [tabId, count] of Object.entries(tabBadges)) {
      const tabBtn = document.querySelector(`.tab[data-tab="${tabId}"]`)
      if (tabBtn) {
        let badge = tabBtn.querySelector(".tab-badge")
        if (badge) {
          if (badge.textContent !== String(count)) {
            badge.textContent = count
            badge.classList.add("updated")
            setTimeout(() => badge.classList.remove("updated"), 300)
          }
        } else if (count > 0) {
          badge = document.createElement("span")
          badge.className = "tab-badge"
          badge.textContent = count
          tabBtn.appendChild(badge)
        }
      }
    }
  } catch (_error) {}
}

/**
 * A drop zone for one file: a click opens ``fileInput``'s picker, and a file dropped on the zone or
 * picked goes to ``onFile``. The zone has the class "dragover" while a file is held over it.
 */
export function bindFileDropzone(dropzone, fileInput, onFile) {
  dropzone.addEventListener("click", () => fileInput.click())
  dropzone.addEventListener("dragover", e => {
    e.preventDefault()
    dropzone.classList.add("dragover")
  })
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"))
  dropzone.addEventListener("drop", e => {
    e.preventDefault()
    dropzone.classList.remove("dragover")
    const file = e.dataTransfer?.files?.[0]
    if (file) onFile(file)
  })
  fileInput.addEventListener("change", () => {
    const file = fileInput.files?.[0]
    if (file) onFile(file)
    fileInput.value = ""
  })
}

/**
 * Read a picked .json file and hand its data to ``onData``. Another kind of file gets an error toast,
 * and so does one that is not valid JSON or that ``onData`` cannot show.
 */
export function readJsonFile(file, onData) {
  if (!file.name.endsWith(".json")) {
    showToast(_("Please select a JSON file"), "error")
    return
  }
  const reader = new FileReader()
  reader.onload = e => {
    try {
      onData(JSON.parse(e.target.result))
    } catch (_err) {
      showToast(_("Invalid JSON file"), "error")
    }
  }
  reader.readAsText(file)
}

export function showToast(message, type = "success") {
  pushNotification(message, type)

  const container = document.getElementById("toastContainer")
  const toast = document.createElement("div")
  toast.className = `toast ${type}`
  const icon =
    type === "success"
      ? '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>'
      : '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>'
  toast.insertAdjacentHTML("afterbegin", icon)
  toast.appendChild(document.createTextNode(` ${message}`))
  container.appendChild(toast)

  setTimeout(() => {
    toast.style.animation = "slideIn 0.2s ease reverse"
    setTimeout(() => toast.remove(), 200)
  }, 4000)
}

/**
 * Render the panel ``panelName`` again from the server. It replaces the tab panel ``#panel-<name>``,
 * keeping whether it shows, the search typed and the filter chip picked; with ``into``, it fills the
 * element with that id instead. Returns whether it did.
 */
export async function refreshPanel(panelName, { into } = {}) {
  const container = into ? document.getElementById(into) : null
  if (into && !container) return false
  try {
    const response = await fetchOk(`/api/panel/${panelName}`)
    const html = await response.text()
    if (container) {
      container.innerHTML = html
      return true
    }
    const panel = document.getElementById(`panel-${panelName}`)
    if (panel) {
      const searchInput = panel.querySelector('input[type="search"], input[id$="Search"]')
      const searchValue = searchInput?.value || ""

      const activeChip = panel.querySelector(".filter-chip.active")
      const activeFilter = activeChip?.dataset.filter || null

      const temp = document.createElement("div")
      temp.innerHTML = html
      const newPanel = temp.firstElementChild
      if (newPanel) {
        newPanel.classList.remove("active")
        if (panel.classList.contains("active")) {
          newPanel.classList.add("active")
        }
        panel.replaceWith(newPanel)

        if (activeFilter && activeFilter !== "all") {
          const chips = newPanel.querySelectorAll(".filter-chip")
          for (const c of chips) c.classList.remove("active")
          const targetChip = newPanel.querySelector(`.filter-chip[data-filter="${activeFilter}"]`)
          if (targetChip) {
            targetChip.classList.add("active")
          } else {
            const allChip = newPanel.querySelector('.filter-chip[data-filter="all"]')
            if (allChip) allChip.classList.add("active")
          }
        }

        const newSearchInput = newPanel.querySelector('input[type="search"], input[id$="Search"]')
        if (newSearchInput && searchValue) {
          newSearchInput.value = searchValue
        }

        if ((searchValue || (activeFilter && activeFilter !== "all")) && newSearchInput) {
          newSearchInput.dispatchEvent(new Event("input", { bubbles: true }))
        }

        return true
      }
    }
    return false
  } catch (_error) {
    return false
  }
}

export function isSuccessRedirect(response) {
  return response.ok || response.type === "opaqueredirect" || response.status === 302
}

export function removeBanner(id) {
  const el = document.getElementById(id)
  if (el) el.remove()
  return el
}

export function insertBanner(id, className, innerHTML) {
  if (document.getElementById(id)) return null
  const banner = document.createElement("div")
  banner.id = id
  banner.className = className
  banner.innerHTML = innerHTML
  const container = document.querySelector(".container")
  if (container) {
    container.insertBefore(banner, container.firstChild)
  }
  return banner
}

/**
 * Send a request and return its answer when the server says it went well (2xx). Otherwise throw an Error
 * whose message is the server's ``error``, else ``fallback`` (what failed, in the user's words), else the
 * HTTP status; the error's ``status`` is the answer's. A request that never reaches the server throws as
 * fetch does.
 */
export async function fetchOk(url, opts = {}, { fallback = "" } = {}) {
  const r = await fetch(url, opts)
  if (!r.ok) {
    const data = await r.json().catch(() => ({}))
    const error = new Error(data.error || fallback || `HTTP ${r.status}`)
    error.status = r.status
    throw error
  }
  return r
}

/** ``fetchOk`` and the answer's JSON; with ``withStatus``, ``{status, data}``. */
export async function fetchJson(url, opts = {}, { withStatus = false, fallback = "" } = {}) {
  const r = await fetchOk(url, opts, { fallback })
  const data = await r.json()
  return withStatus ? { status: r.status, data } : data
}

/** The fetch options of a request that sends ``body`` as JSON (no body when it is undefined). */
export function jsonBody(method, body) {
  if (body === undefined) return { method }
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
}

/** Send ``body`` as JSON with ``method`` and return the JSON answer, as ``fetchJson`` (and its ``options``) does. */
export function jsonRequest(method, url, body, options) {
  return fetchJson(url, jsonBody(method, body), options)
}

/**
 * ``key``'s value in the browser's storage (``session``: this tab's only), or null; also where the
 * browser blocks storage (a private window, cookies off), where reading it throws.
 */
export function storageGet(key, { session = false } = {}) {
  try {
    return (session ? sessionStorage : localStorage).getItem(key)
  } catch (_e) {
    return null
  }
}

/** Keep ``value`` under ``key`` (null removes it), as storageGet reads it; where storage is blocked, nothing is kept. */
export function storageSet(key, value, { session = false } = {}) {
  try {
    const store = session ? sessionStorage : localStorage
    if (value == null) store.removeItem(key)
    else store.setItem(key, String(value))
  } catch (_e) {}
}

/** Wait ``ms`` milliseconds, or less when ``signal`` aborts. */
function sleep(ms, signal) {
  return new Promise(resolve => {
    const timer = setTimeout(resolve, ms)
    signal?.addEventListener(
      "abort",
      () => {
        clearTimeout(timer)
        resolve()
      },
      { once: true },
    )
  })
}

/**
 * Call ``check`` until it returns something (not null, undefined or false), and return that: ``tries``
 * times at most, ``intervalMs`` apart, or until ``deadlineMs`` have passed. ``delayFirst`` waits before
 * the first call too. Returns null when it gives up, or when ``signal`` aborts; an error ``check`` throws
 * ends the wait.
 */
export async function pollUntil(check, { intervalMs, tries = Number.POSITIVE_INFINITY, deadlineMs, delayFirst = false, signal } = {}) {
  // performance.now(): the time that passed, whatever the clock says.
  const deadline = deadlineMs == null ? Number.POSITIVE_INFINITY : performance.now() + deadlineMs
  for (let attempt = 0; attempt < tries; attempt++) {
    // biome-ignore lint/performance/noAwaitInLoops: each try waits for the one before it on purpose
    if (attempt > 0 || delayFirst) await sleep(intervalMs, signal)
    if (signal?.aborted) return null
    const result = await check()
    if (result) return result
    if (performance.now() >= deadline) return null
  }
  return null
}

/**
 * Ask the server to send a test notification (``body`` to ``url``) and say how it went: ``sent``, or the
 * server's error, else ``failed`` (also when the server can't be reached or answers something else).
 */
export async function sendTestNotification(url, body, { sent, failed }) {
  try {
    await jsonRequest("POST", url, body, { fallback: failed })
    showToast(sent, "success")
  } catch (error) {
    showToast(error.status ? error.message : failed, "error")
  }
}

const YTM_URL = "https://music.youtube.com"

/** A track's page on YouTube Music. */
export function ytmWatchUrl(videoId) {
  return `${YTM_URL}/watch?v=${encodeURIComponent(videoId)}`
}

/** A playlist's page on YouTube Music. */
export function ytmPlaylistUrl(playlistId) {
  return `${YTM_URL}/playlist?list=${encodeURIComponent(playlistId)}`
}

/** A track's label: artist and title with the app's one separator, a middle dot (a dash can be part of a title). */
export function trackLabel(artist, title) {
  return `${artist} · ${title}`
}

/**
 * Tag pills, as the templates' pills macro draws them: the first ones (the macro's count, which the page
 * gives as ``data-pills-shown``), the rest hidden behind a "+N" button that shows them (in a ``.track-tags``
 * box). ``shown`` overrides the count; ``tags.length`` shows them all.
 */
export function tagPills(tags, shown = Number(document.body.dataset.pillsShown)) {
  const pills = tags.map((tag, i) => `<span class="tag-pill${i >= shown ? " tag-pill-hidden" : ""}">${escapeHtml(tag)}</span>`)
  if (tags.length > shown) {
    const more = `<button type="button" class="tag-pill tag-pill-overflow" data-action="expandTags" title="${escapeHtml(_("Show all tags"))}">`
    pills.push(`${more}+${tags.length - shown}</button>`)
  }
  return pills.join(" ")
}

/** The one text for a missing value. */
export const NA = _("n/a")

/** ``value`` as shown (through ``format``), or NA when it is null or undefined. */
export function orNA(value, format = v => v) {
  return value == null ? NA : format(value)
}

/** Show ``val`` (through ``format``) in the element with this id, or NA when it is missing. */
export function setText(id, val, format) {
  const el = document.getElementById(id)
  if (el) el.textContent = orNA(val, format)
}

export function setPagination(containerId, total, currentPage, pageSize, onPageChange) {
  const container = document.getElementById(containerId)
  if (!container) return

  const totalPages = Math.ceil(total / pageSize)
  if (totalPages <= 1) {
    container.innerHTML = ""
    return
  }

  const prev = currentPage > 0 ? `<button class="btn btn-sm btn-secondary" data-page="${currentPage - 1}">${_("Previous")}</button>` : ""
  const next = currentPage < totalPages - 1 ? `<button class="btn btn-sm btn-secondary" data-page="${currentPage + 1}">${_("Next")}</button>` : ""

  container.innerHTML = `
    <div class="pagination-controls">
      ${prev}
      <span class="text-muted">${currentPage + 1} / ${totalPages} (${total} ${_("total")})</span>
      ${next}
    </div>`

  for (const btn of container.querySelectorAll("[data-page]")) {
    btn.addEventListener("click", () => onPageChange(Number.parseInt(btn.dataset.page, 10)))
  }
}

/**
 * Text made safe to put into HTML: in an element's text and in a quoted attribute (double or single
 * quotes). The app's one escaping helper. Null and undefined become empty.
 */
export function escapeHtml(text) {
  return String(text ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;")
}

/**
 * Run ``fn`` with ``btn`` busy (disabled, with the class "loading") and saying ``loadingText``, then give
 * it back its text and enable it. A button with an icon passes the element that holds its text as
 * ``label``; a null ``loadingText`` keeps the text. Without a button, ``fn`` just runs.
 */
export async function withButtonLoading(btn, loadingText, fn, { label = btn } = {}) {
  if (!btn) return fn()
  const originalText = label.textContent
  if (loadingText != null) label.textContent = loadingText
  btn.disabled = true
  btn.classList.add("loading")
  try {
    return await fn()
  } finally {
    label.textContent = originalText
    btn.disabled = false
    btn.classList.remove("loading")
  }
}

export async function postFormData(url, fields) {
  const formData = new FormData()
  for (const [key, value] of fields instanceof Map ? fields : Object.entries(fields)) {
    formData.append(key, value)
  }
  return fetch(url, { method: "POST", body: formData, redirect: "manual" })
}
