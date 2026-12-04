import { appriseAdd, appriseDeleteEntry, appriseTestEntry, appriseTestNew, appriseToggleEntry, initApprise } from "./modules/apprise.js"
import { closeAuthModal, connectAuth, initAuth } from "./modules/auth.js"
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
  initCacheAdmin,
  reloadCacheAdmin,
  showCacheAdminModal,
} from "./modules/cacheAdmin.js"
import { appConfirmAccept, appConfirmCancel, initConfirm } from "./modules/confirm.js"
import {
  deleteCustomExportFormat,
  deleteExportFormatByName,
  downloadCustomExport,
  editExportFormat,
  initExportFormats,
  loadExportFormats,
  renderExportFormatsSettings,
  restoreDefaultExportFormats,
  saveCustomExportFormat,
  showCustomExportModal,
} from "./modules/customExport.js"
import {
  blacklistArtistFromPlaylist,
  blacklistFromPlaylist,
  clearPreviewCache,
  confirmDeletePlaylist,
  confirmSyncPlaylists,
  deleteCustomPlaylist,
  editCustomPlaylist,
  initCustomPlaylists,
  loadPlaylistsData,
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
} from "./modules/customPlaylists.js"
import {
  cancelCustomThemeModal,
  exportCustomTheme,
  onCustomThemeImportChange,
  resetCustomTheme,
  saveCustomThemeFromModal,
  showCustomThemeModal,
  triggerImportCustomTheme,
} from "./modules/customTheme.js"
import { initDelegation } from "./modules/delegation.js"
import { initEvents, onEvent } from "./modules/events.js"
import { toggleCustomPlaylistExport, togglePlaylistExport } from "./modules/exportMenu.js"
import { filterCache, filterNotFound, filterTags, filterTracks, goToFilter, initFilters } from "./modules/filters.js"
import {
  clearHistory,
  confirmClearHistory,
  confirmHistoryImportMerge,
  confirmHistoryImportReplace,
  historyBackfill,
  historyExport,
  historyVacuum,
  initHistory,
  loadHistoryData,
  showHistoryDataModal,
  switchHistoryView,
} from "./modules/history.js"
import {
  clearCacheEntry,
  clearTagCacheEntry,
  closeModal,
  confirmImport,
  detailBlacklist,
  detailOverride,
  exportData,
  initModals,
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
} from "./modules/modals.js"
import { dismissNotice, initNotices } from "./modules/notices.js"
import { initNotifications } from "./modules/notifications.js"
import { togglePlaylistGraph } from "./modules/playlistGraph.js"
import { deleteYtmPlaylist, discoverPlaylists, loadTrackedPlaylists, pruneWeeklies, trackSelectedPlaylists } from "./modules/playlists.js"
import {
  initScrobbler,
  loadScrobblerData,
  refreshScrobblerAuthStatus,
  scrobblerConnect,
  scrobblerConnectToken,
  scrobblerDisconnect,
  scrobblerPollNow,
  scrobblerReset,
} from "./modules/scrobbler.js"
import {
  clearLocalHistory,
  closeSettingsModal,
  confirmClearLocalHistory,
  confirmLocalHistoryImportMerge,
  confirmLocalHistoryImportReplace,
  dismissEnvUpdateBanner,
  dismissReloadBanner,
  dismissRestartBanner,
  downloadEnvExample,
  importMissingSettings,
  initSettings,
  loadSettings,
  localHistoryExport,
  restartServer,
  saveSettings,
  showLocalHistoryDataModal,
  showSettingsField,
  showSettingsModal,
  testWebhook,
} from "./modules/settings.js"
import {
  checkFailureLog,
  closeSetupWizard,
  dismissAndCloseFailureModal,
  dismissAuthBanner,
  dismissSyncFailureBanner,
  initSetup,
  onAuthModalClose,
  openAuthFromSetup,
  setupNextStep,
  setupPrevStep,
  showFailureLogModal,
  showSetupWizard,
} from "./modules/setup.js"
import {
  closeSyncDrawer,
  dismissDataUpdateBanner,
  goToSyncAndRun,
  initSyncDrawerResize,
  openSyncDrawer,
  previewSync,
  reattachRunningSync,
  reattachSync,
  runSync,
  runSyncDefault,
  runSyncFromPreview,
  startDataWatcher,
  stopSync,
  toggleSyncDrawer,
} from "./modules/sync.js"
import { initTabs, switchTab } from "./modules/tabs.js"
import { initTagInput } from "./modules/tagInput.js"
import {
  clearTeleporterFile,
  initTeleporter,
  showTeleporterModal,
  teleporterExport,
  teleporterImport,
  teleporterPreview,
  toggleTeleporterPassword,
} from "./modules/teleporter.js"
import { initTooltips } from "./modules/tooltips.js"
import {
  hideNowPlaying,
  initNowPlaying,
  initNowPlayingScrollHide,
  refreshStats,
  restartNowPlaying,
  showToast,
  updateAutoSyncIndicator,
  updateLastSyncDisplay,
  updateSystemClock,
} from "./modules/utils.js"
import { registerPoller } from "./modules/visibility.js"

window.switchTab = switchTab
window.goToFilter = goToFilter

window.filterTracks = filterTracks
window.filterNotFound = filterNotFound
window.filterCache = filterCache
window.filterTags = filterTags
window.togglePlaylistGraph = togglePlaylistGraph
window.togglePlaylistExport = togglePlaylistExport
window.toggleCustomPlaylistExport = toggleCustomPlaylistExport
window.showCustomExportModal = showCustomExportModal
window.downloadCustomExport = downloadCustomExport
window.saveCustomExportFormat = saveCustomExportFormat
window.deleteCustomExportFormat = deleteCustomExportFormat
window.deleteExportFormatByName = deleteExportFormatByName
window.editExportFormat = editExportFormat
window.restoreDefaultExportFormats = restoreDefaultExportFormats
window.renderExportFormatsSettings = renderExportFormatsSettings
window.loadExportFormats = loadExportFormats
window.appConfirmAccept = appConfirmAccept
window.appConfirmCancel = appConfirmCancel

window.showModal = showModal
window.closeModal = closeModal
window.showBlacklistModal = showBlacklistModal
window.showBlacklistArtistModal = showBlacklistArtistModal
window.showOverrideModal = showOverrideModal
window.showAddOverrideModal = showAddOverrideModal
window.showAddBlacklistModal = showAddBlacklistModal
window.showAddBlacklistArtistModal = showAddBlacklistArtistModal
window.unblacklistTrack = unblacklistTrack
window.clearCacheEntry = clearCacheEntry
window.showTagOverrideModal = showTagOverrideModal
window.removeTagOverride = removeTagOverride
window.clearTagCacheEntry = clearTagCacheEntry

window.showExportImportModal = showExportImportModal
window.exportData = exportData
window.confirmImport = confirmImport
window.showHistorySyncModal = showHistorySyncModal
window.showTrackDetailModal = showTrackDetailModal
window.detailOverride = detailOverride
window.detailBlacklist = detailBlacklist

window.showTeleporterModal = showTeleporterModal
window.teleporterExport = teleporterExport
window.teleporterPreview = teleporterPreview
window.teleporterImport = teleporterImport
window.clearTeleporterFile = clearTeleporterFile
window.toggleTeleporterPassword = toggleTeleporterPassword

window.toggleSyncDrawer = toggleSyncDrawer
window.openSyncDrawer = openSyncDrawer
window.closeSyncDrawer = closeSyncDrawer
window.runSync = runSync
window.runSyncDefault = runSyncDefault
window.previewSync = previewSync
window.runSyncFromPreview = runSyncFromPreview
window.stopSync = stopSync
window.reattachSync = reattachSync
window.goToSyncAndRun = goToSyncAndRun

window.connectAuth = connectAuth
window.closeAuthModal = () => {
  closeAuthModal()
  onAuthModalClose()
}

window.loadSettings = loadSettings
window.saveSettings = saveSettings
window.showSettingsModal = showSettingsModal
window.showSettingsField = showSettingsField
window.closeSettingsModal = closeSettingsModal

window.showSetupWizard = showSetupWizard
window.setupNextStep = setupNextStep
window.setupPrevStep = setupPrevStep
window.closeSetupWizard = closeSetupWizard
window.openAuthFromSetup = openAuthFromSetup
window.dismissAuthBanner = dismissAuthBanner
window.showFailureLogModal = showFailureLogModal
window.dismissSyncFailureBanner = dismissSyncFailureBanner
window.dismissAndCloseFailureModal = dismissAndCloseFailureModal
window.checkFailureLog = checkFailureLog

window.dismissRestartBanner = dismissRestartBanner
window.dismissReloadBanner = dismissReloadBanner
window.dismissEnvUpdateBanner = dismissEnvUpdateBanner
window.dismissNotice = dismissNotice
window.importMissingSettings = importMissingSettings
window.downloadEnvExample = downloadEnvExample
window.restartServer = restartServer
window.testWebhook = testWebhook
window.appriseAdd = appriseAdd
window.appriseTestNew = appriseTestNew
window.appriseTestEntry = appriseTestEntry
window.appriseToggleEntry = appriseToggleEntry
window.appriseDeleteEntry = appriseDeleteEntry

window.showCustomThemeModal = showCustomThemeModal
window.cancelCustomThemeModal = cancelCustomThemeModal
window.saveCustomThemeFromModal = saveCustomThemeFromModal
window.resetCustomTheme = resetCustomTheme
window.exportCustomTheme = exportCustomTheme
window.triggerImportCustomTheme = triggerImportCustomTheme
window.onCustomThemeImportChange = onCustomThemeImportChange

window.showCustomPlaylistModal = showCustomPlaylistModal
window.editCustomPlaylist = editCustomPlaylist
window.deleteCustomPlaylist = deleteCustomPlaylist
window.confirmDeletePlaylist = confirmDeletePlaylist
window.saveCustomPlaylist = saveCustomPlaylist
window.togglePlaylistPreview = togglePlaylistPreview
window.syncCustomPlaylist = syncCustomPlaylist
window.previewCustomPlaylist = previewCustomPlaylist
window.showSyncPlaylistsModal = showSyncPlaylistsModal
window.syncPlaylistsSelectAll = syncPlaylistsSelectAll
window.syncPlaylistsSelectNone = syncPlaylistsSelectNone
window.confirmSyncPlaylists = confirmSyncPlaylists
window.blacklistFromPlaylist = blacklistFromPlaylist
window.unblacklistFromPlaylist = unblacklistFromPlaylist
window.blacklistArtistFromPlaylist = blacklistArtistFromPlaylist
window.unblacklistArtistFromPlaylist = unblacklistArtistFromPlaylist
window.loadPlaylistsData = loadPlaylistsData
window.clearPreviewCache = clearPreviewCache

window.showToast = showToast
window.refreshStats = refreshStats
window.updateAutoSyncIndicator = updateAutoSyncIndicator
window.restartNowPlaying = restartNowPlaying
window.hideNowPlaying = hideNowPlaying

window.historyBackfill = historyBackfill
window.historyVacuum = historyVacuum
window.historyExport = historyExport
window.showHistoryDataModal = showHistoryDataModal
window.clearHistory = clearHistory
window.confirmClearHistory = confirmClearHistory
window.confirmHistoryImportMerge = confirmHistoryImportMerge
window.confirmHistoryImportReplace = confirmHistoryImportReplace
window.loadHistoryData = loadHistoryData
window.switchHistoryView = switchHistoryView

window.clearLocalHistory = clearLocalHistory
window.confirmClearLocalHistory = confirmClearLocalHistory
window.localHistoryExport = localHistoryExport
window.showLocalHistoryDataModal = showLocalHistoryDataModal
window.confirmLocalHistoryImportMerge = confirmLocalHistoryImportMerge
window.confirmLocalHistoryImportReplace = confirmLocalHistoryImportReplace

window.showCacheAdminModal = showCacheAdminModal
window.reloadCacheAdmin = reloadCacheAdmin
window.cacheClearSearchAll = cacheClearSearchAll
window.cacheClearSearchNotfound = cacheClearSearchNotfound
window.cacheBulkDeleteSearch = cacheBulkDeleteSearch
window.cacheClearTagsAll = cacheClearTagsAll
window.cacheBulkDeleteTags = cacheBulkDeleteTags
window.cacheClearPlaylistAll = cacheClearPlaylistAll
window.cacheRemovePlaylistEntry = cacheRemovePlaylistEntry
window.cacheRemovePlaylistTrack = cacheRemovePlaylistTrack
window.cacheAdminTogglePlaylist = cacheAdminTogglePlaylist
window.discoverPlaylists = discoverPlaylists
window.loadTrackedPlaylists = loadTrackedPlaylists
window.trackSelectedPlaylists = trackSelectedPlaylists
window.deleteYtmPlaylist = deleteYtmPlaylist
window.pruneWeeklies = pruneWeeklies
window.loadScrobblerData = loadScrobblerData
window.refreshScrobblerAuthStatus = refreshScrobblerAuthStatus
window.scrobblerConnect = scrobblerConnect
window.scrobblerConnectToken = scrobblerConnectToken
window.scrobblerDisconnect = scrobblerDisconnect
window.scrobblerPollNow = scrobblerPollNow
window.scrobblerReset = scrobblerReset
initDelegation()

document.addEventListener("DOMContentLoaded", () => {
  registerPoller("systemClock", {
    callback: updateSystemClock,
    intervalMs: 1000,
  })

  onEvent("stats_changed", () => {
    updateLastSyncDisplay()
    if (window.refreshStats) window.refreshStats()
  })
  onEvent("scheduler_changed", () => {
    updateAutoSyncIndicator()
  })
  updateLastSyncDisplay()
  updateAutoSyncIndicator()
  initEvents()
  initNotices()

  initNowPlaying()
  initNowPlayingScrollHide()
  initTabs()
  initFilters()
  initModals(window.closeAuthModal)
  initSyncDrawerResize()
  reattachRunningSync()
  initTeleporter()

  const enhancedSwitchTab = initSettings(switchTab)
  window.switchTab = enhancedSwitchTab

  initAuth()
  initSetup()
  initTooltips()
  initNotifications()
  startDataWatcher()
  loadPlaylistsData()
  initCustomPlaylists()
  initHistory()
  initScrobbler()
  initCacheAdmin()
  initApprise()
  initExportFormats()
  initConfirm()

  initTagInput("tag-override-tags")
  initTagInput("add-tag-override-tags")
  initTagInput("custompl-tags")
  initTagInput("custompl-artists", "/api/artists/suggestions", "artists")
})

window.dismissDataUpdateBanner = dismissDataUpdateBanner
