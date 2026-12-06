#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scanner_bridge — خدمة مسح صغيرة تعمل على جهاز المستخدم (Windows).

الصفحة في المتصفح تنادي هذه الخدمة على 127.0.0.1 ثم ترفع الناتج إلى Django
عبر مسار رفع المرفقات العادي. لا شيء يتصل بالاسكانر من جهة السيرفر.

التشغيل:
    python scanner_bridge.py                 # WIA على ويندوز، المنفذ 8767
    python scanner_bridge.py --list          # اعرض الاسكانرات الموصلة
    python scanner_bridge.py --driver mock    # للتجربة بلا اسكانر

نقاط النهاية:
    GET  /health  -> {"ok": true, "driver": "wia", "devices": [{"id","name"}]}
    POST /scan    -> {"device": "<id أو فراغ>", "format": "png|pdf"}  => بايتات الصفحة
"""
import argparse
import io
import json
import os
import sys
import tempfile
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

ALLOWED_ORIGINS = []


# ------------------------------- drivers -------------------------------
class DriverError(Exception):
    pass


class BaseDriver(object):
    name = "base"

    def devices(self):
        return []

    def scan(self, device_id=None, fmt="png"):
        raise DriverError("not implemented")


class MockDriver(BaseDriver):
    """محرك تجريبي: ينتج صفحة صورة بلا اسكانر، لاختبار الصفحة والرفع."""
    name = "mock"

    def devices(self):
        return [{"id": "mock-1", "name": "Scanner (mock)"}]

    def scan(self, device_id=None, fmt="png"):
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (1240, 1754), "white")
        d = ImageDraw.Draw(img)
        for i in range(28):
            d.rectangle([90, 120 + i * 55, 90 + (900 if i % 3 else 620), 120 + i * 55 + 14], fill="#d8dde5")
        d.rectangle([90, 1600, 700, 1640], fill="#c3cad4")
        buf = io.BytesIO()
        if fmt == "pdf":
            img.save(buf, format="PDF")
        else:
            img.save(buf, format="PNG")
        return buf.getvalue(), ("application/pdf" if fmt == "pdf" else "image/png")


class WiaDriver(BaseDriver):
    """WIA على ويندوز: يكتشف أي اسكانر USB موصل تلقائياً (أي موديل)."""
    name = "wia"

    def _dm(self):
        try:
            import win32com.client  # noqa: pywin32, ويندوز فقط
        except Exception as e:  # pragma: no cover
            raise DriverError("pywin32 غير مثبت. شغّل: pip install pywin32 (%s)" % e)
        return win32com.client.Dispatch("WIA.DeviceManager")

    def devices(self):
        out = []
        dm = self._dm()
        for info in dm.DeviceInfos:
            try:
                props = {p.Name: p.Value for p in info.Properties}
                out.append({"id": str(info.DeviceID),
                            "name": str(props.get("Name") or props.get("Description") or "Scanner")})
            except Exception:
                out.append({"id": str(info.DeviceID), "name": "Scanner"})
        return out

    def scan(self, device_id=None, fmt="png"):
        import win32com.client
        dm = self._dm()
        target = None
        for info in dm.DeviceInfos:
            if device_id in (None, "") or str(info.DeviceID) == str(device_id):
                target = info
                break
        if target is None:
            raise DriverError("لم يتم العثور على الاسكانر المطلوب")
        dev = target.Connect()
        wia_format = "{B96B3CAF-0728-11D3-9D7B-0000F81EF32E}"  # PNG
        item = dev.Items[1] if dev.Items.Count >= 1 else None
        if item is None:
            raise DriverError("الاسكانر لا يعرض عنصر مسح")
        try:  # دقة معقولة إن كانت مدعومة
            for p in item.Properties:
                if p.Name == "6147":  # Horizontal resolution
                    p.Value = 300
                if p.Name == "6148":  # Vertical resolution
                    p.Value = 300
        except Exception:
            pass
        image = item.Transfer(wia_format)
        tmp = os.path.join(tempfile.gettempdir(), "scan_%d.png" % int(time.time() * 1000))
        image.SaveFile(tmp)
        data = open(tmp, "rb").read()
        try:
            os.remove(tmp)
        except OSError:
            pass
        if fmt == "pdf":
            from PIL import Image
            img = Image.open(io.BytesIO(data)).convert("RGB")
            buf = io.BytesIO()
            img.save(buf, format="PDF")
            return buf.getvalue(), "application/pdf"
        return data, "image/png"


class EsclDriver(BaseDriver):
    """eSCL / AirScan لاسكانر شبكة، إن استُخدم لاحقاً. نفس واجهة /health و /scan."""
    name = "escl"

    def __init__(self, base_url):
        self.base = (base_url or "").rstrip("/")

    def devices(self):
        if not self.base:
            return []
        return [{"id": self.base, "name": "Network scanner (eSCL)"}]

    def scan(self, device_id=None, fmt="png"):
        import requests
        url = (device_id or self.base) + "/ScanJobs"
        r = requests.post(url, data=b'<?xml version="1.0"?><scan:ScanSettings xmlns:scan="http://schemas.hp.com/imaging/escl/2011/05/03"/>',
                          headers={"Content-Type": "text/xml"}, timeout=60)
        if r.status_code not in (200, 201):
            raise DriverError("eSCL رفض طلب المسح: %s" % r.status_code)
        page = requests.get(r.headers.get("Location", "") + "/NextDocument", timeout=60)
        return page.content, (page.headers.get("Content-Type") or "image/png")


def make_driver(kind, escl_url=None):
    kind = (kind or "auto").lower()
    if kind == "mock":
        return MockDriver()
    if kind == "escl":
        return EsclDriver(escl_url)
    if kind in ("auto", "wia"):
        if sys.platform.startswith("win"):
            return WiaDriver()
        if kind == "wia":
            raise DriverError("WIA يعمل على ويندوز فقط")
        return MockDriver()  # لينكس/ماك للتجربة
    raise DriverError("محرك غير معروف: %s" % kind)


# ------------------------------- HTTP -------------------------------
DRIVER = None
STATE = {"busy": False, "last_at": None, "last_bytes": 0, "last_device": None}


class Handler(BaseHTTPRequestHandler):
    server_version = "scanner_bridge/1.0"

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (time.strftime("%H:%M:%S"), fmt % args))

    def _cors(self):
        origin = self.headers.get("Origin", "")
        if origin and (not ALLOWED_ORIGINS or origin in ALLOWED_ORIGINS):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Private-Network", "true")

    def _json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/status", "/status/"):
            payload = {"ok": True, "driver": DRIVER.name, "busy": STATE["busy"],
                       "last_scan_at": STATE["last_at"], "last_scan_bytes": STATE["last_bytes"],
                       "last_device": STATE["last_device"]}
            try:
                payload["devices"] = DRIVER.devices()
            except Exception as e:
                payload["devices"] = []
                payload["error"] = str(e)
            return self._json(200, payload)
        if path == "/devices":
            try:
                return self._json(200, {"ok": True, "devices": DRIVER.devices()})
            except Exception as e:
                return self._json(200, {"ok": False, "devices": [], "error": str(e)})
        if path == "/health":
            try:
                devs = DRIVER.devices()
                return self._json(200, {"ok": True, "driver": DRIVER.name, "devices": devs})
            except Exception as e:
                return self._json(200, {"ok": False, "driver": DRIVER.name, "devices": [], "error": str(e)})
        return self._json(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        path = urlparse(self.path).path
        if path != "/scan":
            return self._json(404, {"ok": False, "error": "not found"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            payload = {}
        device = payload.get("device") or None
        fmt = (payload.get("format") or "png").lower()
        STATE["busy"] = True
        try:
            data, ctype = DRIVER.scan(device, fmt)
        except Exception as e:
            traceback.print_exc()
            STATE["busy"] = False
            return self._json(500, {"ok": False, "error": str(e)})
        STATE["busy"] = False
        STATE["last_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        STATE["last_bytes"] = len(data)
        STATE["last_device"] = device
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self._cors()
        self.end_headers()
        self.wfile.write(data)


def main():
    global DRIVER
    ap = argparse.ArgumentParser(description="خدمة مسح محلية للقرارات")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8767)
    ap.add_argument("--driver", default="auto", choices=["auto", "wia", "escl", "mock"])
    ap.add_argument("--escl-url", default=os.environ.get("SCANNER_ESCL_URL", ""))
    ap.add_argument("--allow-origin", action="append", default=[],
                    help="أصل مسموح للمتصفح (يتكرر). افتراضياً: أصل التطبيق المحلي والمعاينة.")
    ap.add_argument("--list", action="store_true", help="اعرض الاسكانرات ثم اخرج")
    a = ap.parse_args()

    defaults = ["http://localhost:8000", "http://localhost:8765",
                "https://admin-communications-merge-preview.onrender.com"]
    ALLOWED_ORIGINS.extend(a.allow_origin or defaults)

    DRIVER = make_driver(a.driver, a.escl_url)
    if a.list:
        for d in DRIVER.devices():
            print("%s\t%s" % (d["id"], d["name"]))
        return
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    print("scanner_bridge يعمل على http://%s:%d  (driver=%s)" % (a.host, a.port, DRIVER.name))
    print("اترك هذه النافذة مفتوحة أثناء العمل. للإيقاف: Ctrl+C")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
