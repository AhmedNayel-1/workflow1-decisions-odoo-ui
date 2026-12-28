'use strict';

const { contextBridge, ipcRenderer } = require('electron');

// واجهة محدودة جدًا بين شاشات الإعداد/التحميل/الخطأ وبين عملية Electron الأساسية.
// لا يوجد أي وصول لـ Node داخل صفحات الويب.
contextBridge.exposeInMainWorld('desktopAPI', {
  getConfig: () => ipcRenderer.invoke('config:get'),
  testConnection: (url) => ipcRenderer.invoke('settings:test', url),
  saveSettings: (url) => ipcRenderer.invoke('settings:save', url),
  cancelSettings: () => ipcRenderer.invoke('settings:cancel'),
  retry: () => ipcRenderer.invoke('app:retry'),
  openSettings: () => ipcRenderer.invoke('app:open-settings'),
  openInBrowser: () => ipcRenderer.invoke('app:open-external'),
  quit: () => ipcRenderer.invoke('app:quit')
});
