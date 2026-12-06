/* رفيق المسح المحلي — تطبيق Electron يعمل في الخلفية على جهاز المستخدم.
 *
 * الحالة: كود أولي (scaffold). لم يُبنَ ولم يُشغَّل على ويندوز بعد، ولا NAPS2 مضمّن هنا.
 *
 * التشغيل:
 *   ScannerCompanion.exe                 أول تشغيل: يثبّت نفسه في %LOCALAPPDATA% ويشتغل في الخلفية
 *   ScannerCompanion.exe --background    تشغيل صامت في الخلفية (يستخدمه التشغيل التلقائي)
 *   ScannerCompanion.exe --install-silent  تثبيت صامت بلا نافذة (لتوزيع أجهزة المكتب)
 *   ScannerCompanion.exe --uninstall     إزالة التشغيل التلقائي والمجلد المثبت
 *
 * الواجهة المحلية (نفس عقد صفحة القرارات):
 *   GET  /health, /devices, /status   |   POST /scan  {device, source: flatbed|adf, format: pdf|images}
 */
const { app, Tray, Menu, nativeImage, dialog } = require('electron');
const http = require('http');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFile } = require('child_process');
const selfinstall = require('./selfinstall');

const ARGS = process.argv.slice(1);
const has = (flag) => ARGS.includes(flag);

const PORT = Number(process.env.SCANNER_PORT || 8767);
const HOST = '127.0.0.1';
const TOKEN = process.env.SCANNER_TOKEN || '';
const ALLOWED = (process.env.SCANNER_ORIGINS || [
  'http://localhost:8000',
  'http://localhost:8765',
  'https://admin-communications-merge-preview.onrender.com',
].join(',')).split(',').map((s) => s.trim()).filter(Boolean);

/* محرك المسح: NAPS2 Console خلف مُهايئ واحد، يمكن استبداله بمحرك آخر بنفس الدوال. */
const NAPS2 = process.env.NAPS2_CONSOLE || path.join(
  process.resourcesPath || path.join(__dirname, 'engine'), 'engine', 'naps2.console.exe');

let tray = null;
let server = null;
const state = { busy: false, last_at: null, last_bytes: 0, last_device: null };

function listDevices() {
  return new Promise((resolve, reject) => {
    execFile(NAPS2, ['--listdevices'], { timeout: 20000 }, (err, stdout) => {
      if (err) return reject(err);
      const devices = String(stdout).split(/\r?\n/).map((l) => l.trim()).filter(Boolean)
        .map((name) => ({ id: name, name, feeder: /adf|feeder|مغذي|رزمة/i.test(name) }));
      resolve(devices);
    });
  });
}

function scanOnce({ device, source, format }) {
  const outDir = fs.mkdtempSync(path.join(os.tmpdir(), 'scan-'));
  const fmt = format === 'images' ? 'png' : 'pdf';
  const out = path.join(outDir, fmt === 'pdf' ? 'scan.pdf' : 'scan.png');
  const args = ['--output', out, '--force', '--noprofile', '--source', source === 'adf' ? 'feeder' : 'glass'];
  if (device) args.push('--device', device);
  if (fmt === 'png') args.push('--format', 'png');
  return new Promise((resolve, reject) => {
    execFile(NAPS2, args, { timeout: 300000 }, (err) => {
      if (err) return reject(err);
      try {
        resolve({ data: fs.readFileSync(out), mime: fmt === 'pdf' ? 'application/pdf' : 'image/png' });
      } catch (e) {
        reject(e);
      }
    });
  });
}

function cors(req, res) {
  const origin = req.headers.origin || '';
  if (origin && ALLOWED.includes(origin)) {
    res.setHeader('Access-Control-Allow-Origin', origin);
    res.setHeader('Vary', 'Origin');
    res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
    res.setHeader('Access-Control-Allow-Headers', 'Content-Type, X-Scanner-Token');
    res.setHeader('Access-Control-Allow-Private-Network', 'true');
  }
}

function json(res, code, payload) {
  const body = Buffer.from(JSON.stringify(payload), 'utf8');
  res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8', 'Content-Length': body.length });
  res.end(body);
}

function startServer() {
  server = http.createServer((req, res) => {
    cors(req, res);
    if (req.method === 'OPTIONS') { res.writeHead(204); return res.end(); }
    if (TOKEN && req.headers['x-scanner-token'] !== TOKEN) return json(res, 401, { ok: false, error: 'token required' });
    const url = req.url.split('?')[0];
    if (req.method === 'GET' && (url === '/health' || url === '/devices' || url === '/status')) {
      listDevices().then((devices) => {
        if (url === '/devices') return json(res, 200, { ok: true, devices });
        if (url === '/status') {
          return json(res, 200, {
            ok: true, driver: 'naps2', busy: state.busy, devices,
            last_scan_at: state.last_at, last_scan_bytes: state.last_bytes, last_device: state.last_device,
          });
        }
        return json(res, 200, { ok: true, driver: 'naps2', devices });
      }).catch((e) => json(res, 200, { ok: false, driver: 'naps2', devices: [], error: String(e.message || e) }));
      return;
    }
    if (req.method === 'POST' && url === '/scan') {
      let body = '';
      req.on('data', (c) => { body += c; if (body.length > 1e6) req.destroy(); });
      req.on('end', async () => {
        let payload = {};
        try { payload = JSON.parse(body || '{}'); } catch (e) { /* نتجاهل */ }
        state.busy = true;
        try {
          const { data, mime } = await scanOnce({
            device: payload.device, source: payload.source, format: payload.format,
          });
          state.busy = false;
          state.last_at = new Date().toISOString();
          state.last_bytes = data.length;
          state.last_device = payload.device || null;
          res.writeHead(200, { 'Content-Type': mime, 'Content-Length': data.length });
          res.end(data);
        } catch (e) {
          state.busy = false;
          json(res, 500, { ok: false, error: String(e.message || e) });
        }
      });
      return;
    }
    json(res, 404, { ok: false, error: 'not found' });
  });
  server.listen(PORT, HOST);
  return server;
}

function makeTray() {
  try {
    tray = new Tray(nativeImage.createEmpty());
    tray.setToolTip('رفيق المسح المحلي — يعمل على المنفذ ' + PORT);
    tray.setContextMenu(Menu.buildFromTemplate([
      { label: 'يعمل على 127.0.0.1:' + PORT, enabled: false },
      { label: 'فتح مجلد التثبيت', click: () => { require('electron').shell.openPath(selfinstall.INSTALL_DIR); } },
      { type: 'separator' },
      { label: 'خروج', click: () => { try { server && server.close(); } catch (e) {} app.quit(); } },
    ]));
  } catch (e) {
    /* بلا أيقونة tray يبقى البرنامج يعمل؛ نافذة الخطأ تظهر فقط في التشغيل العادي */
    if (!has('--background') && !has('--install-silent')) {
      try { dialog.showErrorBox('رفيق المسح', 'لم يتم إنشاء أيقونة شريط المهام: ' + String(e.message || e)); } catch (err) {}
    }
  }
}

/* ---------------- التشغيل ---------------- */
if (has('--uninstall')) {
  const ok = selfinstall.uninstall();
  app.exit(ok ? 0 : 1);
} else if (has('--install-silent')) {
  const r = selfinstall.install({ version: app.getVersion(), noLaunch: false });
  app.exit(r.ok ? 0 : 1);
} else if (!app.requestSingleInstanceLock()) {
  app.exit(0);
} else {
  app.on('second-instance', () => { /* نسخة واحدة فقط؛ الثانية تنتهي */ });
  app.disableHardwareAcceleration && app.disableHardwareAcceleration();
  app.whenReady().then(() => {
    /* أول تشغيل من ملف خارج مجلد التثبيت: ثبّت نفسك ثم اشتغل من هناك */
    if (app.isPackaged && process.platform === 'win32' && !selfinstall.runningFromInstall()) {
      const r = selfinstall.install({ version: app.getVersion() });
      if (r.ok) {
        app.exit(0);
        return;
      }
      if (!has('--background')) {
        try { dialog.showErrorBox('رفيق المسح', 'تعذر التثبيت التلقائي: ' + (r.reason || r.action)); } catch (e) {}
      }
    }
    startServer();
    makeTray();
  });
  app.on('window-all-closed', () => { /* تطبيق بلا نوافذ: يبقى في الخلفية */ });
}
