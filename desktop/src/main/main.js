'use strict';

const { app, BrowserWindow, Menu, shell, ipcMain, net } = require('electron');
const path = require('path');

const config = require('./config');
const errors = require('./errors');

const APP_TITLE = 'الاتصالات الإدارية';
const RENDERER_DIR = path.join(__dirname, '..', 'renderer');
const ICON = path.join(__dirname, '..', 'assets', 'icon.png');
const LOAD_TIMEOUT_MS = 20000; // أقصى انتظار لرد السيرفر قبل إظهار شاشة الخطأ

// اسم التطبيق باللاتيني حتى يكون مسار الإعدادات على ويندوز بسيطًا وثابتًا:
// %APPDATA%\Administrative Communications\config.json
app.setName('Administrative Communications');
app.setAppUserModelId('com.ahmednayel.admincommunications');

let mainWindow = null;
let settingsWindow = null;
let settings = { serverUrl: config.DEFAULT_SERVER_URL, hasSaved: false };
let navToken = 0;
let loadTimer = null;
let awaitingRemote = false;

function isRemoteUrl(url) {
  return typeof url === 'string' && /^https?:\/\//i.test(url);
}

function clearLoadTimer() {
  if (loadTimer) {
    clearTimeout(loadTimer);
    loadTimer = null;
  }
}

function showLocal(page, query) {
  if (!mainWindow || mainWindow.isDestroyed()) return Promise.resolve();
  const clean = {};
  Object.keys(query || {}).forEach((key) => {
    clean[key] = query[key] == null ? '' : String(query[key]);
  });
  return mainWindow.loadFile(path.join(RENDERER_DIR, page), { query: clean }).catch(() => {});
}

function showError(info, address) {
  navToken++;
  awaitingRemote = false;
  clearLoadTimer();
  return showLocal('error.html', {
    code: info.code || '',
    title: info.title || '',
    message: info.message || '',
    hint: info.hint || '',
    address: address || ''
  });
}

/** يحمّل شاشة التحميل ثم يفتح عنوان السيرفر المحفوظ */
function connect() {
  if (!mainWindow || mainWindow.isDestroyed()) return;
  const token = ++navToken;
  awaitingRemote = true;
  clearLoadTimer();
  const target = settings.serverUrl;
  showLocal('loading.html', { address: target }).then(() => {
    if (token !== navToken || !mainWindow || mainWindow.isDestroyed()) return;
    loadTimer = setTimeout(() => {
      if (token !== navToken || !awaitingRemote) return;
      awaitingRemote = false;
      try {
        mainWindow.webContents.stop();
      } catch (err) {
        /* المتصفح الداخلي توقف بالفعل */
      }
      showError(errors.mapLoadError(null, 'ERR_TIMED_OUT'), target);
    }, LOAD_TIMEOUT_MS);
    mainWindow.loadURL(target).catch(() => {
      // الخطأ الحقيقي يصل عبر حدث did-fail-load
    });
  });
}

function createMainWindow() {
  mainWindow = new BrowserWindow({
    width: 1280,
    height: 820,
    minWidth: 1000,
    minHeight: 640,
    title: APP_TITLE,
    backgroundColor: '#0b1b33',
    icon: ICON,
    show: false,
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
      spellcheck: false
    }
  });

  mainWindow.once('ready-to-show', () => {
    mainWindow.show();
    mainWindow.focus();
  });

  mainWindow.on('closed', () => {
    mainWindow = null;
  });

  const contents = mainWindow.webContents;

  // الروابط الخارجية تُفتح في المتصفح، لا داخل البرنامج
  contents.setWindowOpenHandler(({ url }) => {
    if (isRemoteUrl(url)) shell.openExternal(url);
    return { action: 'deny' };
  });

  contents.on('will-navigate', (event, url) => {
    if (!isRemoteUrl(url)) return;
    const current = settings.serverUrl || '';
    let sameOrigin = false;
    try {
      sameOrigin = new URL(url).origin === new URL(current).origin;
    } catch (err) {
      sameOrigin = false;
    }
    if (!sameOrigin) {
      event.preventDefault();
      shell.openExternal(url);
    }
  });

  contents.on('did-finish-load', () => {
    if (!mainWindow || mainWindow.isDestroyed()) return;
    if (isRemoteUrl(contents.getURL())) {
      clearLoadTimer();
      awaitingRemote = false;
    }
  });

  contents.on('did-fail-load', (event, errorCode, errorDescription, validatedURL, isMainFrame) => {
    if (!isMainFrame) return;
    if (errorCode === -3) return; // ERR_ABORTED: تنقّل جديد بدأ، ليس خطأ
    if (!awaitingRemote) return;
    if (!isRemoteUrl(validatedURL)) return;
    showError(errors.mapLoadError(errorCode, errorDescription), settings.serverUrl);
  });

  contents.on('render-process-gone', () => {
    if (!awaitingRemote && mainWindow && isRemoteUrl(contents.getURL())) {
      showError(errors.mapLoadError(null, 'RENDERER_GONE'), settings.serverUrl);
    }
  });

  contents.on('certificate-error', (event) => {
    // لا نتجاوز أخطاء الشهادات تلقائيًا
    event.preventDefault();
  });

  contents.on('before-input-event', (event, input) => {
    if (input.type !== 'keyDown') return;
    const key = String(input.key || '').toLowerCase();
    if (key === 'f5' || (input.control && key === 'r')) {
      event.preventDefault();
      reloadCurrent();
    }
    if (input.control && key === ',') {
      event.preventDefault();
      openSettings();
    }
  });
}

function reloadCurrent() {
  if (!mainWindow || mainWindow.isDestroyed()) return;
  const current = mainWindow.webContents.getURL();
  if (isRemoteUrl(current) && !awaitingRemote) {
    awaitingRemote = true;
    const token = ++navToken;
    loadTimer = setTimeout(() => {
      if (token !== navToken || !awaitingRemote) return;
      awaitingRemote = false;
      try {
        mainWindow.webContents.stop();
      } catch (err) {
        /* تجاهل */
      }
      showError(errors.mapLoadError(null, 'ERR_TIMED_OUT'), settings.serverUrl);
    }, LOAD_TIMEOUT_MS);
    mainWindow.webContents.reload();
    return;
  }
  connect();
}

function openSettings() {
  if (settingsWindow && !settingsWindow.isDestroyed()) {
    settingsWindow.focus();
    return;
  }
  settingsWindow = new BrowserWindow({
    width: 620,
    height: 470,
    resizable: false,
    minimizable: false,
    maximizable: false,
    fullscreenable: false,
    title: 'إعدادات الاتصال',
    parent: mainWindow || undefined,
    modal: !!mainWindow,
    show: false,
    backgroundColor: '#0b1b33',
    icon: ICON,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false
    }
  });
  settingsWindow.setMenuBarVisibility(false);
  settingsWindow.loadFile(path.join(RENDERER_DIR, 'settings.html'), {
    query: {
      url: settings.serverUrl,
      firstRun: settings.hasSaved ? '0' : '1'
    }
  });
  settingsWindow.once('ready-to-show', () => {
    settingsWindow.show();
    settingsWindow.focus();
  });
  settingsWindow.on('closed', () => {
    settingsWindow = null;
  });
}

function closeSettings() {
  if (settingsWindow && !settingsWindow.isDestroyed()) settingsWindow.close();
}

/** اختبار الوصول للسيرفر بدون فتحه (يُستخدم من شاشة الإعدادات) */
function testConnection(rawUrl) {
  return new Promise((resolve) => {
    const url = config.normalizeUrl(rawUrl);
    if (!url) {
      resolve({ ok: false, message: 'العنوان غير صالح. اكتب عنوانًا مثل http://192.168.1.10:8000' });
      return;
    }
    let settled = false;
    const finish = (result) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      resolve(result);
    };
    let request;
    const timer = setTimeout(() => {
      // نسجّل النتيجة أولًا ثم نُلغي الطلب، حتى لا يظهر خطأ الإلغاء مكان رسالة المهلة
      finish({ ok: false, message: errors.MESSAGES.ERR_TIMED_OUT.title + ' — ' + errors.MESSAGES.ERR_TIMED_OUT.message });
      try {
        if (request) request.abort();
      } catch (err) {
        /* تجاهل */
      }
    }, 15000);
    try {
      // redirect: follow ضروري — السيرفر يعيد التوجيه إلى صفحة الدخول (302)،
      // و'manual' كان يُلغي التحويل ويُظهر فشلًا وهميًا رغم أن السيرفر يعمل.
      request = net.request({ method: 'GET', url, redirect: 'follow' });
    } catch (err) {
      finish({ ok: false, message: 'العنوان غير صالح: ' + err.message });
      return;
    }
    request.on('response', (response) => {
      const status = response.statusCode;
      response.on('data', () => {});
      response.on('end', () => {});
      finish({
        ok: true,
        status,
        message: 'السيرفر موجود ويرد على العنوان (كود ' + status + ').'
      });
    });
    request.on('error', (err) => {
      finish({ ok: false, message: errors.describeNetworkError(err) });
    });
    request.end();
  });
}

function buildMenu() {
  const template = [
    {
      label: APP_TITLE,
      submenu: [
        { label: 'إعدادات الاتصال…', accelerator: 'CmdOrCtrl+,', click: () => openSettings() },
        { type: 'separator' },
        { label: 'إعادة المحاولة', accelerator: 'CmdOrCtrl+Shift+R', click: () => connect() },
        { type: 'separator' },
        { label: 'خروج', role: 'quit' }
      ]
    },
    {
      label: 'عرض',
      submenu: [
        { label: 'إعادة تحميل', accelerator: 'F5', click: () => reloadCurrent() },
        { type: 'separator' },
        { label: 'تكبير', role: 'zoomIn' },
        { label: 'تصغير', role: 'zoomOut' },
        { label: 'الحجم الطبيعي', role: 'resetZoom' },
        { type: 'separator' },
        { label: 'ملء الشاشة', role: 'togglefullscreen' },
        { label: 'أدوات المطوّر', role: 'toggleDevTools' }
      ]
    },
    {
      label: 'مساعدة',
      submenu: [
        { label: 'فتح البرنامج في المتصفح', click: () => shell.openExternal(settings.serverUrl) },
        { label: 'حول البرنامج', click: () => {
          const { dialog } = require('electron');
          dialog.showMessageBox(mainWindow || undefined, {
            type: 'info',
            title: 'حول البرنامج',
            message: APP_TITLE,
            detail:
              'نسخة سطح المكتب ' + app.getVersion() + '\n' +
              'عنوان السيرفر الحالي: ' + settings.serverUrl + '\n\n' +
              'البرنامج يفتح منظومة الاتصالات الإدارية من جهاز السيرفر على شبكة المكتب.',
            buttons: ['حسنًا'],
            noLink: true
          });
        } }
      ]
    }
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

function registerIpc() {
  ipcMain.handle('config:get', () => ({ serverUrl: settings.serverUrl, hasSaved: settings.hasSaved }));

  ipcMain.handle('settings:test', (event, url) => testConnection(url));

  ipcMain.handle('settings:save', (event, url) => {
    const result = config.save(url);
    if (!result.ok) return result;
    settings = { serverUrl: result.serverUrl, hasSaved: true };
    closeSettings();
    connect();
    return result;
  });

  ipcMain.handle('settings:cancel', () => {
    closeSettings();
    return { ok: true };
  });

  ipcMain.handle('app:retry', () => {
    connect();
    return { ok: true };
  });

  ipcMain.handle('app:open-settings', () => {
    openSettings();
    return { ok: true };
  });

  ipcMain.handle('app:open-external', () => {
    if (isRemoteUrl(settings.serverUrl)) shell.openExternal(settings.serverUrl);
    return { ok: true };
  });

  ipcMain.handle('app:quit', () => {
    app.quit();
    return { ok: true };
  });
}

const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.show();
      mainWindow.focus();
    }
  });

  app.whenReady().then(() => {
    settings = config.read();
    registerIpc();
    buildMenu();
    createMainWindow();

    if (!settings.hasSaved) {
      // أول تشغيل: شاشة توضّح أن العنوان غير مضبوط + شاشة الإعدادات فوقها
      showError(errors.MESSAGES.NO_CONFIG, settings.serverUrl).then(() => {
        openSettings();
      });
    } else {
      connect();
    }

    app.on('activate', () => {
      if (BrowserWindow.getAllWindows().length === 0) {
        createMainWindow();
        connect();
      }
    });
  });

  app.on('window-all-closed', () => {
    app.quit();
  });
}
