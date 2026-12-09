import { initApprise } from "./modules/apprise.js"
import { initAuth } from "./modules/auth.js"
import {
  _onTogglePlaylist as cacheAdminTogglePlaylist,
  cacheClearSearchNotfound,
  cacheRemovePlaylistTrack,
  initCacheAdmin,
  showCacheAdminModal,
} from "./modules/cacheAdmin.js"
import { initConfirm } from "./modules/confirm.js"
import { deleteExportFormatByName, downloadCustomExport, showCustomExportModal } from "./modules/customExport.js"
import {
  blacklistArtistFromPlaylist,
  blacklistFromPlaylist,
  confirmDeletePlaylist,
  deleteCustomPlaylist,
  editCustomPlaylist,
  initCustomPlaylists,
  loadPlaylistsData,
  saveCustomPlaylist,
  showCustomPlaylistModal,
  unblacklistArtistFromPlaylist,
  unblacklistFromPlaylist,
} from "./modules/customPlaylists.js"
import { closeAuthDialog, initDelegation } from "./modules/delegation.js"
import { initEvents, onEvent } from "./modules/events.js"
import { initFilters } from "./modules/filters.js"
import { initHistory, switchHistoryView } from "./modules/history.js"
import {
  closeModal,
  initModals,
  showBlacklistModal,
  showExportImportModal,
  showHistorySyncModal,
  showModal,
  showTrackDetailModal,
} from "./modules/modals.js"
import { initNotices } from "./modules/notices.js"
import { initNotifications } from "./modules/notifications.js"
import { deleteYtmPlaylist, discoverPlaylists } from "./modules/playlists.js"
import { initScrobbler, loadScrobblerData, scrobblerDisconnect, scrobblerReset } from "./modules/scrobbler.js"
import { initSettings, showSettingsModal } from "./modules/settings.js"
import { checkFailureLog, initSetup, showFailureLogModal, showSetupWizard } from "./modules/setup.js"
import { initSyncDrawerResize, openSyncDrawer, reattachRunningSync, startDataWatcher } from "./modules/sync.js"
import { initTabs, switchTab } from "./modules/tabs.js"
import { initTagInput } from "./modules/tagInput.js"
import { initTeleporter, showTeleporterModal, teleporterPreview } from "./modules/teleporter.js"
import { initTooltips } from "./modules/tooltips.js"
import {
  initNowPlaying,
  initNowPlayingScrollHide,
  refreshStats,
  updateAutoSyncIndicator,
  updateLastSyncDisplay,
  updateSystemClock,
} from "./modules/utils.js"
import { registerPoller } from "./modules/visibility.js"

// The page's actions run from its data-action attributes (delegation.js). These few are also on window,
// because something outside the modules calls them: the frontend tests and the screenshot generator.
Object.assign(window, {
  blacklistArtistFromPlaylist,
  blacklistFromPlaylist,
  cacheAdminTogglePlaylist,
  cacheClearSearchNotfound,
  cacheRemovePlaylistTrack,
  checkFailureLog,
  closeModal,
  confirmDeletePlaylist,
  deleteCustomPlaylist,
  deleteExportFormatByName,
  deleteYtmPlaylist,
  discoverPlaylists,
  downloadCustomExport,
  editCustomPlaylist,
  loadPlaylistsData,
  loadScrobblerData,
  openSyncDrawer,
  saveCustomPlaylist,
  scrobblerDisconnect,
  scrobblerReset,
  showBlacklistModal,
  showCacheAdminModal,
  showCustomExportModal,
  showCustomPlaylistModal,
  showExportImportModal,
  showFailureLogModal,
  showHistorySyncModal,
  showModal,
  showSettingsModal,
  showSetupWizard,
  showTeleporterModal,
  showTrackDetailModal,
  switchHistoryView,
  switchTab,
  teleporterPreview,
  unblacklistArtistFromPlaylist,
  unblacklistFromPlaylist,
})
initDelegation()

document.addEventListener("DOMContentLoaded", () => {
  registerPoller("systemClock", {
    callback: updateSystemClock,
    intervalMs: 1000,
  })

  onEvent("stats_changed", () => {
    updateLastSyncDisplay()
    refreshStats()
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
  initModals(closeAuthDialog)
  initSyncDrawerResize()
  reattachRunningSync()
  initTeleporter()

  initSettings()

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
  initConfirm()

  initTagInput("tag-override-tags")
  initTagInput("add-tag-override-tags")
  initTagInput("custompl-tags")
  initTagInput("custompl-artists", "/api/artists/suggestions", "artists")
})
