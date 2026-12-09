/** A local database's data dialog: its status line, export, JSON import (merge or replace) and clearing. */

import { confirmAndRun } from "./confirm.js"
import { _ } from "./i18n.js"
import { closeModal, showModal } from "./modals.js"
import { bindFileDropzone, escapeHtml, fetchJson, fetchOk, NA, readJsonFile, showToast } from "./utils.js"

/** A database's size as its status line shows it: KB with one decimal, or NA when the server gave none. */
export function dbSizeKb(bytes) {
  return bytes == null ? NA : `${(bytes / 1024).toFixed(1)} KB`
}

/**
 * The data dialog of one database. ``ids``: ``modal`` (the dialog), ``status`` (the status line) and
 * ``import`` (the start of the import elements' ids: ``<import>-dropzone``, ``-file-input``, ``-preview``,
 * ``-stats``). ``counts(data)`` lists what a picked dump holds as [label, number] pairs. ``texts``:
 * ``status(data)`` (the status line from the status answer), ``imported(data)`` (from the import answer),
 * ``clear`` (the clear button's label, also the title of the question before it), ``clearQuestion``,
 * ``cleared`` and ``clearFailed``. ``after`` shows the change once an import or a clear went through.
 */
export function dbDataManager({ ids, exportUrl, importUrl, clearUrl, statusUrl, counts, texts, after }) {
  const byId = suffix => document.getElementById(`${ids.import}-${suffix}`)
  let pendingFile = null
  let dropzoneBound = false

  function hidePreview() {
    const preview = byId("preview")
    if (preview) preview.style.display = "none"
  }

  function previewFile(file) {
    readJsonFile(file, data => {
      const shown = counts(data)
      pendingFile = file
      const stats = byId("stats")
      if (stats) {
        stats.innerHTML = `
        <p><strong>${escapeHtml(file.name)}</strong></p>
        <p>${shown.map(([label, count]) => `${label}: <strong>${count}</strong>`).join(" &middot; ")}</p>
      `
      }
      const preview = byId("preview")
      if (preview) preview.style.display = ""
    })
  }

  async function submitImport(mode) {
    const file = pendingFile
    if (!file) return
    try {
      const form = new FormData()
      form.append("file", file)
      form.append("mode", mode)
      const data = await fetchJson(importUrl, { method: "POST", body: form }, { fallback: _("Import failed") })
      showToast(texts.imported(data), "success")
      pendingFile = null
      hidePreview()
      closeModal(ids.modal)
      await after()
    } catch (e) {
      showToast(e.message, "error")
    }
  }

  /** Show the status line for ``data`` (the status answer), or nothing for null. */
  function showStatus(data) {
    const el = document.getElementById(ids.status)
    if (el) el.textContent = data ? texts.status(data) : ""
  }

  return {
    showStatus,

    /** Ask the server for the status and show it; the line stays as it was when that fails. */
    async loadStatus() {
      try {
        showStatus(await fetchJson(statusUrl))
      } catch (_e) {}
    },

    /** A picked or dropped dump shows its counts before it is imported; bound once. */
    bindDropzone() {
      const dropzone = byId("dropzone")
      const input = byId("file-input")
      if (dropzoneBound || !dropzone || !input) return
      dropzoneBound = true
      bindFileDropzone(dropzone, input, previewFile)
    },

    show() {
      pendingFile = null
      hidePreview()
      byId("dropzone")?.classList.remove("dragover")
      showModal(ids.modal)
    },

    exportDump() {
      window.location.href = exportUrl
    },

    importMerge: () => submitImport("merge"),
    importReplace: () => submitImport("replace"),

    clear: () =>
      confirmAndRun({
        confirm: { title: texts.clear, message: texts.clearQuestion, confirmLabel: texts.clear },
        run: () => fetchOk(clearUrl, { method: "POST" }, { fallback: texts.clearFailed }),
        done: texts.cleared,
        after,
      }),
  }
}
