import { _ } from "./i18n.js"
import { closeModal, showModal } from "./modals.js"
import { showToast } from "./utils.js"

let _resolver = null

function settle(result) {
  const resolve = _resolver
  _resolver = null
  if (resolve) resolve(result)
}

export function confirmDialog({ title, message, confirmLabel, cancelLabel, danger = true, focusCancel = false } = {}) {
  settle(false)

  const titleEl = document.getElementById("appConfirmTitle")
  const msgEl = document.getElementById("appConfirmMessage")
  const acceptBtn = document.getElementById("appConfirmAcceptBtn")
  const cancelBtn = document.getElementById("appConfirmCancelBtn")
  if (titleEl) titleEl.textContent = title || _("Please confirm")
  if (msgEl) msgEl.textContent = message || ""
  if (acceptBtn) {
    acceptBtn.textContent = confirmLabel || _("Confirm")
    acceptBtn.classList.toggle("btn-danger", danger)
    acceptBtn.classList.toggle("btn-primary", !danger)
  }
  if (cancelBtn) cancelBtn.textContent = cancelLabel || _("Cancel")

  showModal("appConfirmModal")
  if (focusCancel) cancelBtn?.focus()
  else acceptBtn?.focus()
  return new Promise(resolve => {
    _resolver = resolve
  })
}

export function appConfirmAccept() {
  closeModal("appConfirmModal")
  settle(true)
}

export function appConfirmCancel() {
  closeModal("appConfirmModal")
  settle(false)
}

export function initConfirm() {
  const modal = document.getElementById("appConfirmModal")
  modal?.addEventListener("click", e => {
    if (e.target === modal) appConfirmCancel()
  })
  document.addEventListener(
    "keydown",
    e => {
      if (e.key === "Escape" && modal?.classList.contains("active")) {
        e.stopPropagation()
        appConfirmCancel()
      }
    },
    true,
  )
}

/**
 * Ask first, send the request, say how it went. ``confirm``: the question (a message, or confirmDialog's
 * options; none asks nothing). ``run``: the request. When it went through, ``done`` (a text, or a function
 * of what ``run`` returned) is a success toast and ``after`` (with the same) shows the change; when it, or
 * ``after``, failed, an error toast says ``failed(error)``, or the error's message.
 */
export async function confirmAndRun({ confirm, run, done, after, failed }) {
  if (confirm && !(await confirmDialog(typeof confirm === "string" ? { message: confirm } : confirm))) return
  try {
    const result = await run()
    if (done) showToast(typeof done === "function" ? done(result) : done, "success")
    await after?.(result)
  } catch (error) {
    showToast(failed ? failed(error) : error.message, "error")
  }
}
