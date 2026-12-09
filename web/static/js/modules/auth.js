import { _ } from "./i18n.js"
import { closeModal } from "./modals.js"
import { fetchJson, jsonBody, removeBanner, showToast, withButtonLoading } from "./utils.js"

// The Connect button's icon while it waits: an arc, which its "loading" class spins.
const ICON_BUSY = '<circle cx="12" cy="12" r="10" stroke-dasharray="32" stroke-dashoffset="12"/>'
// How long the dialog shows a connection that worked before it closes.
const CLOSE_AFTER_MS = 1500

function removeAuthBanner() {
  removeBanner("authRequiredBanner")
}

export async function checkAuthStatus() {
  try {
    const data = await fetchJson("/api/auth/status")
    return data.browser_json_exists && data.valid
  } catch (_e) {
    return false
  }
}

export async function connectAuth() {
  const input = document.getElementById("authInput")
  const connectBtn = document.getElementById("authConnectBtn")
  const resultArea = document.getElementById("authResult")
  const text = input.value.trim()

  if (!text) {
    showToast(_("Please paste request headers first"), "error")
    input.focus()
    return
  }

  resultArea.style.display = "none"

  const icon = connectBtn.querySelector(".auth-btn-icon")
  const idleIcon = icon.innerHTML
  icon.innerHTML = ICON_BUSY
  await withButtonLoading(connectBtn, _("Connecting..."), () => submitHeaders(text), { label: connectBtn.querySelector(".auth-btn-text") })
  icon.innerHTML = idleIcon
}

/** Send the pasted headers and show the result; one that worked stays a moment, then the dialog closes. */
async function submitHeaders(text) {
  try {
    const response = await fetch("/api/auth/submit", jsonBody("POST", { headers_raw: text }))

    const data = await response.json()

    if (data.success) {
      showResult("success", buildSuccessMessage(data.lastLiked))
      showToast(_("YouTube Music connected!"), "success")
      removeAuthBanner()
      await new Promise(resolve => setTimeout(resolve, CLOSE_AFTER_MS))
      closeAuthModal()
    } else {
      showResult("error", data.error || _("Connection failed"))
      showToast(_("Connection failed"), "error")
    }
  } catch (_error) {
    showResult("error", _("Network error: check your connection and try again"))
    showToast(_("Connection failed"), "error")
  }
}

function buildSuccessMessage(lastLiked) {
  if (lastLiked) {
    return _("Connected! Last liked song: %(song)s", { song: lastLiked })
  }
  return _("Connected and verified!")
}

function showResult(type, message) {
  const resultArea = document.getElementById("authResult")
  const icon = document.getElementById("authResultIcon")
  const text = document.getElementById("authResultText")

  resultArea.style.display = "flex"
  resultArea.className = `auth-result auth-result-${type}`

  if (type === "success") {
    icon.innerHTML =
      '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline></svg>'
  } else {
    icon.innerHTML =
      '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><line x1="15" y1="9" x2="9" y2="15"></line><line x1="9" y1="9" x2="15" y2="15"></line></svg>'
  }

  text.textContent = message
}

export function closeAuthModal() {
  closeModal("authModal")

  const input = document.getElementById("authInput")
  const resultArea = document.getElementById("authResult")
  if (input) input.value = ""
  if (resultArea) resultArea.style.display = "none"

  updateAuthStatus()
}

export async function updateAuthStatus() {
  const statusEl = document.getElementById("ytmAuthStatus")
  if (!statusEl) return

  const textEl = statusEl.querySelector(".auth-status-text")

  try {
    const response = await fetch("/api/auth/status")
    const data = await response.json()

    if (data.browser_json_exists && data.valid) {
      statusEl.className = "auth-status valid"
      textEl.textContent = _("Configured")
    } else if (data.browser_json_exists) {
      statusEl.className = "auth-status invalid"
      textEl.textContent = _("Invalid")
    } else {
      statusEl.className = "auth-status missing"
      textEl.textContent = _("Not configured")
    }
  } catch (_error) {
    statusEl.className = "auth-status invalid"
    textEl.textContent = _("Error")
  }
}

export function initAuth() {
  const authInput = document.getElementById("authInput")
  if (authInput) {
    authInput.addEventListener("keydown", e => {
      if (e.key === "Enter" && !e.shiftKey && e.ctrlKey) {
        e.preventDefault()
        connectAuth()
      }
    })
  }

  updateAuthStatus()
}
