/* التثبيت الذاتي لرفيق المسح: نسخة واحدة لكل مستخدم، بلا مسؤول ولا UAC.
 *
 * الفكرة:
 *  - أول تشغيل لملف exe من أي مكان: يُنسخ المجلد إلى %LOCALAPPDATA%\ScannerCompanion،
 *    يُسجَّل التشغيل التلقائي للمستخدم في HKCU، ثم يُشغَّل النسخة المثبتة في الخلفية.
 *  - نسخة أحدث: تُوقف العملية القديمة، تُستبدل الملفات، وتُعاد في الخلفية.
 *  - --install-silent: نفس الخطوات بلا أي نافذة، للتوزيع على أجهزة المكتب.
 *
 * لم يُختبر على ويندوز بعد (انظر README).
 */
const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFileSync, spawn } = require('child_process');

const EXE_NAME = 'ScannerCompanion.exe';
const RUN_KEY = 'HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run';
const RUN_VALUE = 'ScannerCompanion';

function localAppData() {
  if (process.env.LOCALAPPDATA) return process.env.LOCALAPPDATA;
  return path.join(process.env.USERPROFILE || os.homedir(), 'AppData', 'Local');
}

const INSTALL_DIR = path.join(localAppData(), 'ScannerCompanion');

function appRoot() {
  return path.dirname(process.execPath);
}

function installedExe() {
  return path.join(INSTALL_DIR, EXE_NAME);
}

function runningFromInstall() {
  try {
    return path.resolve(appRoot()).toLowerCase() === path.resolve(INSTALL_DIR).toLowerCase();
  } catch (e) {
    return false;
  }
}

function readInstalledVersion() {
  try {
    return fs.readFileSync(path.join(INSTALL_DIR, 'version.txt'), 'utf8').trim();
  } catch (e) {
    return '';
  }
}

function copyTree(src, dst) {
  fs.mkdirSync(dst, { recursive: true });
  for (const entry of fs.readdirSync(src, { withFileTypes: true })) {
    const s = path.join(src, entry.name);
    const d = path.join(dst, entry.name);
    if (entry.isDirectory()) {
      copyTree(s, d);
    } else if (entry.isFile()) {
      try {
        fs.copyFileSync(s, d);
      } catch (e) {
        /* ملف مقفول أو بلا صلاحية: نكمل، والنسخة الجديدة تعوّضه في التحديث التالي */
      }
    }
  }
}

function stopRunning() {
  try {
    execFileSync('taskkill', ['/F', '/IM', EXE_NAME, '/T'], { stdio: 'ignore' });
    return true;
  } catch (e) {
    return false;
  }
}

function registerAutostart(exe) {
  try {
    execFileSync('reg', ['add', RUN_KEY, '/v', RUN_VALUE, '/t', 'REG_SZ', '/d', '"' + exe + '" --background', '/f'],
      { stdio: 'ignore' });
    return true;
  } catch (e) {
    return false;
  }
}

function removeAutostart() {
  try {
    execFileSync('reg', ['delete', RUN_KEY, '/v', RUN_VALUE, '/f'], { stdio: 'ignore' });
    return true;
  } catch (e) {
    return false;
  }
}

function launchInstalled() {
  const exe = installedExe();
  if (!fs.existsSync(exe)) return false;
  try {
    const child = spawn(exe, ['--background'], { detached: true, stdio: 'ignore' });
    child.unref();
    return true;
  } catch (e) {
    return false;
  }
}

/* ينفّذ التثبيت أو الترقية. يعيد {ok, action, dir, exe} */
function install(opts) {
  const o = opts || {};
  if (process.platform !== 'win32') {
    return { ok: false, action: 'unsupported', reason: 'windows only' };
  }
  const version = String(o.version || '0.0.0');
  const installed = readInstalledVersion();
  if (runningFromInstall()) {
    /* مثبت بالفعل: نضمن التشغيل التلقائي فقط */
    registerAutostart(installedExe());
    fs.writeFileSync(path.join(INSTALL_DIR, 'version.txt'), version, 'utf8');
    return { ok: true, action: 'already-installed', dir: INSTALL_DIR, exe: installedExe() };
  }
  const upgrading = !!installed && installed !== version;
  stopRunning();
  try {
    copyTree(appRoot(), INSTALL_DIR);
  } catch (e) {
    return { ok: false, action: 'copy-failed', reason: String(e.message || e) };
  }
  try {
    fs.writeFileSync(path.join(INSTALL_DIR, 'version.txt'), version, 'utf8');
  } catch (e) {
    /* غير قاتل */
  }
  registerAutostart(installedExe());
  if (!o.noLaunch) launchInstalled();
  return {
    ok: true,
    action: upgrading ? 'upgraded' : 'installed',
    from: installed || null,
    to: version,
    dir: INSTALL_DIR,
    exe: installedExe(),
  };
}

function uninstall() {
  stopRunning();
  removeAutostart();
  try {
    fs.rmSync(INSTALL_DIR, { recursive: true, force: true });
    return true;
  } catch (e) {
    return false;
  }
}

module.exports = {
  EXE_NAME,
  INSTALL_DIR,
  appRoot,
  installedExe,
  runningFromInstall,
  readInstalledVersion,
  install,
  uninstall,
  registerAutostart,
  removeAutostart,
  launchInstalled,
};
