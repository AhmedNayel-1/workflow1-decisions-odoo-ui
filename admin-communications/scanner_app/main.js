/* رفيق المسح المحلي — هيكل أولي (scaffold) لم يُشغَّل بعد على ويندوز.
 * الفكرة: تطبيق Electron في الخلفية + واجهة HTTP محلية بنفس عقد الصفحة،
 * والمحرك NAPS2 Console خلف مُهايئ قابل للاستبدال.
 */
const { app, Tray, Menu, nativeImage } = require('electron');
const http = require('http');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFile } = require('child_process');

const PORT = Number(process.env.SCANNER_PORT || 8767);
const HOST = '127.0.0.1';
const TOKEN = process.env.SCANNER_TOKEN || '';
const ALLOWED = (process.env.SCANNER_ORIGINS || [
  'http://localhost:8000',
  'http://localhost:8765',
  'https://admin-communications-merge-preview.onrender.com',
].join(',')).split(',').map(s => s.trim()).filter(Boolean);

const NAPS2 = process.env.NAPS2_CONSOLE || path.join(__dirname, 'engine', 'naps2.console.exe');

let tray = null;
const state = { busy: false, last_at: null, last_bytes: 0, last_device: null };

function listDevices() {
  return new Promise((resolve, reject) => {
    execFile(NAPS2, ['--listdevices'], { timeout: 20000 }, (err, stdout) => {
      if (err) return reject(err);
      const devices = String(stdout).split(/\r?\n/).map(l => l.trim()).filter(Boolean)
        .map((name, i) => ({ id: name, name, feeder: /adf|feeder/i.test(name) }));
      resolve(devices);
    });
  });
}

function scan({ device, source, format }) {
  const outDir = fs.mkdtempSync(path.join(os.tmpdir(), 'scan-'));
  const out = path.join(outDir, format === 'pdf' ? 'scan.pdf' : 'scan.png');
  const args = ['--output', out, '--force', '--noprofile'];
  if (device) args.push('--device', device);
  args.push('--source', source === 'adf' ? 'feeder' : 'glass');
  if (format !== 'pdf') args.push('--format', 'png');
  return new Promise((resolve, reject) => {
    execFile(NAPS2, args, { timeout: 180000 }, (err) => {
      if (err) return reject(err);
      try { resolve({ data: fs.readFileSync(out), mime: format === 'pdf' ? 'application/pdf' : 'image/png' }); }
      catch (e) { reject(e); }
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

const server = http.createServer((req, res) => {
  cors(req, res);
  if (req.method === 'OPTIONS') { res.writeHead(204); return res.end(); }
  if (TOKEN && req.headers['x-scanner-token'] !== TOKEN) return json(res, 401, { ok: false, error: 'token required' });
  const url = req.url.split('?')[0];
  if (req.method === 'GET' && (url === '/health' || url === '/devices' || url === '/status')) {
    listDevices().then(devices => {
      if (url === '/devices') return json(res, 200, { ok: true, devices });
      if (url === '/status') return json(res, 200, { ok: true, busy: state.busy, devices, last_scan_at: state.last_at, last_scan_bytes: state.last_bytes });
      return json(res, 200, { ok: true, driver: 'naps2', devices });
    }).catch(e => json(res, 200, { ok: false, driver: 'naps2', devices: [], error: String(e.message || e) }));
    return;
  }
  if (req.method === 'POST' && url === '/scan') {
    let body = '';
    req.on('data', c => { body += c; if (body.length > 1e6) req.destroy(); });
    req.on('end', async () => {
      let payload = {};
      try { payload = JSON.parse(body || '{}'); } catch (e) {}
      state.busy = true;
      try {
        const { data, mime } = await scan({ device: payload.device, source: payload.source, format: payload.format });
        state.busy = false; state.last_at = new Date().toISOString(); state.last_bytes = data.length; state.last_device = payload.device || null;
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

app.whenReady().then(() => {
  server.listen(PORT, HOST);
  tray = new Tray(nativeImage.createEmpty());
  tray.setToolTip('رفيق المسح المحلي — يعمل');
  tray.setContextMenu(Menu.buildFromTemplate([
    { label: 'يعمل على 127.0.0.1:' + PORT, enabled: false },
    { label: 'خروج', click: () => { server.close(); app.quit(); } },
  ]));
});
app.on('window-all-closed', () => {});
