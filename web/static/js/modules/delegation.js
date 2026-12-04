const actionHandlers = {
  hideNowPlaying: () => window.hideNowPlaying(),
  showSettingsModal: () => window.showSettingsModal(),
  closeSettingsModal: () => window.closeSettingsModal(),
  goToSyncAndRun: () => window.goToSyncAndRun(),
  toggleSyncDrawer: () => window.toggleSyncDrawer(),
  runSyncDefault: () => window.runSyncDefault(),
  previewSync: () => window.previewSync(),
  runSyncFromPreview: () => window.runSyncFromPreview(),
  stopSync: () => window.stopSync(),
  reattachSync: () => window.reattachSync(),
  showAddBlacklistModal: () => window.showAddBlacklistModal(),
  showAddBlacklistArtistModal: () => window.showAddBlacklistArtistModal(),
  showAddOverrideModal: () => window.showAddOverrideModal(),
  showExportImportModal: () => window.showExportImportModal(),
  showTeleporterModal: () => window.showTeleporterModal(),
  teleporterExport: () => window.teleporterExport(),
  teleporterPreview: () => window.teleporterPreview(),
  teleporterImport: () => window.teleporterImport(),
  clearTeleporterFile: () => window.clearTeleporterFile(),
  toggleTeleporterPassword: el => window.toggleTeleporterPassword(el.dataset.target),
  closeSetupWizard: () => window.closeSetupWizard(),
  openAuthFromSetup: () => window.openAuthFromSetup(),
  setupPrevStep: () => window.setupPrevStep(),
  setupNextStep: () => window.setupNextStep(),
  closeAuthModal: () => window.closeAuthModal(),
  connectAuth: () => window.connectAuth(),
  openSyncDrawer: () => window.openSyncDrawer(),
  historyBackfill: () => window.historyBackfill(),
  historyVacuum: () => window.historyVacuum(),
  historyExport: () => window.historyExport(),
  showHistoryDataModal: () => window.showHistoryDataModal(),
  clearHistory: () => window.clearHistory(),
  confirmClearHistory: () => window.confirmClearHistory(),
  confirmHistoryImportMerge: () => window.confirmHistoryImportMerge(),
  confirmHistoryImportReplace: () => window.confirmHistoryImportReplace(),
  clearLocalHistory: () => window.clearLocalHistory(),
  confirmClearLocalHistory: () => window.confirmClearLocalHistory(),
  localHistoryExport: () => window.localHistoryExport(),
  showLocalHistoryDataModal: () => window.showLocalHistoryDataModal(),
  confirmLocalHistoryImportMerge: () => window.confirmLocalHistoryImportMerge(),
  confirmLocalHistoryImportReplace: () => window.confirmLocalHistoryImportReplace(),
  restartServer: el => window.restartServer(el),
  dismissRestartBanner: () => window.dismissRestartBanner(),
  dismissReloadBanner: () => window.dismissReloadBanner(),
  dismissEnvUpdateBanner: () => window.dismissEnvUpdateBanner(),
  dismissNotice: el => window.dismissNotice(el),
  importMissingSettings: () => window.importMissingSettings(),
  downloadEnvExample: () => window.downloadEnvExample(),
  testWebhook: () => window.testWebhook(),
  appriseAdd: () => window.appriseAdd(),
  appriseTestNew: () => window.appriseTestNew(),
  appriseTestEntry: el => window.appriseTestEntry(el.dataset.index),
  appriseToggleEntry: el => window.appriseToggleEntry(el.dataset.index),
  appriseDeleteEntry: el => window.appriseDeleteEntry(el.dataset.index),
  dismissAuthBanner: () => window.dismissAuthBanner(),
  showFailureLogModal: () => window.showFailureLogModal(),
  dismissSyncFailureBanner: () => window.dismissSyncFailureBanner(),
  dismissAndCloseFailureModal: () => window.dismissAndCloseFailureModal(),
  reloadPage: () => window.location.reload(),
  dismissDataUpdateBanner: () => window.dismissDataUpdateBanner(),
  switchHistoryView: el => window.switchHistoryView(el.dataset.historyViewTab || "tracks", el.dataset.historyViewFilter || "all"),
  showSettingsField: el => window.showSettingsField(el.dataset.settingsPage, el.dataset.field),
  scrobblerConnect: el => window.scrobblerConnect(el),
  scrobblerConnectToken: el => window.scrobblerConnectToken(el),
  scrobblerDisconnect: el => window.scrobblerDisconnect(el),
  scrobblerPollNow: () => window.scrobblerPollNow(),
  scrobblerReset: () => window.scrobblerReset(),

  closeModal: el => window.closeModal(el.dataset.modal),
  showModal: el => window.showModal(el.dataset.modal),

  goToFilter: el => window.goToFilter(el.dataset.tab, el.dataset.filter),
  switchTab: el => window.switchTab(el.dataset.tab),
  togglePlaylistGraph: () => window.togglePlaylistGraph(),
  togglePlaylistExport: () => window.togglePlaylistExport(),
  toggleCustomPlaylistExport: el => window.toggleCustomPlaylistExport(el.dataset.index),
  showCustomExportModal: el => window.showCustomExportModal(el),
  downloadCustomExport: () => window.downloadCustomExport(),
  saveCustomExportFormat: () => window.saveCustomExportFormat(),
  deleteCustomExportFormat: () => window.deleteCustomExportFormat(),
  deleteExportFormatByName: el => window.deleteExportFormatByName(el.dataset.name),
  editExportFormat: el => window.editExportFormat(el.dataset.name),
  restoreDefaultExportFormats: () => window.restoreDefaultExportFormats(),
  appConfirmAccept: () => window.appConfirmAccept(),
  appConfirmCancel: () => window.appConfirmCancel(),

  showOverrideModal: el => {
    const { artist, title, tab, videoId } = el.dataset
    window.showOverrideModal(artist, title, tab, videoId || undefined)
  },
  showBlacklistModal: el => {
    const { artist, title, tab } = el.dataset
    window.showBlacklistModal(artist, title, tab)
  },
  showBlacklistArtistModal: el => {
    const { artist, tab } = el.dataset
    window.showBlacklistArtistModal(artist, tab)
  },
  unblacklistTrack: el => {
    const { artist, title, tab } = el.dataset
    window.unblacklistTrack(artist, title, el, tab)
  },
  clearCacheEntry: el => {
    const { artist, title, tab } = el.dataset
    window.clearCacheEntry(artist, title, el, tab)
  },
  showTagOverrideModal: el => {
    const { artist, title, tab, tags } = el.dataset
    const sourceTags = el.dataset.sourceTags || ""
    const hasOverride = el.dataset.hasOverride || ""
    window.showTagOverrideModal(artist, title, tab, tags || "", sourceTags, hasOverride)
  },
  removeTagOverride: el => {
    const { artist, title, tab } = el.dataset
    window.removeTagOverride(artist, title, tab)
  },
  clearTagCacheEntry: el => {
    const { artist, title, tab } = el.dataset
    window.clearTagCacheEntry(artist, title, el, tab)
  },
  showCustomPlaylistModal: () => window.showCustomPlaylistModal(),
  editCustomPlaylist: el => window.editCustomPlaylist(parseInt(el.dataset.index, 10)),
  deleteCustomPlaylist: el => window.deleteCustomPlaylist(parseInt(el.dataset.index, 10), el.dataset.name),
  syncCustomPlaylist: el => window.syncCustomPlaylist(parseInt(el.dataset.index, 10)),
  previewCustomPlaylist: el => window.previewCustomPlaylist(parseInt(el.dataset.index, 10)),
  showSyncPlaylistsModal: () => window.showSyncPlaylistsModal(),
  syncPlaylistsSelectAll: () => window.syncPlaylistsSelectAll(),
  syncPlaylistsSelectNone: () => window.syncPlaylistsSelectNone(),
  confirmSyncPlaylists: () => window.confirmSyncPlaylists(),
  confirmDeletePlaylist: () => window.confirmDeletePlaylist(),
  saveCustomPlaylist: () => window.saveCustomPlaylist(),
  togglePlaylistPreview: el => window.togglePlaylistPreview(parseInt(el.dataset.index, 10)),
  blacklistFromPlaylist: el => {
    const { artist, title, plIndex } = el.dataset
    window.blacklistFromPlaylist(parseInt(plIndex, 10), artist, title)
  },
  unblacklistFromPlaylist: el => {
    const { artist, title, plIndex } = el.dataset
    window.unblacklistFromPlaylist(parseInt(plIndex, 10), artist, title)
  },
  blacklistArtistFromPlaylist: el => {
    const { artist, plIndex } = el.dataset
    window.blacklistArtistFromPlaylist(parseInt(plIndex, 10), artist)
  },
  unblacklistArtistFromPlaylist: el => {
    const { artist, plIndex } = el.dataset
    window.unblacklistArtistFromPlaylist(parseInt(plIndex, 10), artist)
  },
  expandTags: el => {
    const container = el.closest(".track-tags")
    if (container) container.classList.toggle("expanded")
  },

  exportData: el => window.exportData(el.dataset.type || "all"),
  confirmImport: () => window.confirmImport(),
  showHistorySyncModal: el => window.showHistorySyncModal(parseInt(el.dataset.syncId, 10)),
  showTrackDetailModal: el => {
    const { artist, title } = el.dataset
    window.showTrackDetailModal(artist, title)
  },
  detailOverride: () => window.detailOverride(),
  detailBlacklist: () => window.detailBlacklist(),

  showCacheAdminModal: () => window.showCacheAdminModal(),
  reloadCacheAdmin: () => window.reloadCacheAdmin(),
  cacheClearSearchAll: () => window.cacheClearSearchAll(),
  cacheClearSearchNotfound: () => window.cacheClearSearchNotfound(),
  cacheBulkDeleteSearch: () => window.cacheBulkDeleteSearch(),
  cacheClearTagsAll: () => window.cacheClearTagsAll(),
  cacheBulkDeleteTags: () => window.cacheBulkDeleteTags(),
  cacheClearPlaylistAll: () => window.cacheClearPlaylistAll(),
  cacheRemovePlaylist: el => window.cacheRemovePlaylistEntry(el.dataset.name),
  cacheRemovePlaylistTrack: el => window.cacheRemovePlaylistTrack(el.dataset.name, el.dataset.videoId),
  cacheAdminTogglePlaylist: el => window.cacheAdminTogglePlaylist(el.dataset.name),

  discoverPlaylists: () => window.discoverPlaylists(),
  trackSelectedPlaylists: () => window.trackSelectedPlaylists(),
  deleteYtmPlaylist: el => window.deleteYtmPlaylist(el.dataset.id, el.dataset.name),
  pruneWeeklies: () => window.pruneWeeklies(),

  showCustomThemeModal: () => window.showCustomThemeModal(),
  cancelCustomThemeModal: () => window.cancelCustomThemeModal(),
  saveCustomThemeFromModal: () => window.saveCustomThemeFromModal(),
  resetCustomTheme: () => window.resetCustomTheme(),
  exportCustomTheme: () => window.exportCustomTheme(),
  triggerImportCustomTheme: () => window.triggerImportCustomTheme(),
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
      window.showTrackDetailModal(artist, title)
    }
  })
}
