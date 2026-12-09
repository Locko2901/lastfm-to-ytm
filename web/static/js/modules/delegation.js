/**
 * Every click on an element with data-action runs that action, from the one table below. An action
 * gets the element, and reads what it acts on from its data attributes.
 */

import { appriseAdd, appriseDeleteEntry, appriseTestEntry, appriseTestNew, appriseToggleEntry } from "./apprise.js"
import { closeAuthModal, connectAuth } from "./auth.js"
import {
  _onTogglePlaylist as cacheAdminTogglePlaylist,
  cacheBulkDeleteSearch,
  cacheBulkDeleteTags,
  cacheClearPlaylistAll,
  cacheClearSearchAll,
  cacheClearSearchNotfound,
  cacheClearTagsAll,
  cacheRemovePlaylistEntry,
  cacheRemovePlaylistTrack,
  reloadCacheAdmin,
  showCacheAdminModal,
} from "./cacheAdmin.js"
import { appConfirmAccept, appConfirmCancel } from "./confirm.js"
import {
  deleteCustomExportFormat,
  deleteExportFormatByName,
  downloadCustomExport,
  editExportFormat,
  restoreDefaultExportFormats,
  saveCustomExportFormat,
  showCustomExportModal,
} from "./customExport.js"
import {
  blacklistArtistFromPlaylist,
  blacklistFromPlaylist,
  confirmDeletePlaylist,
  confirmSyncPlaylists,
  deleteCustomPlaylist,
  editCustomPlaylist,
  previewCustomPlaylist,
  saveCustomPlaylist,
  showCustomPlaylistModal,
  showSyncPlaylistsModal,
  syncCustomPlaylist,
  syncPlaylistsSelectAll,
  syncPlaylistsSelectNone,
  togglePlaylistPreview,
  unblacklistArtistFromPlaylist,
  unblacklistFromPlaylist,
} from "./customPlaylists.js"
import {
  cancelCustomThemeModal,
  exportCustomTheme,
  resetCustomTheme,
  saveCustomThemeFromModal,
  showCustomThemeModal,
  triggerImportCustomTheme,
} from "./customTheme.js"
import { toggleCustomPlaylistExport, togglePlaylistExport } from "./exportMenu.js"
import { goToFilter } from "./filters.js"
import { historyBackfill, historyData, historyVacuum, switchHistoryView } from "./history.js"
import {
  clearCacheEntry,
  clearTagCacheEntry,
  closeModal,
  confirmImport,
  detailBlacklist,
  detailOverride,
  exportData,
  removeTagOverride,
  showAddBlacklistArtistModal,
  showAddBlacklistModal,
  showAddOverrideModal,
  showBlacklistArtistModal,
  showBlacklistModal,
  showExportImportModal,
  showHistorySyncModal,
  showModal,
  showOverrideModal,
  showTagOverrideModal,
  showTrackDetailModal,
  unblacklistTrack,
} from "./modals.js"
import { dismissNotice } from "./notices.js"
import { togglePlaylistGraph } from "./playlistGraph.js"
import { deleteYtmPlaylist, discoverPlaylists, pruneWeeklies, trackSelectedPlaylists } from "./playlists.js"
import { scrobblerConnect, scrobblerConnectToken, scrobblerDisconnect, scrobblerPollNow, scrobblerReset } from "./scrobbler.js"
import {
  closeSettingsModal,
  dismissEnvUpdateBanner,
  dismissReloadBanner,
  dismissRestartBanner,
  downloadEnvExample,
  importMissingSettings,
  localHistoryData,
  restartServer,
  showSettingsField,
  showSettingsModal,
  testWebhook,
} from "./settings.js"
import {
  closeSetupWizard,
  dismissAndCloseFailureModal,
  dismissAuthBanner,
  dismissSyncFailureBanner,
  onAuthModalClose,
  openAuthFromSetup,
  setupNextStep,
  setupPrevStep,
  showFailureLogModal,
} from "./setup.js"
import {
  dismissDataUpdateBanner,
  goToSyncAndRun,
  openSyncDrawer,
  previewSync,
  reattachSync,
  runSyncDefault,
  runSyncFromPreview,
  stopSync,
  toggleSyncDrawer,
} from "./sync.js"
import { switchTab } from "./tabs.js"
import {
  clearTeleporterFile,
  showTeleporterModal,
  teleporterExport,
  teleporterImport,
  teleporterPreview,
  toggleTeleporterPassword,
} from "./teleporter.js"
import { hideNowPlaying } from "./utils.js"

/** Close the YouTube Music dialog; the setup wizard, when it is open on that step, shows what changed. */
export function closeAuthDialog() {
  closeAuthModal()
  onAuthModalClose()
}

/** An action's handler, for a track row's data attributes: artist, title and the tab it is on. */
const track = handler => el => handler(el.dataset.artist, el.dataset.title, el.dataset.tab)
/** An action's handler for a custom playlist, by its index. */
const playlist = handler => el => handler(parseInt(el.dataset.index, 10))
/** An action's handler for a custom playlist's track or artist (blacklisting one from it). */
const inPlaylist = handler => el => handler(parseInt(el.dataset.plIndex, 10), el.dataset.artist, el.dataset.title)

const actionHandlers = {
  hideNowPlaying: () => hideNowPlaying(),
  showSettingsModal: () => showSettingsModal(),
  closeSettingsModal: () => closeSettingsModal(),
  goToSyncAndRun: () => goToSyncAndRun(),
  toggleSyncDrawer: () => toggleSyncDrawer(),
  runSyncDefault: () => runSyncDefault(),
  previewSync: () => previewSync(),
  runSyncFromPreview: () => runSyncFromPreview(),
  stopSync: () => stopSync(),
  reattachSync: () => reattachSync(),
  openSyncDrawer: () => openSyncDrawer(),
  showAddBlacklistModal: () => showAddBlacklistModal(),
  showAddBlacklistArtistModal: () => showAddBlacklistArtistModal(),
  showAddOverrideModal: () => showAddOverrideModal(),
  showExportImportModal: () => showExportImportModal(),
  showTeleporterModal: () => showTeleporterModal(),
  teleporterExport: () => teleporterExport(),
  teleporterPreview: () => teleporterPreview(),
  teleporterImport: () => teleporterImport(),
  clearTeleporterFile: () => clearTeleporterFile(),
  toggleTeleporterPassword: el => toggleTeleporterPassword(el.dataset.target),
  closeSetupWizard: () => closeSetupWizard(),
  openAuthFromSetup: () => openAuthFromSetup(),
  setupPrevStep: () => setupPrevStep(),
  setupNextStep: () => setupNextStep(),
  closeAuthModal: () => closeAuthDialog(),
  connectAuth: () => connectAuth(),
  historyBackfill: () => historyBackfill(),
  historyVacuum: () => historyVacuum(),
  historyExport: () => historyData.exportDump(),
  showHistoryDataModal: () => historyData.show(),
  clearHistory: () => historyData.clear(),
  confirmHistoryImportMerge: () => historyData.importMerge(),
  confirmHistoryImportReplace: () => historyData.importReplace(),
  clearLocalHistory: () => localHistoryData.clear(),
  localHistoryExport: () => localHistoryData.exportDump(),
  showLocalHistoryDataModal: () => localHistoryData.show(),
  confirmLocalHistoryImportMerge: () => localHistoryData.importMerge(),
  confirmLocalHistoryImportReplace: () => localHistoryData.importReplace(),
  restartServer: el => restartServer(el),
  dismissRestartBanner: () => dismissRestartBanner(),
  dismissReloadBanner: () => dismissReloadBanner(),
  dismissEnvUpdateBanner: () => dismissEnvUpdateBanner(),
  dismissNotice: el => dismissNotice(el),
  importMissingSettings: () => importMissingSettings(),
  downloadEnvExample: () => downloadEnvExample(),
  testWebhook: () => testWebhook(),
  appriseAdd: () => appriseAdd(),
  appriseTestNew: () => appriseTestNew(),
  appriseTestEntry: el => appriseTestEntry(el.dataset.index),
  appriseToggleEntry: el => appriseToggleEntry(el.dataset.index),
  appriseDeleteEntry: el => appriseDeleteEntry(el.dataset.index),
  dismissAuthBanner: () => dismissAuthBanner(),
  showFailureLogModal: () => showFailureLogModal(),
  dismissSyncFailureBanner: () => dismissSyncFailureBanner(),
  dismissAndCloseFailureModal: () => dismissAndCloseFailureModal(),
  reloadPage: () => window.location.reload(),
  dismissDataUpdateBanner: () => dismissDataUpdateBanner(),
  switchHistoryView: el => switchHistoryView(el.dataset.historyViewTab || "tracks", el.dataset.historyViewFilter || "all"),
  showSettingsField: el => showSettingsField(el.dataset.settingsPage, el.dataset.field),
  scrobblerConnect: el => scrobblerConnect(el),
  scrobblerConnectToken: el => scrobblerConnectToken(el),
  scrobblerDisconnect: el => scrobblerDisconnect(el),
  scrobblerPollNow: () => scrobblerPollNow(),
  scrobblerReset: () => scrobblerReset(),

  closeModal: el => closeModal(el.dataset.modal),
  showModal: el => showModal(el.dataset.modal),

  goToFilter: el => goToFilter(el.dataset.tab, el.dataset.filter),
  switchTab: el => switchTab(el.dataset.tab),
  togglePlaylistGraph: () => togglePlaylistGraph(),
  togglePlaylistExport: () => togglePlaylistExport(),
  toggleCustomPlaylistExport: el => toggleCustomPlaylistExport(el.dataset.index),
  showCustomExportModal: el => showCustomExportModal(el),
  downloadCustomExport: () => downloadCustomExport(),
  saveCustomExportFormat: () => saveCustomExportFormat(),
  deleteCustomExportFormat: () => deleteCustomExportFormat(),
  deleteExportFormatByName: el => deleteExportFormatByName(el.dataset.name),
  editExportFormat: el => editExportFormat(el.dataset.name),
  restoreDefaultExportFormats: () => restoreDefaultExportFormats(),
  appConfirmAccept: () => appConfirmAccept(),
  appConfirmCancel: () => appConfirmCancel(),

  showOverrideModal: el => showOverrideModal(el.dataset.artist, el.dataset.title, el.dataset.tab, el.dataset.videoId || undefined),
  showBlacklistModal: track(showBlacklistModal),
  showBlacklistArtistModal: el => showBlacklistArtistModal(el.dataset.artist, el.dataset.tab),
  unblacklistTrack: el => unblacklistTrack(el.dataset.artist, el.dataset.title, el, el.dataset.tab),
  clearCacheEntry: el => clearCacheEntry(el.dataset.artist, el.dataset.title, el, el.dataset.tab),
  showTagOverrideModal: el => {
    const { artist, title, tab, tags } = el.dataset
    showTagOverrideModal(artist, title, tab, tags || "", el.dataset.sourceTags || "", el.dataset.hasOverride || "")
  },
  removeTagOverride: track(removeTagOverride),
  clearTagCacheEntry: el => clearTagCacheEntry(el.dataset.artist, el.dataset.title, el, el.dataset.tab),
  showCustomPlaylistModal: () => showCustomPlaylistModal(),
  editCustomPlaylist: playlist(editCustomPlaylist),
  deleteCustomPlaylist: el => deleteCustomPlaylist(parseInt(el.dataset.index, 10), el.dataset.name),
  syncCustomPlaylist: playlist(syncCustomPlaylist),
  previewCustomPlaylist: playlist(previewCustomPlaylist),
  showSyncPlaylistsModal: () => showSyncPlaylistsModal(),
  syncPlaylistsSelectAll: () => syncPlaylistsSelectAll(),
  syncPlaylistsSelectNone: () => syncPlaylistsSelectNone(),
  confirmSyncPlaylists: () => confirmSyncPlaylists(),
  confirmDeletePlaylist: () => confirmDeletePlaylist(),
  saveCustomPlaylist: () => saveCustomPlaylist(),
  togglePlaylistPreview: playlist(togglePlaylistPreview),
  blacklistFromPlaylist: inPlaylist(blacklistFromPlaylist),
  unblacklistFromPlaylist: inPlaylist(unblacklistFromPlaylist),
  blacklistArtistFromPlaylist: inPlaylist(blacklistArtistFromPlaylist),
  unblacklistArtistFromPlaylist: inPlaylist(unblacklistArtistFromPlaylist),
  expandTags: el => {
    const container = el.closest(".track-tags")
    if (container) container.classList.toggle("expanded")
  },

  exportData: el => exportData(el.dataset.type || "all"),
  confirmImport: () => confirmImport(),
  showHistorySyncModal: el => showHistorySyncModal(parseInt(el.dataset.syncId, 10)),
  showTrackDetailModal: el => showTrackDetailModal(el.dataset.artist, el.dataset.title),
  detailOverride: () => detailOverride(),
  detailBlacklist: () => detailBlacklist(),

  showCacheAdminModal: () => showCacheAdminModal(),
  reloadCacheAdmin: () => reloadCacheAdmin(),
  cacheClearSearchAll: () => cacheClearSearchAll(),
  cacheClearSearchNotfound: () => cacheClearSearchNotfound(),
  cacheBulkDeleteSearch: () => cacheBulkDeleteSearch(),
  cacheClearTagsAll: () => cacheClearTagsAll(),
  cacheBulkDeleteTags: () => cacheBulkDeleteTags(),
  cacheClearPlaylistAll: () => cacheClearPlaylistAll(),
  cacheRemovePlaylist: el => cacheRemovePlaylistEntry(el.dataset.name),
  cacheRemovePlaylistTrack: el => cacheRemovePlaylistTrack(el.dataset.name, el.dataset.videoId),
  cacheAdminTogglePlaylist: el => cacheAdminTogglePlaylist(el.dataset.name),

  discoverPlaylists: () => discoverPlaylists(),
  trackSelectedPlaylists: () => trackSelectedPlaylists(),
  deleteYtmPlaylist: el => deleteYtmPlaylist(el.dataset.id, el.dataset.name),
  pruneWeeklies: () => pruneWeeklies(),

  showCustomThemeModal: () => showCustomThemeModal(),
  cancelCustomThemeModal: () => cancelCustomThemeModal(),
  saveCustomThemeFromModal: () => saveCustomThemeFromModal(),
  resetCustomTheme: () => resetCustomTheme(),
  exportCustomTheme: () => exportCustomTheme(),
  triggerImportCustomTheme: () => triggerImportCustomTheme(),
}

export function initDelegation() {
  document.addEventListener("click", e => {
    const el = e.target.closest("[data-action]")
    if (!el) return

    if (e.target.closest("a") && e.target.closest("a") !== el) return

    const handler = actionHandlers[el.dataset.action]
    if (!handler) return

    if (el.dataset.stopPropagation != null) {
      e.stopPropagation()
    }

    handler(el)
  })

  document.addEventListener("click", e => {
    if (e.target.closest("a, button, form, input, [data-action]")) return
    const row = e.target.closest(".track-item")
    if (!row) return
    const artist = row.dataset.originalArtist
    const title = row.dataset.originalTitle
    if (artist && title) {
      showTrackDetailModal(artist, title)
    }
  })
}
