import { confirmDialog } from "./confirm.js"
import { applyCustomTheme, loadCustomTheme, onParentThemeChanged, setCustomEnabled } from "./customTheme.js"
import { refreshHistoryPanelState } from "./history.js"
import { _ } from "./i18n.js"
import { closeModal, showModal } from "./modals.js"
import { refreshNotices } from "./notices.js"
import { loadScrobblerData, offerDryRunPlays, refreshScrobblerAuthStatus, rerenderScrobblerAuthStatus, SOURCE_LABELS } from "./scrobbler.js"
import { setTabVisibility } from "./tabs.js"
import { escapeHtml, fetchJson, formatDateTime, getDateTimePrefs, insertBanner, invalidateSettingsCache, removeBanner, showToast } from "./utils.js"

const NO_RESTART_SETTINGS = [
  "SCROBBLE_SOURCE",
  "LISTENBRAINZ_USER",
  "AUDIOSCROBBLER_USER",
  "AUDIOSCROBBLER_API_KEY",
  "PLAYLIST_NAME",
  "MAKE_PUBLIC",
  "LIMIT",
  "DEDUPLICATE",
  "USE_RECENCY_WEIGHTING",
  "RECENCY_HALF_LIFE_HOURS",
  "RECENCY_PLAY_WEIGHT",
  "RECENCY_NORMALIZATION",
  "RECENCY_VELOCITY_WEIGHT",
  "RECENCY_SESSION_WEIGHTING",
  "RECENCY_SESSION_HOURS",
  "RECENCY_SESSION_TIMEZONE",
  "TIMEZONE",
  "WEEKLY_ENABLED",
  "WEEKLY_WEEK_START",
  "WEEKLY_TIMEZONE",
  "WEEKLY_KEEP_WEEKS",
  "WEEKLY_PLAYLIST_PREFIX",
  "WEEKLY_MAKE_PUBLIC",
  "USE_ANON_SEARCH",
  "EARLY_TERMINATION_SCORE",
  "SLEEP_BETWEEN_SEARCHES",
  "SEARCH_MAX_WORKERS",
  "MAX_RAW_SCROBBLES",
  "BACKFILL_PASSES",
  "CACHE_SEARCH_TTL_DAYS",
  "CACHE_NOTFOUND_TTL_DAYS",
  "API_MAX_RETRIES",
  "SOURCE_MAX_RETRIES",
  "SOURCE_MAX_CONSECUTIVE_EMPTY",
  "FORCE_IPV4",
  "LOG_LEVEL",
  "AUTO_TAG_SYNC_ENABLED",
  "AUTO_TAG_SYNC_FREQUENCY",
  "USE_24_HOUR_CLOCK",
  "DATE_FORMAT",
  "NOW_PLAYING_ENABLED",
  "NOW_PLAYING_INTERVAL",
  "DISPLAY_TIPS",
  "CUSTOM_PLAYLISTS_PRIVACY",
  "TAG_CACHE_TTL_DAYS",
  "TAG_MIN_COUNT",
  "TAG_SLEEP_BETWEEN",
  "DISCOVERY_REDISCOVER_DAYS",
  "HISTORY_MAX_SIZE_MB",
  "WEBHOOK_URL",
  "WEBHOOK_EVENTS",
  "WEBHOOK_ALLOW_PRIVATE",
  "APPRISE_URLS",
  "APPRISE_EVENTS",
  "AUDIOSCROBBLER_API_SECRET",
  "SCROBBLER_ENABLED",
  "SCROBBLER_DRY_RUN",
  "SCROBBLER_POLL_MINUTES",
  "SCROBBLER_IDLE_MINUTES",
  "SCROBBLER_DEFER_TO_REALTIME",
]

const UI_RELOAD_SETTINGS = ["USE_24_HOUR_CLOCK", "DATE_FORMAT"]

function readFormSettings(form) {
  const out = {}
  for (const input of form.querySelectorAll("input, select")) {
    if (input.id === "theme-select" || input.id === "locale-select") continue
    if (!input.name) continue
    if (input.type === "checkbox") {
      out[input.name] = input.checked
    } else {
      out[input.name] = input.value
    }
  }
  return out
}

export async function loadSettings() {
  try {
    const response = await fetch("/api/settings")
    if (!response.ok) throw new Error(_("Failed to load settings"))

    const settings = await response.json()

    for (const [key, value] of Object.entries(settings)) {
      const input = document.getElementById(key)
      if (!input) continue

      if (input.type === "checkbox") {
        input.checked = Boolean(value)
      } else if (input.tagName === "SELECT") {
        input.value = value || input.options[0]?.value || ""
      } else {
        input.value = value ?? ""
      }
    }

    const typeSelect = document.getElementById("AUTO_SYNC_TYPE")
    if (typeSelect) {
      typeSelect.value = settings.AUTO_SYNC_TYPE || typeSelect.options[0]?.value || ""
    }

    if (window._updateConditionalSettings) window._updateConditionalSettings()
    showFormSource()
    const themeSelect = document.getElementById("theme-select")
    if (themeSelect) {
      themeSelect.value = localStorage.getItem("ytm-theme") || "dark"
    }

    refreshHistoryBackfillVisibility()
    refreshLocalHistoryVisibility()
    if (window._renderAppriseList) window._renderAppriseList()
    if (window._renderExportFormatsSettings) window._renderExportFormatsSettings()
    refreshScrobblerAuthStatus()

    const form = document.getElementById("settingsForm")
    if (form) window._originalSettings = readFormSettings(form)

    checkEnvCompleteness()
  } catch (_error) {
    showToast(_("Failed to load settings"), "error")
  }
}

function reportFirstInvalidField(form) {
  const field = [...form.elements].find(el => el.willValidate && !el.validity.valid)
  if (!field) return false
  const page = field.closest(".settings-page")?.dataset.settingsPage
  if (page) document.querySelector(`.settings-nav-item[data-settings-nav="${page}"]`)?.click()
  field.closest(".settings-section.collapsed")?.querySelector(":scope > .settings-section-title")?.click()
  field.reportValidity()
  return true
}

export async function saveSettings(event) {
  event.preventDefault()

  const form = document.getElementById("settingsForm")
  if (reportFirstInvalidField(form)) return
  const settings = readFormSettings(form)

  // Only what changed since the dialog opened, or since the last save, is sent.
  const changedSettings = []
  let payload = settings
  if (window._originalSettings) {
    const norm = (val, isCheckbox) => {
      if (isCheckbox) return val ? "true" : "false"
      return val === null || val === undefined ? "" : String(val)
    }
    for (const key of Object.keys(settings)) {
      const input = form.elements[key]
      const isCheckbox = input && input.type === "checkbox"
      if (norm(window._originalSettings[key], isCheckbox) !== norm(settings[key], isCheckbox)) {
        changedSettings.push(key)
      }
    }
    if (changedSettings.length === 0) {
      showToast(_("No changes to save"), "info")
      return
    }
    payload = Object.fromEntries(changedSettings.map(key => [key, settings[key]]))
  }

  try {
    const response = await fetch("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })

    if (!response.ok) {
      const data = await response.json()
      throw new Error(data.error || _("Failed to save settings"))
    }

    invalidateSettingsCache()
    window._originalSettings = { ...settings }

    if (window.restartNowPlaying) {
      window.restartNowPlaying()
    }

    if (changedSettings.includes("HISTORY_DB_ENABLED")) {
      setTabVisibility("history", settings.HISTORY_DB_ENABLED)
      await refreshHistoryPanelState()
    }

    if (changedSettings.includes("USE_LOCAL_HISTORY_DB")) {
      await refreshHistoryPanelState()
      refreshLocalHistoryVisibility()
    }

    if (changedSettings.includes("SCROBBLER_ENABLED")) {
      setTabVisibility("scrobbler", settings.SCROBBLER_ENABLED)
    }

    // The page behind the open dialog follows what was saved.
    if (settings.SCROBBLE_SOURCE) document.body.dataset.listenSource = settings.SCROBBLE_SOURCE
    refreshScrobblerAuthStatus()
    if (document.getElementById("panel-scrobbler")?.classList.contains("active")) loadScrobblerData()
    refreshNotices()

    if (changedSettings.includes("DISPLAY_TIPS")) {
      document.body.classList.toggle("tips-hidden", !settings.DISPLAY_TIPS)
    }

    // Save keeps the dialog open, on the same page and scroll position: only Close and the X close it.
    showToast(_("Settings saved successfully!"), "success")

    const requiresRestart = changedSettings.some(s => !NO_RESTART_SETTINGS.includes(s))
    if (requiresRestart) {
      showRestartBanner()
    }

    const requiresReload = changedSettings.some(s => UI_RELOAD_SETTINGS.includes(s))
    if (requiresReload) {
      showReloadBanner()
    }

    if (changedSettings.includes("SCROBBLER_DRY_RUN") && settings.SCROBBLER_ENABLED && !settings.SCROBBLER_DRY_RUN) {
      await offerDryRunPlays()
    }
  } catch (error) {
    showToast(error.message || _("Failed to save settings"), "error")
  }
}

export function showSettingsField(page, fieldId) {
  document.querySelector(`.settings-nav-item[data-settings-nav="${page}"]`)?.click()
  const field = document.getElementById(fieldId)
  if (field) {
    field.scrollIntoView({ block: "center" })
    field.focus()
  }
}

export function showSettingsModal() {
  loadSettings()
  showModal("settingsModal")
}

export function closeSettingsModal() {
  loadSettings()
  closeModal("settingsModal")
}

function showRestartBanner() {
  insertBanner(
    "restartBanner",
    "auth-required-banner warning-box",
    `
    <div class="auth-banner-content">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"></path>
        <path d="M3 3v5h5"></path>
        <path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"></path>
        <path d="M16 21h5v-5"></path>
      </svg>
      <span>${_("Settings saved. Restart the server to apply changes.")}</span>
      <button class="btn btn-sm btn-primary" data-action="restartServer">${_("Restart Now")}</button>
      <button class="auth-banner-close" data-action="dismissRestartBanner" title="Dismiss"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg></button>
    </div>
  `,
  )
}

export function dismissRestartBanner() {
  removeBanner("restartBanner")
}

function showReloadBanner() {
  insertBanner(
    "reloadBanner",
    "auth-required-banner warning-box",
    `
    <div class="auth-banner-content">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"></path>
        <path d="M3 3v5h5"></path>
        <path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"></path>
        <path d="M16 21h5v-5"></path>
      </svg>
      <span>${_("Display settings changed. Reload the page to update.")}</span>
      <button class="btn btn-sm btn-primary" data-action="reloadPage">${_("Reload")}</button>
      <button class="auth-banner-close" data-action="dismissReloadBanner" title="Dismiss"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg></button>
    </div>
  `,
  )
}

export function dismissReloadBanner() {
  removeBanner("reloadBanner")
}

let _envUpdateBannerDismissed = false

export async function checkEnvCompleteness() {
  if (_envUpdateBannerDismissed) return
  try {
    const resp = await fetch("/api/settings/completeness")
    if (!resp.ok) return
    const info = await resp.json()
    if (info.example_present === false && info.env_present) {
      showExampleMissingBanner(info.download || {})
    } else if (info.missing_count > 0) {
      showMissingSettingsBanner(info.missing_count)
    } else {
      removeBanner("envUpdateBanner")
    }
  } catch (_error) {
    // Non-critical: silently ignore completeness check failures.
  }
}

function showMissingSettingsBanner(count) {
  insertBanner(
    "envUpdateBanner",
    "auth-required-banner warning-box",
    `
    <div class="auth-banner-content">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M12 2v6"></path><path d="m8 5 4 3 4-3"></path>
        <path d="M20 13v6a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-6"></path>
      </svg>
      <span>${_("Your configuration is missing %(count)s new setting(s) from a recent update.", { count })}</span>
      <button class="btn btn-sm btn-primary" data-action="importMissingSettings">${_("Import defaults")}</button>
      <button class="auth-banner-close" data-action="dismissEnvUpdateBanner" title="Dismiss"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg></button>
    </div>
  `,
  )
}

function showExampleMissingBanner(download) {
  const link = download.blob_url
    ? ` <a href="${escapeHtml(download.blob_url)}" target="_blank" rel="noopener noreferrer">${_("view on GitHub")}</a>`
    : ""
  insertBanner(
    "envUpdateBanner",
    "auth-required-banner warning-box",
    `
    <div class="auth-banner-content">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path>
        <line x1="12" y1="9" x2="12" y2="13"></line><line x1="12" y1="17" x2="12.01" y2="17"></line>
      </svg>
      <span>${_("The .env.example template is missing. Re-download it for your version to enable default imports.")}${link}</span>
      <button class="btn btn-sm btn-primary" data-action="downloadEnvExample">${_("Download template")}</button>
      <button class="auth-banner-close" data-action="dismissEnvUpdateBanner" title="Dismiss"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg></button>
    </div>
  `,
  )
}

export function dismissEnvUpdateBanner() {
  _envUpdateBannerDismissed = true
  removeBanner("envUpdateBanner")
}

export async function importMissingSettings() {
  try {
    const resp = await fetch("/api/settings/reconcile", { method: "POST" })
    const data = await resp.json()
    if (!resp.ok) throw new Error(data.error || _("Failed to import settings"))
    removeBanner("envUpdateBanner")
    const count = Array.isArray(data.imported) ? data.imported.length : 0
    if (data.backup) {
      showToast(_("Imported %(count)s setting(s). Backup saved as %(backup)s.", { count, backup: data.backup }), "success")
    } else {
      showToast(_("Imported %(count)s setting(s).", { count }), "success")
    }
    await loadSettings()
    showRestartBanner()
  } catch (error) {
    showToast(error.message || _("Failed to import settings"), "error")
  }
}

export async function downloadEnvExample() {
  try {
    const resp = await fetch("/api/settings/download-example", { method: "POST" })
    const data = await resp.json()
    if (!resp.ok) throw new Error(data.error || _("Could not download .env.example"))
    removeBanner("envUpdateBanner")
    showToast(_("Downloaded the latest .env.example template."), "success")
    await checkEnvCompleteness()
  } catch (error) {
    showToast(error.message || _("Could not download .env.example"), "error")
  }
}

export async function testWebhook() {
  const urlInput = document.getElementById("WEBHOOK_URL")
  const url = urlInput?.value?.trim()
  if (!url) {
    showToast(_("Enter a webhook URL first"), "warning")
    return
  }
  try {
    const resp = await fetch("/api/webhook/test", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    })
    const data = await resp.json()
    if (resp.ok) {
      showToast(_("Test webhook sent successfully!"), "success")
    } else {
      showToast(data.error || _("Webhook test failed"), "error")
    }
  } catch (_error) {
    showToast(_("Webhook test failed"), "error")
  }
}

const RESTART_POLL_MS = 1000
const RESTART_WAIT_MS = 90_000

/** What the restart would cut short right now: a sync, a scrobbler poll. */
async function runningWork() {
  const [sync, scrobbler] = await Promise.all([fetchJson("/api/status").catch(() => ({})), fetchJson("/api/scrobbler/status").catch(() => ({}))])
  return { sync: Boolean(sync.running), poll: Boolean(scrobbler.polling) }
}

function setRestarting(btn, on) {
  if (btn) {
    if (on) btn.dataset.label = btn.textContent
    btn.disabled = on
    btn.textContent = on ? _("Restarting...") : btn.dataset.label || _("Restart Now")
  }
  const state = btn?.closest(".form-group, .auth-banner-content")?.querySelector("[data-restart-state]")
  if (state) state.hidden = !on
  document.body.classList.toggle("server-restarting", on)
}

/**
 * Restart the server (the banner's Restart Now and Settings, Advanced): ask first, naming a sync or a
 * scrobbler poll that is running, then show the restart until a new server process answers and reload.
 */
export async function restartServer(el) {
  const btn = el instanceof HTMLElement ? el : document.querySelector("#restartBanner .btn-primary")
  const work = await runningWork()
  const message = [_("The server restarts and this page reloads by itself once it answers again, usually within seconds.")]
  if (work.sync) message.push(_("A sync is running right now. If the server restarts before it ends, the sync may not finish cleanly."))
  if (work.poll) message.push(_("A scrobbler poll is running right now. If the server restarts before it ends, the poll may not finish cleanly."))
  const ok = await confirmDialog({
    title: _("Restart the server?"),
    message: message.join(" "),
    confirmLabel: _("Restart"),
    danger: work.sync || work.poll,
    focusCancel: work.sync || work.poll,
  })
  if (!ok) return

  setRestarting(btn, true)
  let data
  try {
    const response = await fetch("/api/restart", { method: "POST" })
    data = await response.json().catch(() => ({}))
    if (!response.ok) throw new Error(data.error || _("Failed to restart server"))
  } catch (error) {
    showToast(error.message || _("Failed to restart server"), "error")
    setRestarting(btn, false)
    return
  }
  showToast(_("Server restarting..."), "info")
  waitForRestart(data.instance, btn)
}

/** Reload once a server process other than ``oldInstance`` answers (the old one may still finish its requests). */
function waitForRestart(oldInstance, btn) {
  const deadline = Date.now() + RESTART_WAIT_MS
  const poll = async () => {
    try {
      const response = await fetch("/api/healthz", { cache: "no-store" })
      if (response.ok) {
        const data = await response.json().catch(() => ({}))
        if (!oldInstance || (data.instance && data.instance !== oldInstance)) {
          window.location.reload()
          return
        }
      }
    } catch (_e) {}
    if (Date.now() < deadline) {
      setTimeout(poll, RESTART_POLL_MS)
    } else {
      setRestarting(btn, false)
      showToast(_("Server may have restarted. Please refresh manually."), "warning")
    }
  }
  setTimeout(poll, RESTART_POLL_MS)
}

const THEME_STORAGE_KEY = "ytm-theme"
const DEFAULT_THEME = "dark"
const LOCALE_COOKIE = "ytm-locale"
const DEFAULT_LOCALE = "en"

export function initTheme() {
  const savedTheme = localStorage.getItem(THEME_STORAGE_KEY) || DEFAULT_THEME
  applyTheme(savedTheme)

  const themeSelect = document.getElementById("theme-select")
  if (themeSelect) {
    themeSelect.value = savedTheme
    themeSelect.addEventListener("change", e => {
      applyTheme(e.target.value)
      saveTheme(e.target.value)
      onParentThemeChanged()
    })
  }

  const customToggle = document.getElementById("custom-theme-toggle")
  if (customToggle) {
    customToggle.checked = !!loadCustomTheme().enabled
    customToggle.addEventListener("change", e => {
      setCustomEnabled(e.target.checked)
    })
  }

  applyCustomTheme()
}

function applyTheme(theme) {
  if (theme === "dark" || theme === DEFAULT_THEME) {
    document.documentElement.removeAttribute("data-theme")
  } else {
    document.documentElement.setAttribute("data-theme", theme)
  }
}

function saveTheme(theme) {
  localStorage.setItem(THEME_STORAGE_KEY, theme)
}

function initLocale() {
  const localeSelect = document.getElementById("locale-select")
  if (!localeSelect) return

  const saved =
    document.cookie
      .split("; ")
      .find(c => c.startsWith(`${LOCALE_COOKIE}=`))
      ?.split("=")[1] || DEFAULT_LOCALE
  localeSelect.value = saved

  localeSelect.addEventListener("change", e => {
    // biome-ignore lint/suspicious/noDocumentCookie: intended
    document.cookie = `${LOCALE_COOKIE}=${e.target.value};path=/;max-age=31536000;SameSite=Lax`
    location.reload()
  })
}

export function initSettings(switchTabFn) {
  const settingsForm = document.getElementById("settingsForm")
  if (settingsForm) {
    settingsForm.addEventListener("submit", saveSettings)
    loadSettings()
  }

  initTheme()
  initLocale()
  initSettingsNav()
  initCollapsibleSections()
  initConditionalSettings()
  initSourceSelect()
  initHistoryDbToggle()
  initLocalHistoryToggle()
  initLocalHistoryImportDropzone()
  loadSchedulerStatus()

  const importInput = document.getElementById("customThemeImportInput")
  if (importInput) {
    importInput.addEventListener("change", e => window.onCustomThemeImportChange?.(e))
  }

  return tabId => {
    switchTabFn(tabId)
    if (tabId === "settings") {
      loadSettings()
      loadSchedulerStatus()
    }
    if (tabId === "history" && window.loadHistoryData) {
      window.loadHistoryData()
    }
  }
}

function initSettingsNav() {
  const nav = document.querySelector(".settings-nav")
  if (!nav) return
  const items = [...nav.querySelectorAll(".settings-nav-item")]
  const pages = [...document.querySelectorAll(".settings-page")]

  const activate = target => {
    for (const item of items) {
      item.classList.toggle("active", item.dataset.settingsNav === target)
    }
    for (const page of pages) {
      page.classList.toggle("active", page.dataset.settingsPage === target)
    }
    const scroller = document.querySelector(".settings-pages")
    if (scroller) scroller.scrollTop = 0
  }

  for (const item of items) {
    item.addEventListener("click", () => activate(item.dataset.settingsNav))
  }
}

const SETTINGS_COLLAPSE_KEY = "ytm-settings-collapsed"

function loadCollapsedSections() {
  try {
    const raw = localStorage.getItem(SETTINGS_COLLAPSE_KEY)
    if (!raw) return new Set()
    const parsed = JSON.parse(raw)
    return new Set(Array.isArray(parsed) ? parsed : [])
  } catch (_e) {
    return new Set()
  }
}

function saveCollapsedSections(collapsed) {
  try {
    localStorage.setItem(SETTINGS_COLLAPSE_KEY, JSON.stringify([...collapsed]))
  } catch (_e) {}
}

const CHEVRON_SVG = `<svg class="settings-section-chevron" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"></polyline></svg>`

function initCollapsibleSections() {
  const sections = document.querySelectorAll(".settings-section[data-settings-section]")
  if (!sections.length) return

  const collapsed = loadCollapsedSections()

  for (const section of sections) {
    const key = section.dataset.settingsSection
    const title = section.querySelector(":scope > .settings-section-title")
    if (!key || !title) continue

    let body = section.querySelector(":scope > .settings-section-body")
    if (!body) {
      body = document.createElement("div")
      body.className = "settings-section-body"
      const rest = [...section.children].filter(child => child !== title)
      for (const child of rest) body.appendChild(child)
      section.appendChild(body)
    }

    section.classList.add("is-collapsible")
    if (!title.querySelector(".settings-section-chevron")) {
      title.insertAdjacentHTML("beforeend", CHEVRON_SVG)
    }
    title.setAttribute("data-settings-toggle", "")
    title.setAttribute("role", "button")
    title.setAttribute("tabindex", "0")

    const applyState = isCollapsed => {
      section.classList.toggle("collapsed", isCollapsed)
      title.setAttribute("aria-expanded", isCollapsed ? "false" : "true")
    }

    applyState(collapsed.has(key))

    const toggle = () => {
      const nowCollapsed = !section.classList.contains("collapsed")
      applyState(nowCollapsed)
      if (nowCollapsed) collapsed.add(key)
      else collapsed.delete(key)
      saveCollapsedSections(collapsed)
    }

    title.addEventListener("click", toggle)
    title.addEventListener("keydown", e => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault()
        toggle()
      }
    })
  }
}

function evaluateShowIf(spec) {
  return spec
    .trim()
    .split(/\s+/)
    .filter(Boolean)
    .every(cond => {
      const [id, rawValue] = cond.split("=")
      const ctrl = document.getElementById(id)
      if (!ctrl) return true
      if (rawValue !== undefined) {
        const wanted = rawValue.split("|")
        return wanted.includes(ctrl.value)
      }
      if (ctrl.type === "checkbox") return ctrl.checked
      return Boolean(ctrl.value)
    })
}

function updateConditionalSettings() {
  const form = document.getElementById("settingsForm")
  if (!form) return
  for (const el of form.querySelectorAll("[data-show-if]")) {
    const spec = el.getAttribute("data-show-if")
    el.classList.toggle("setting-hidden", !evaluateShowIf(spec))
  }
}

/** The source names and the connection status in Settings follow the source picked in the form, before any save. */
function showFormSource() {
  const select = document.getElementById("SCROBBLE_SOURCE")
  if (!select) return
  for (const el of document.querySelectorAll("#settingsForm [data-source-name]")) {
    el.textContent = SOURCE_LABELS[select.value] || select.value
  }
  rerenderScrobblerAuthStatus()
}

function initSourceSelect() {
  const select = document.getElementById("SCROBBLE_SOURCE")
  if (!select) return
  select.addEventListener("change", showFormSource)
  for (const id of ["LISTENBRAINZ_USER", "AUDIOSCROBBLER_USER", "AUDIOSCROBBLER_API_SECRET"]) {
    document.getElementById(id)?.addEventListener("input", rerenderScrobblerAuthStatus)
  }
}

function initConditionalSettings() {
  const form = document.getElementById("settingsForm")
  if (!form) return

  const controllerIds = new Set()
  for (const el of form.querySelectorAll("[data-show-if]")) {
    for (const cond of el.getAttribute("data-show-if").trim().split(/\s+/)) {
      const id = cond.split("=")[0]
      if (id) controllerIds.add(id)
    }
  }

  for (const id of controllerIds) {
    const ctrl = document.getElementById(id)
    if (ctrl) ctrl.addEventListener("change", updateConditionalSettings)
  }

  window._updateConditionalSettings = updateConditionalSettings
  updateConditionalSettings()
}

function refreshHistoryBackfillVisibility() {
  const checkbox = document.getElementById("HISTORY_DB_ENABLED")
  const backfillSection = document.getElementById("historyBackfillSection")
  if (!checkbox || !backfillSection) return
  backfillSection.style.display = checkbox.checked ? "" : "none"
  const dataMgmtGroup = document.getElementById("historyDataMgmtGroup")
  if (dataMgmtGroup) dataMgmtGroup.style.display = checkbox.checked ? "" : "none"
  if (checkbox.checked) loadHistoryDbSize()
}

function initHistoryDbToggle() {
  const checkbox = document.getElementById("HISTORY_DB_ENABLED")
  if (!checkbox) return
  checkbox.addEventListener("change", refreshHistoryBackfillVisibility)
}

function initLocalHistoryToggle() {
  const checkbox = document.getElementById("USE_LOCAL_HISTORY_DB")
  if (!checkbox) return
  checkbox.addEventListener("change", refreshLocalHistoryVisibility)
}

function refreshLocalHistoryVisibility() {
  const checkbox = document.getElementById("USE_LOCAL_HISTORY_DB")
  const actions = document.getElementById("localHistoryActions")
  const dataMgmtGroup = document.getElementById("localHistoryDataMgmtGroup")
  const enabled = !!checkbox?.checked
  if (actions) actions.style.display = enabled ? "" : "none"
  if (dataMgmtGroup) dataMgmtGroup.style.display = enabled ? "" : "none"
  loadLocalHistoryStatus()
}

async function loadLocalHistoryStatus() {
  const el = document.getElementById("localHistoryStatus")
  if (!el) return
  const checkbox = document.getElementById("USE_LOCAL_HISTORY_DB")
  if (checkbox && !checkbox.checked) {
    el.textContent = ""
    return
  }
  try {
    const r = await fetch("/api/listen-history/status")
    if (!r.ok) return
    const data = await r.json()
    if (!data.enabled) {
      el.textContent = _("Not yet synced: run a sync to build the local history database.")
      return
    }
    const kb = data.db_size_bytes != null ? (data.db_size_bytes / 1024).toFixed(1) : "?"
    const tracks = data.total_tracks ?? 0
    const plays = data.total_plays ?? 0
    if (tracks === 0) {
      el.textContent = _("Not yet synced: run a sync to build the local history database.")
    } else {
      el.textContent = `${tracks} ${_("unique tracks")} \u00b7 ${plays} ${_("plays")} \u00b7 ${kb} KB`
    }
  } catch (_e) {}
}

export function clearLocalHistory() {
  showModal("clearLocalHistoryModal")
}

export async function confirmClearLocalHistory() {
  closeModal("clearLocalHistoryModal")
  try {
    const r = await fetch("/api/listen-history/clear", { method: "POST" })
    if (!r.ok) {
      const data = await r.json()
      throw new Error(data.error || _("Failed to clear the local history"))
    }
    showToast(_("Local history cleared"), "success")
    loadLocalHistoryStatus()
  } catch (e) {
    showToast(e.message || _("Failed to clear the local history"), "error")
  }
}

export function localHistoryExport() {
  window.location.href = "/api/listen-history/export"
}

export function showLocalHistoryDataModal() {
  pendingLocalHistoryImportFile = null
  const preview = document.getElementById("history-import-preview")
  if (preview) preview.style.display = "none"
  const dropzone = document.getElementById("history-import-dropzone")
  if (dropzone) dropzone.classList.remove("dragover")
  showModal("localHistoryDataModal")
}

let pendingLocalHistoryImportFile = null
let _historyDropzoneInited = false

export function initLocalHistoryImportDropzone() {
  if (_historyDropzoneInited) return
  const dropzone = document.getElementById("history-import-dropzone")
  const fileInput = document.getElementById("history-import-file-input")
  if (!dropzone || !fileInput) return
  _historyDropzoneInited = true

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
    if (file) _previewLocalHistoryImportFile(file)
  })
  fileInput.addEventListener("change", () => {
    const file = fileInput.files?.[0]
    if (file) _previewLocalHistoryImportFile(file)
    fileInput.value = ""
  })
}

function _previewLocalHistoryImportFile(file) {
  if (!file.name.endsWith(".json")) {
    showToast(_("Please select a JSON file"), "error")
    return
  }
  const reader = new FileReader()
  reader.onload = e => {
    try {
      const data = JSON.parse(e.target.result)
      const count = Array.isArray(data?.scrobbles) ? data.scrobbles.length : 0
      pendingLocalHistoryImportFile = file
      const statsEl = document.getElementById("history-import-stats")
      if (statsEl) {
        statsEl.innerHTML = `
          <p><strong>${escapeHtml(file.name)}</strong></p>
          <p>${_("Tracks")}: <strong>${count}</strong></p>
        `
      }
      const preview = document.getElementById("history-import-preview")
      if (preview) preview.style.display = ""
    } catch (_err) {
      showToast(_("Invalid JSON file"), "error")
    }
  }
  reader.readAsText(file)
}

export async function confirmLocalHistoryImportMerge() {
  await submitLocalHistoryImport("merge")
}

export async function confirmLocalHistoryImportReplace() {
  await submitLocalHistoryImport("replace")
}

async function submitLocalHistoryImport(mode) {
  const file = pendingLocalHistoryImportFile
  if (!file) return
  try {
    const fd = new FormData()
    fd.append("file", file)
    fd.append("mode", mode)
    const r = await fetch("/api/listen-history/import", { method: "POST", body: fd })
    const data = await r.json()
    if (!r.ok) {
      throw new Error(data.error || _("Import failed"))
    }
    showToast(`${_("Imported:")} ${data.imported} ${_("tracks")}`, "success")
    pendingLocalHistoryImportFile = null
    const preview = document.getElementById("history-import-preview")
    if (preview) preview.style.display = "none"
    closeModal("localHistoryDataModal")
    loadLocalHistoryStatus()
  } catch (e) {
    showToast(e.message || _("Import failed"), "error")
  }
}

async function loadHistoryDbSize() {
  const el = document.getElementById("historyDbStatus")
  if (!el) return
  try {
    const r = await fetch("/api/history/status")
    if (!r.ok) return
    const data = await r.json()
    if (!data.enabled) {
      el.textContent = ""
      return
    }
    const kb = data.db_size_bytes != null ? (data.db_size_bytes / 1024).toFixed(1) : "?"
    const tracks = data.total_tracks ?? 0
    const syncs = data.total_syncs ?? 0
    el.textContent = `${tracks} ${_("lookups")} \u00b7 ${syncs} ${_("syncs")} \u00b7 ${kb} KB`
  } catch (_e) {}
}

export async function loadSchedulerStatus() {
  try {
    const response = await fetch("/api/scheduler/status")
    if (!response.ok) return

    const status = await response.json()
    await updateSchedulerUI(status)
  } catch (_error) {}
}

async function updateSchedulerUI(status) {
  const statusDiv = document.getElementById("schedulerStatus")
  const nextRunInfo = document.getElementById("nextRunInfo")
  const nextRunTime = document.getElementById("nextRunTime")

  if (!status.available) {
    if (statusDiv) {
      statusDiv.style.display = "block"
      statusDiv.innerHTML = `
        <div class="scheduler-status-badge scheduler-unavailable">
          <span class="scheduler-status-dot"></span>
          <span class="scheduler-status-text">${_("APScheduler not installed")}</span>
        </div>
      `
    }
    return
  }

  if (statusDiv) {
    statusDiv.style.display = "block"
    const isEnabled = status.enabled
    statusDiv.innerHTML = `
      <div class="scheduler-status-badge ${isEnabled ? "scheduler-active" : "scheduler-inactive"}">
        <span class="scheduler-status-dot"></span>
        <span class="scheduler-status-text">${isEnabled ? _("Automation Active") : _("Automation Disabled")}</span>
      </div>
    `
  }

  if (nextRunInfo && nextRunTime) {
    if (status.enabled && status.next_run) {
      nextRunInfo.style.display = "flex"
      const nextDate = new Date(status.next_run)
      const prefs = await getDateTimePrefs()
      nextRunTime.textContent = formatDateTime(nextDate, prefs)
    } else {
      nextRunInfo.style.display = "none"
    }
  }

  if (window._updateConditionalSettings) window._updateConditionalSettings()
}
