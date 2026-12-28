'use strict';

const fs = require('fs');
const path = require('path');
const { app } = require('electron');

// العنوان الافتراضي المقترح عند أول تشغيل (يمكن تغييره من شاشة الإعدادات)
const DEFAULT_SERVER_URL = 'http://192.168.1.10:8000';

function configFile() {
  return path.join(app.getPath('userData'), 'config.json');
}

/**
 * يتحقق من عنوان السيرفر ويعيده بصيغة موحّدة، أو null لو العنوان غير صالح.
 * - يضيف http:// لو المستخدم كتب العنوان بدون بروتوكول
 * - يحذف الشرطة المائلة الأخيرة
 */
function normalizeUrl(raw) {
  if (typeof raw !== 'string') return null;
  let value = raw.trim();
  if (!value) return null;
  if (!/^[a-zA-Z][a-zA-Z0-9+.-]*:\/\//.test(value)) {
    value = 'http://' + value;
  }
  let parsed;
  try {
    parsed = new URL(value);
  } catch (err) {
    return null;
  }
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return null;
  if (!parsed.hostname) return null;
  if (parsed.pathname === '/') parsed.pathname = '';
  const href = parsed.toString();
  return href.endsWith('/') ? href.slice(0, -1) : href;
}

/**
 * يقرأ الإعدادات المحفوظة. لو لا يوجد ملف إعدادات، يعيد الافتراضي مع hasSaved=false
 * حتى يعرف البرنامج أنه أول تشغيل ويعرض شاشة الإعدادات.
 */
function read() {
  try {
    const raw = fs.readFileSync(configFile(), 'utf8');
    const data = JSON.parse(raw);
    const url = normalizeUrl(data && data.serverUrl);
    if (url) return { serverUrl: url, hasSaved: true };
  } catch (err) {
    // لا يوجد ملف إعدادات بعد — أول تشغيل
  }
  return { serverUrl: DEFAULT_SERVER_URL, hasSaved: false };
}

/** يحفظ العنوان بشكل آمن (كتابة ملف مؤقت ثم استبدال) */
function save(rawUrl) {
  const url = normalizeUrl(rawUrl);
  if (!url) return { ok: false, error: 'العنوان غير صالح. اكتب عنوانًا مثل http://192.168.1.10:8000' };
  const file = configFile();
  const tmp = file + '.tmp';
  try {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(tmp, JSON.stringify({ serverUrl: url }, null, 2), 'utf8');
    fs.renameSync(tmp, file);
    return { ok: true, serverUrl: url };
  } catch (err) {
    return { ok: false, error: 'تعذّر حفظ الإعدادات على هذا الجهاز: ' + err.message };
  }
}

module.exports = { DEFAULT_SERVER_URL, normalizeUrl, read, save, configFile };
