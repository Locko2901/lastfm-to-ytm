/** The dashboard's standing notices (rendered by the server): a dismissal holds for the notice's data-dismiss-days. */

import { storageGet, storageSet } from "./utils.js"

const STORAGE_PREFIX = "notice-dismissed:"
const DAY_MS = 24 * 60 * 60 * 1000

function dismissedUntil(name) {
  return Number(storageGet(STORAGE_PREFIX + name)) || 0
}

export function initNotices() {
  for (const notice of document.querySelectorAll(".standing-notice[data-notice]")) {
    if (dismissedUntil(notice.dataset.notice) > Date.now()) notice.remove()
  }
}

export function dismissNotice(el) {
  const notice = el.closest(".standing-notice")
  if (!notice) return
  const days = Number(notice.dataset.dismissDays) || 1
  // Where storage is blocked, the notice comes back on the next load.
  storageSet(STORAGE_PREFIX + notice.dataset.notice, Date.now() + days * DAY_MS)
  notice.remove()
}

/** Render the notices again (after a save), so they follow the saved settings without a reload; a dismissal still holds. */
export async function refreshNotices() {
  const container = document.getElementById("standingNotices")
  if (!container) return
  try {
    const response = await fetch("/api/panel/notices")
    if (!response.ok) return
    container.innerHTML = await response.text()
    initNotices()
  } catch (_error) {
    // The notices stay as they are until the next load.
  }
}
