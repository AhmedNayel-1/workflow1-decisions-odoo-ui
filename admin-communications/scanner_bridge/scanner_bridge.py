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
    POST /scan    -> {"device": "<id أو فراغ>", "format": "images|pdf"}
                     images (الافتراضي): صفحة واحدة => بايتات image/jpeg؛ عدة صفحات =>
                     {"ok":true,"count":N,"pages":[{"name","mime","b64"}]}
                     pdf: ملف PDF واحد => application/pdf
"""
import argparse
import io
import json
import os
import re
import sys
import tempfile
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

ALLOWED_ORIGINS = []
TOKEN = ""

# كل وصول إلى WIA (قراءة قائمة أو مسح) يمر من هذا القفل: تعريف HP لا يحتمل
# جلستين في وقت واحد، وكانت قراءة القائمة الدورية تلمس الجهاز أثناء المسح.
WIA_LOCK = threading.Lock()

# مسح واحد فقط في المرة، وبمهلة: لو التعريف علّق لا نترك المتصفح معلقاً.
SCAN_LOCK = threading.Lock()
SCAN_TIMEOUT = 240

# أكواد أخطاء WIA الرسمية (Microsoft: Error Codes (WIA)).
WIA_BUSY = 0x80210006
WIA_DEVICE_COMMUNICATION = 0x8021000A
WIA_PAPER_EMPTY = 0x80210003
WIA_PAPER_JAM = 0x80210002
WIA_OFFLINE = 0x80210005

WIA_HINTS = {
    WIA_DEVICE_COMMUNICATION: (
        "تعذر الاتصال بالاسكانر. شغّل الاسكانر، وافصل كابل USB ثم أعد توصيله، وأعد المحاولة. "
        "إن استمرت المشكلة: تأكد من ظهور الاسكانر في «الأجهزة والطابعات»، وثبّت برنامج HP المرفق بالجهاز."),
    WIA_BUSY: ("الاسكانر مشغول بعملية أخرى. أغلق أي برنامج يستخدم الاسكانر، وانتظر لحظة، ثم أعد المحاولة."),
    WIA_PAPER_EMPTY: ("لا يوجد ورق في الدرج (ADF). ضع الورق، أو اختر «زجاج» ثم أعد المحاولة."),
    WIA_PAPER_JAM: ("يوجد ورق محشور في الدرج. افتح الدرج وأزل الورق المحشور ثم أعد المحاولة."),
    WIA_OFFLINE: ("الاسكانر غير متصل. شغّله وتأكد من توصيل كابل USB بالجهاز وبالكمبيوتر."),
}
GENERIC_SCAN_HINT = (
    "شغّل الاسكانر وافصل كابل USB ثم أعد توصيله، وأغلق أي برنامج يستخدم الاسكانر، ثم أعد المحاولة.")


def wia_code(err):
    """رقم خطأ WIA من استثناء COM، أو None."""
    try:
        args = getattr(err, "args", None) or ()
        if args and isinstance(args[0], int):
            return args[0] & 0xFFFFFFFF
    except Exception:  # noqa: BLE001
        pass
    m = re.search(r"(-?\d{6,})", str(err))
    if m:
        try:
            return int(m.group(1)) & 0xFFFFFFFF
        except ValueError:
            return None
    return None


def wia_hint(err):
    """جملة عربية تقول للمستخدم ما يفعله مع هذا الخطأ بالضبط."""
    return WIA_HINTS.get(wia_code(err), GENERIC_SCAN_HINT)
# بصمة النسخة: تظهر في /health و/status حتى نعرف أي بناء هو الشغال فعلاً
# على جهاز المستخدم (النسخة القديمة كانت تردّ أيضاً على /health).
BUILD = "2026-12-09e"

# ما ينقص على جهاز ويندوز 7 نظيف، ومن أين يُنزَّل. تُعرض للمستخدم عند فشل
# تشغيل الخدمة أو فشل قراءة الاسكانر، بدل أن يفشل البرنامج بصمت.
VC_REDIST_URL = "https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist"
WIN7_SP1_URL = "https://www.catalog.update.microsoft.com/Search.aspx?q=KB976932"

RUNTIME_HELP = (
    "لو استمر الخطأ، ثبّت حزمة Microsoft Visual C++ 2015-2019 (تضم Universal CRT):\n"
    "https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist\n"
    "وعلى Windows 7 تأكد من تثبيت Service Pack 1 (KB976932):\n"
    "https://www.catalog.update.microsoft.com/Search.aspx?q=KB976932"
)


# ------------------------------- drivers -------------------------------
class DriverError(Exception):
    pass


def com_initialize():
    """تهيئة COM للخيط الحالي. ترجع كائن pythoncom أو None لو غير متاح (لينكس/ماك)."""
    try:
        import pythoncom  # من pywin32، ويندوز فقط
    except Exception:
        return None
    try:
        pythoncom.CoInitialize()
    except Exception:
        return None
    return pythoncom


def com_uninitialize(com):
    if com is None:
        return
    try:
        com.CoUninitialize()
    except Exception:
        pass


class BaseDriver(object):
    name = "base"

    def devices(self):
        return []

    def scan_pages(self, device_id=None, source="flatbed"):
        raise DriverError("not implemented")


class MockDriver(BaseDriver):
    """محرك تجريبي: ينتج صفحات صورة بلا اسكانر، لاختبار الصفحة والرفع."""
    name = "mock"

    def devices(self):
        return [{"id": "mock-adf", "name": "HP LaserJet MFP (mock, ADF)", "feeder": True},
                {"id": "mock-flat", "name": "HP ScanJet (mock, flatbed)", "feeder": False}]

    def _page(self, n):
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (1240, 1754), "white")
        d = ImageDraw.Draw(img)
        d.text((90, 90), "MOCK SCAN - PAGE %d" % n, fill="#333333")
        for i in range(26):
            d.rectangle([90, 150 + i * 55, 90 + (900 if i % 3 else 620), 150 + i * 55 + 14], fill="#d8dde5")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    def scan_pages(self, device_id=None, source="flatbed"):
        pages = 3 if (source == "adf") else 1
        return [self._page(i + 1) for i in range(pages)]


class WiaDriver(BaseDriver):
    """WIA على ويندوز: يكتشف أي اسكانر USB موصل تلقائياً (أي موديل).

    WIA كائن COM، وكل خيط في الخادم (ThreadingHTTPServer) خيط جديد لا يعرف
    شيئاً عن COM، فيرمي Dispatch الخطأ ‎-2147221008 CoInitialize has not been
    called. ولذلك كل عملية تلمس WIA تُهيَّأ لها COM في أولها وتُنظَّف في آخرها.
    """
    name = "wia"

    def _dm(self):
        try:
            import win32com.client  # noqa: pywin32, ويندوز فقط
        except Exception as e:  # pragma: no cover
            raise DriverError("pywin32 غير مثبت. شغّل: pip install pywin32 (%s)" % e)
        return win32com.client.Dispatch("WIA.DeviceManager")

    def devices(self):
        with WIA_LOCK:
            com = com_initialize()
            try:
                return self._devices()
            finally:
                com_uninitialize(com)

    def scan_pages(self, device_id=None, source="flatbed"):
        with WIA_LOCK:
            com = com_initialize()
            try:
                return self._scan_pages(device_id, source)
            finally:
                com_uninitialize(com)

    def _devices(self):
        out = []
        dm = self._dm()
        for info in dm.DeviceInfos:
            name = "Scanner"
            feeder = False
            try:
                props = {p.Name: p.Value for p in info.Properties}
                name = str(props.get("Name") or props.get("Description") or "Scanner")
            except Exception:
                pass
            try:  # 3086 = Document Handling Capabilities, bit 1 = feeder
                for p in info.Properties:
                    if str(p.Name) == "3086":
                        feeder = bool(int(p.Value) & 1)
            except Exception:
                pass
            out.append({"id": str(info.DeviceID), "name": name, "feeder": feeder})
        return out

    def _scan_pages(self, device_id, source):
        """جلسة WIA واحدة: تفتح الجهاز، تسحب الصفحات، وتفك كل شيء في كل الحالات."""
        dm = target = dev = item = image = None
        try:
            dm = self._dm()
            for info in dm.DeviceInfos:
                if device_id in (None, "") or str(info.DeviceID) == str(device_id):
                    target = info
                    break
            if target is None:
                raise DriverError("لم يتم العثور على الاسكانر المطلوب")
            dev = target.Connect()
            wia_format = "{B96B3CAF-0728-11D3-9D7B-0000F81EF32E}"  # PNG
            if dev.Items.Count < 1:
                raise DriverError("الاسكانر لا يعرض عنصر مسح")
            item = dev.Items[1]
            try:  # 3087 = Document Handling Select: 1 = feeder (ADF), 2 = flatbed
                for p in item.Properties:
                    if str(p.Name) == "3087":
                        p.Value = 1 if source == "adf" else 2
            except Exception:
                pass
            try:  # دقة 300 إن كانت مدعومة
                for p in item.Properties:
                    if str(p.Name) in ("6147", "6148"):
                        p.Value = 300
            except Exception:
                pass
            pages = []
            while True:
                try:
                    image = item.Transfer(wia_format)
                except Exception as e:  # noqa: BLE001
                    # خلص ورق الدرج بعد ما سحبنا صفحات: نسلّم اللي اتسحب بدل ما نرميه بخطأ.
                    if pages and wia_code(e) == WIA_PAPER_EMPTY:
                        break
                    raise
                tmp = os.path.join(tempfile.gettempdir(),
                                   "scan_%d_%d.png" % (int(time.time() * 1000), len(pages)))
                image.SaveFile(tmp)
                with open(tmp, "rb") as fh:
                    pages.append(fh.read())
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                image = None
                if source != "adf" or len(pages) >= 50:
                    break
                # في ADF نكرر حتى تفرغ الرزمة
            return pages
        finally:
            # إفلات مراجع COM قبل CoUninitialize: المرجع المعلّق يُبقي الجهاز
            # مفتوحاً، فيردّ تعريف HP «الجهاز مشغول» في المسح التالي.
            image = item = dev = target = dm = None


class EsclDriver(BaseDriver):
    """eSCL / AirScan لاسكانر شبكة، إن استُخدم لاحقاً. نفس واجهة /health و /scan."""
    name = "escl"

    def __init__(self, base_url):
        self.base = (base_url or "").rstrip("/")

    def devices(self):
        if not self.base:
            return []
        return [{"id": self.base, "name": "Network scanner (eSCL)"}]

    def scan_pages(self, device_id=None, source="flatbed"):
        import requests
        url = (device_id or self.base) + "/ScanJobs"
        r = requests.post(url, data=b'<?xml version="1.0"?><scan:ScanSettings xmlns:scan="http://schemas.hp.com/imaging/escl/2011/05/03"/>',
                          headers={"Content-Type": "text/xml"}, timeout=60)
        if r.status_code not in (200, 201):
            raise DriverError("eSCL رفض طلب المسح: %s" % r.status_code)
        page = requests.get(r.headers.get("Location", "") + "/NextDocument", timeout=60)
        return [page.content]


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

# ذاكرة قائمة الاسكانرات. قراءة WIA قد تأخذ ثواني (أول نداء COM بطيء، أو خدمة
# WIA لم تبدأ بعد)، وكانت القراءة تُجرى داخل الطلب نفسه فينتهي مهلة المتصفح
# (4 ثوانٍ في الصفحة) قبل أن نردّ، فتقول الصفحة «الخدمة غير متاحة» وهي شغالة.
_DEV = {"devices": None, "error": None, "at": 0.0, "pending": True}
_DEV_LOCK = threading.Lock()
_HELP_BOX = {"shown": False}


def help_box_async(reason):
    """نافذة المساعدة من خيط مستقل: لا تُعلّق أي طلب HTTP."""
    if _HELP_BOX["shown"]:
        return
    _HELP_BOX["shown"] = True
    threading.Thread(target=runtime_help_box, args=(reason,), daemon=True).start()


def refresh_devices():
    """اقرأ قائمة الاسكانرات وحدّث الذاكرة. تُنادى من خيط الخلفية لا من خيط طلب."""
    try:
        devs, err = DRIVER.devices(), None
    except Exception as e:  # noqa: BLE001 - أي فشل قراءة يُعرض للمستخدم
        traceback.print_exc()
        devs, err = None, str(e)
    with _DEV_LOCK:
        _DEV["devices"], _DEV["error"] = devs, err
        _DEV["at"], _DEV["pending"] = time.time(), False
    if err:
        help_box_async("تعذرت قراءة قائمة الاسكانرات:\n%s" % err)


_DEV_REFRESH = {"running": False}
_DEV_MAX_AGE = 30.0


def maybe_refresh_devices():
    """اقرأ قائمة الاسكانرات عند الحاجة فقط.

    قراءة دورية كل 20 ثانية كانت توقظ تعريف الاسكانر باستمرار، وقد تلمسه أثناء
    مسح. الآن: لا قراءة أثناء مسح، ولا قراءة إن كانت القائمة حديثة.
    """
    if STATE.get("busy"):
        return
    if not _DEV["pending"] and (time.time() - _DEV["at"]) <= _DEV_MAX_AGE:
        return
    if _DEV_REFRESH["running"]:
        return
    _DEV_REFRESH["running"] = True

    def run():
        try:
            refresh_devices()
        finally:
            _DEV_REFRESH["running"] = False

    threading.Thread(target=run, daemon=True).start()


_DIAG = {"at": 0.0, "data": None}


def wia_diagnostics():
    """لماذا لا يرى WIA اسكانراً: حالة خدمة WIA، عدد الأجهزة، وهل فيه تعريف TWAIN.

    كثير من ماكينات المكاتب شبكة أو تعريفها TWAIN فقط، فلا يظهر منها شيء في WIA،
    وكانت الصفحة تقول «الخدمة غير متاحة» بدل أن تقول ذلك.
    """
    st = dev_state()
    info = {"platform": sys.platform, "devices": st["devices"] or [],
            "wia_error": st["error"], "services": {}, "twain_sources": [],
            "twain_dll": False}
    if not sys.platform.startswith("win"):
        return info
    import subprocess
    for name in ("stisvc", "WiaRpc"):
        try:
            out = subprocess.run(["sc", "query", name], capture_output=True, text=True, timeout=8)
            state = None
            for line in (out.stdout or "").splitlines():
                if "STATE" in line.upper():
                    state = line.split(":", 1)[-1].strip()
            info["services"][name] = state or ((out.stdout or "").strip()[:120] or "rc=%d" % out.returncode)
        except Exception as e:  # noqa: BLE001
            info["services"][name] = "error: %s" % e
    try:
        import winreg
        names = []
        for path in (r"SOFTWARE\Twain\Data Sources", r"SOFTWARE\WOW6432Node\Twain\Data Sources"):
            try:
                key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path)
            except OSError:
                continue
            i = 0
            while True:
                try:
                    names.append(winreg.EnumKey(key, i))
                    i += 1
                except OSError:
                    break
        info["twain_sources"] = sorted(set(names))
    except Exception as e:  # noqa: BLE001
        info["twain_error"] = str(e)
    info["twain_dll"] = os.path.exists(os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "twain_32.dll"))
    return info


def diagnose_summary(info):
    """جملة واحدة بالعربي تقول السبب المحتمل ومالخطوة التالية."""
    devs = info.get("devices") or []
    if devs:
        return "ويندوز يرى %d اسكانر: %s." % (
            len(devs), "، ".join((d.get("name") or d.get("id") or "?") for d in devs))
    parts = []
    stisvc = str((info.get("services") or {}).get("stisvc") or "")
    if "RUNNING" in stisvc.upper():
        parts.append("خدمة Windows Image Acquisition تعمل، لكن لا يوجد اسكانر ظاهر لها.")
    elif stisvc:
        parts.append("خدمة Windows Image Acquisition (stisvc) حالتها: %s. افتح services.msc وشغّلها "
                     "واجعل بدء التشغيل تلقائي." % stisvc)
    tw = info.get("twain_sources") or []
    if tw:
        parts.append("يوجد تعريف TWAIN مثبَّت (%s) وWIA لا يراه، والأرجح أن الاسكانر على الشبكة أو أن تعريفه TWAIN فقط."
                     % "، ".join(tw[:5]))
    elif not info.get("twain_dll"):
        parts.append("لا يوجد WIA ولا TWAIN ظاهران، والأرجح أن تعريف الاسكانر نفسه غير مثبَّت على الجهاز.")
    parts.append("تأكد من أن الاسكانر موصول بكابل USB ومشغّل، وظاهر في «الأجهزة والطابعات».")
    return " ".join(parts)


def dev_state():
    with _DEV_LOCK:
        return dict(_DEV)


class Handler(BaseHTTPRequestHandler):
    server_version = "scanner_bridge/1.0"

    def log_message(self, fmt, *args):
        try:
            origin = self.headers.get("Origin") if getattr(self, "headers", None) else None
            took = ""
            if getattr(self, "_t0", None):
                took = "  (+%dms)" % int((time.time() - self._t0) * 1000)
            sys.stderr.write("%s - %s%s%s\n" % (time.strftime("%H:%M:%S"), fmt % args,
                                                 took, ("  [origin=%s]" % origin) if origin else ""))
        except Exception:
            pass  # نسخة exe بلا كونسول: لا stderr، والسجل في ملف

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
        self._t0 = time.time()
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        self._t0 = time.time()
        path = urlparse(self.path).path
        if not self._token_ok():
            return self._json(401, {"ok": False, "error": "token required"})
        if path in ("/status", "/status/"):
            payload = {"ok": True, "driver": DRIVER.name, "busy": STATE["busy"],
                       "last_scan_at": STATE["last_at"], "last_scan_bytes": STATE["last_bytes"],
                       "last_device": STATE["last_device"]}
            payload.update(self._dev_payload())
            return self._json(200, payload)
        if path == "/devices":
            payload = {"ok": True}
            payload.update(self._dev_payload())
            return self._json(200, payload)
        if path in ("/diagnose", "/diagnose/"):
            now = time.time()
            if not _DIAG["data"] or now - _DIAG["at"] > 30:
                data = wia_diagnostics()
                data["summary"] = diagnose_summary(data)
                _DIAG["data"], _DIAG["at"] = data, now
            payload = {"ok": True, "driver": DRIVER.name, "diagnose": _DIAG["data"]}
            payload.update(self._dev_payload())
            return self._json(200, payload)
        if path == "/health":
            # ok = الخدمة شغالة وردّت. ready = قراءة قائمة الاسكانرات نجحت مرة واحدة
            # على الأقل (من الذاكرة). pending = القراءة لم تنتهِ بعد، فالصفحة تنتظر
            # بدل أن تقول «غير متاحة».
            payload = {"ok": True, "driver": DRIVER.name}
            payload.update(self._dev_payload())
            return self._json(200, payload)
        return self._json(404, {"ok": False, "error": "not found"})

    def _dev_payload(self):
        maybe_refresh_devices()
        st = dev_state()
        payload = {"build": BUILD, "devices": st["devices"] or [],
                   "ready": st["devices"] is not None, "pending": st["pending"],
                   "formats": ["images", "pdf"], "default_format": "images"}
        if st["at"]:
            payload["age_s"] = round(time.time() - st["at"], 1)
        if st["error"]:
            payload["error"] = st["error"]
            payload["note"] = "الخدمة تعمل، لكن تعذرت قراءة قائمة الاسكانرات."
            payload["help"] = RUNTIME_HELP
        elif payload["ready"] and not payload["devices"]:
            payload["note"] = "الخدمة تعمل، لكن لا يوجد اسكانر موصول بالجهاز."
        return payload

    def _token_ok(self):
        if not TOKEN:
            return True
        return (self.headers.get("X-Scanner-Token") or "") == TOKEN

    def do_POST(self):
        self._t0 = time.time()
        path = urlparse(self.path).path
        if not self._token_ok():
            return self._json(401, {"ok": False, "error": "token required"})
        if path == "/shutdown":
            # إيقاف الخدمة من نفس الجهاز فقط (الخدمة لا تُفتح على الشبكة).
            self._json(200, {"ok": True, "stopping": True})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        if path != "/scan":
            return self._json(404, {"ok": False, "error": "not found"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            payload = {}
        device = payload.get("device") or None
        source = (payload.get("source") or "flatbed").lower()
        # الافتراضي: صورة لكل صفحة. PDF اختياري. الصفحة تعرض صورة مباشرة،
        # وملف PDF واحد لا يُعاين، وكان هو الافتراضي فيصل للمستخدم كشارة PDF.
        fmt = (payload.get("format") or "images").lower()
        # مسح واحد في المرة: نقرتان سريعتان كانتا تفتحان جلستين على نفس الجهاز،
        # فيردّ تعريف HP «An error occurred while communicating with the HP
        # imaging device» ويجمّد المؤشر لحظة.
        if not SCAN_LOCK.acquire(False):
            return self._json(409, {"ok": False, "busy": True,
                                    "error": "الاسكانر مشغول بمسح جارٍ بالفعل. انتظر حتى ينتهي ثم أعد المحاولة."})
        STATE["busy"] = True
        box = {}

        def work():
            try:
                box["pages"] = DRIVER.scan_pages(device, source)
            except Exception as exc:  # noqa: BLE001 - أي فشل مسح يُشرح للمستخدم
                box["error"] = exc
            finally:
                STATE["busy"] = False
                SCAN_LOCK.release()

        worker = threading.Thread(target=work, daemon=True)
        worker.start()
        worker.join(SCAN_TIMEOUT)
        if worker.is_alive():
            # تعريف الاسكانر لم يردّ: لا نترك المتصفح معلقاً بلا نهاية.
            return self._json(504, {
                "ok": False, "timeout": True,
                "error": "استغرق المسح وقتاً أطول من اللازم (%d ثانية) دون رد من الاسكانر." % SCAN_TIMEOUT,
                "hint": "افصل كابل USB ثم أعد توصيله، وشغّل الاسكانر، وأعد المحاولة."})
        if "error" in box:
            e = box["error"]
            traceback.print_exception(type(e), e, e.__traceback__)
            hint = wia_hint(e)
            help_box_async("المسح توقف:\n%s\n\n%s" % (e, hint))
            return self._json(500, {"ok": False, "error": str(e), "hint": hint, "help": RUNTIME_HELP})
        pages = box.get("pages") or []
        if not pages:
            return self._json(500, {"ok": False, "error": "لم يتم سحب أي صفحة",
                                    "hint": "تأكد من وجود ورق في الدرج أو ضع الورقة على الزجاج."})
        # المسح نجح: الجهاز موجود فعلاً، فلا داعي لقراءة قائمة جديدة الآن.
        with _DEV_LOCK:
            if _DEV["devices"]:
                _DEV["at"] = time.time()
        STATE["last_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        STATE["last_bytes"] = sum(len(x) for x in pages)
        STATE["last_device"] = device

        if fmt in ("pdf", "single-pdf"):
            from PIL import Image
            imgs = [Image.open(io.BytesIO(b)).convert("RGB") for b in pages]
            buf = io.BytesIO()
            imgs[0].save(buf, format="PDF", save_all=True, append_images=imgs[1:])
            data, ctype = buf.getvalue(), "application/pdf"
        else:  # صورة لكل صفحة (الافتراضي): JPEG، وPNG لو طُلبت صراحةً
            import base64
            from PIL import Image
            stamp = time.strftime("%Y%m%d_%H%M%S")
            ext, mime, pil_fmt = ("png", "image/png", "PNG") if fmt == "png" else ("jpg", "image/jpeg", "JPEG")
            encoded = []
            for b in pages:
                im = Image.open(io.BytesIO(b)).convert("RGB")
                out = io.BytesIO()
                if pil_fmt == "JPEG":
                    im.save(out, format="JPEG", quality=88, optimize=True)
                else:
                    im.save(out, format="PNG")
                encoded.append(out.getvalue())
            names = ["scan_%s_p%d.%s" % (stamp, i + 1, ext) for i in range(len(encoded))]
            STATE["last_bytes"] = sum(len(x) for x in encoded)
            if len(encoded) == 1:
                # صفحة واحدة: البايتات نفسها بنوع صورة صحيح، فيعرضها <img> أو blob مباشرة
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Disposition", 'inline; filename="%s"' % names[0])
                self.send_header("Content-Length", str(len(encoded[0])))
                self._cors()
                self.end_headers()
                self.wfile.write(encoded[0])
                return
            payload_out = {"ok": True, "format": "png" if ext == "png" else "images",
                           "mime": mime, "count": len(encoded),
                           "pages": [{"name": names[i], "mime": mime,
                                      "b64": base64.b64encode(encoded[i]).decode("ascii")}
                                     for i in range(len(encoded))]}
            body = json.dumps(payload_out).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self._cors()
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self._cors()
        self.end_headers()
        self.wfile.write(data)


# ------------------------------- تشغيل -------------------------------
# نسخة exe (PyInstaller --onefile --noconsole): لا كونسول ولا stdout، فنكتب السجل
# في ملف ونكلّم المستخدم بنافذة رسالة.
FROZEN = bool(getattr(sys, "frozen", False))
LOG_PATH = None


def log_path():
    global LOG_PATH
    if LOG_PATH is None:
        base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
        folder = os.path.join(base, "ScannerBridge")
        try:
            os.makedirs(folder, exist_ok=True)
        except Exception:
            folder = tempfile.gettempdir()
        LOG_PATH = os.path.join(folder, "scanner_bridge.log")
    return LOG_PATH


class _NullWriter(object):
    """بديل لـ sys.stdout حين يتعذر فتح ملف السجل: print لا يرمي استثناء."""

    def write(self, *_a):
        return 0

    def flush(self):
        return None


def open_log():
    """في نسخة exe بلا كونسول يكون sys.stdout/sys.stderr = None، وأي print يرمي استثناء."""
    if not FROZEN:
        return None
    try:
        f = open(log_path(), "a", encoding="utf-8", buffering=1)
    except Exception:
        sys.stdout = _NullWriter()
        sys.stderr = _NullWriter()
        return None
    sys.stdout = f
    sys.stderr = f
    return f


def say(text, title="برنامج الاسكانر"):
    """رسالة للمستخدم: نافذة منبثقة في نسخة exe، وسطر في الطرفية في نسخة بايثون."""
    if FROZEN and sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, str(text), str(title), 0x40)  # MB_ICONINFORMATION
            return
        except Exception:
            pass
    try:
        print(text)
    except Exception:
        pass


def ask_yes_no(text, title="برنامج الاسكانر"):
    if FROZEN and sys.platform.startswith("win"):
        try:
            import ctypes
            # MB_YESNO | MB_ICONQUESTION، والقيمة 6 = IDYES
            return ctypes.windll.user32.MessageBoxW(None, str(text), str(title), 0x04 | 0x20) == 6
        except Exception:
            return False
    return False


def open_url(url):
    """افتح رابطاً في المتصفح الافتراضي من نافذة الرسالة نفسها."""
    try:
        import webbrowser
        webbrowser.open(url)
    except Exception:
        pass


_HELP_SHOWN = False


def runtime_help_box(reason):
    """نافذة رسالة مرة واحدة: ما فشل، وروابط المكوّنات الناقصة تُفتح منها.

    تُعرض فقط في نسخة exe على ويندوز (لا كونسول)، ومرة واحدة في كل تشغيل
    حتى لا تتكدس النوافذ مع كل طلب.
    """
    global _HELP_SHOWN
    if _HELP_SHOWN or not FROZEN or not sys.platform.startswith("win"):
        return
    _HELP_SHOWN = True
    text = ("%s\n\n"
            "لو السبب مكوّنات Windows ناقصة:\n"
            "1) حزمة Microsoft Visual C++ 2015-2019 (تضم Universal CRT)\n"
            "   %s\n"
            "2) وعلى ويندوز 7: Service Pack 1 (KB976932)\n"
            "   %s\n\n"
            "هل تريد فتح صفحة تحميل حزمة VC++ الآن؟" % (reason, VC_REDIST_URL, WIN7_SP1_URL))
    if ask_yes_no(text, "برنامج الاسكانر - مكوّنات ناقصة"):
        open_url(VC_REDIST_URL)


def wait_port_free(host, port, seconds=8.0):
    """انتظر حتى يتحرر المنفذ بعد إيقاف نسخة قديمة (الخادم يحتاج لحظة ليخرج)."""
    end = time.time() + seconds
    while time.time() < end:
        if not running_instance(host, port, timeout=0.6):
            return True
        time.sleep(0.4)
    return not running_instance(host, port, timeout=0.6)


def running_instance(host, port, timeout=1.5):
    """يرجع /health لو كانت هناك نسخة تعمل بالفعل على المنفذ، وإلا None."""
    import urllib.request
    try:
        with urllib.request.urlopen("http://%s:%d/health" % (host, port), timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def stop_running_instance(host, port):
    import urllib.request
    req = urllib.request.Request("http://%s:%d/shutdown" % (host, port), data=b"{}",
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def main():
    global DRIVER, TOKEN
    open_log()  # قبل أي print: نسخة exe بلا كونسول
    print("%s بدء التشغيل build=%s: argv=%r platform=%s frozen=%s python=%s"
          % (time.strftime("%Y-%m-%dT%H:%M:%S"), BUILD, sys.argv[1:], sys.platform, FROZEN,
             sys.version.replace("\n", " ")))
    ap = argparse.ArgumentParser(description="خدمة مسح محلية للقرارات")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8767)
    ap.add_argument("--driver", default="auto", choices=["auto", "wia", "escl", "mock"])
    ap.add_argument("--escl-url", default=os.environ.get("SCANNER_ESCL_URL", ""))
    ap.add_argument("--allow-origin", action="append", default=[],
                    help="أصل مسموح للمتصفح (يتكرر). افتراضياً: أصل التطبيق المحلي والمعاينة.")
    ap.add_argument("--token", default=os.environ.get("SCANNER_TOKEN", ""),
                    help="رمز مشترك مطلوب في الترويسة X-Scanner-Token (إلزامي لو الخدمة ليست على 127.0.0.1)")
    ap.add_argument("--list", action="store_true", help="اعرض الاسكانرات ثم اخرج")
    ap.add_argument("--stop", action="store_true", help="أوقف نسخة تعمل بالفعل على نفس المنفذ")
    a = ap.parse_args()

    # فحص البيئة قبل فتح المنفذ: على ويندوز 7 نظيف تكون حزمة VC++ (Universal CRT)
    # ناقصة، فيفشل WIA بصمت. نقول للمستخدم ما ينقص وأين يُنزَّل.
    if sys.platform.startswith("win"):
        try:
            import pythoncom  # noqa: F401  (pywin32)
            import win32com.client  # noqa: F401
        except Exception as e:
            say("تعذر تشغيل خدمة المسح لأن مكوّنات Windows المطلوبة غير مثبتة:\n%s\n\n%s"
                % (e, RUNTIME_HELP), "برنامج الاسكانر - مكوّنات ناقصة")
            runtime_help_box("تعذر تشغيل خدمة المسح لأن مكوّنات Windows المطلوبة غير مثبتة:\n%s" % e)
            return 1

    if a.stop:
        if stop_running_instance(a.host, a.port):
            say("تم إيقاف خدمة المسح.")
            return 0
        say("لا توجد خدمة مسح تعمل على المنفذ %d." % a.port)
        return 1

    defaults = ["http://localhost:8000", "http://localhost:8765",
                "https://admin-communications-merge-preview.onrender.com"]
    ALLOWED_ORIGINS.extend(a.allow_origin or defaults)

    TOKEN = a.token or ""
    if a.host not in ("127.0.0.1", "localhost", "::1") and not TOKEN:
        sys.exit("مرفوض: الخدمة على %s بلا --token. إذا كان الاسكانر على جهاز آخر فيلزم رمز مشترك." % a.host)

    DRIVER = make_driver(a.driver, a.escl_url)
    if a.list:
        try:
            rows = ["%s\t%s" % (d["id"], d["name"]) for d in DRIVER.devices()]
        except Exception as e:
            rows = ["خطأ: %s" % e]
        say("الاسكانرات الموجودة:\n\n" + ("\n".join(rows) if rows else "لا يوجد اسكانر موصول."))
        return 0

    # نسخة تعمل بالفعل (غالباً نسخة قديمة من الملف): نوقفها ونشغّل هذه بدلاً منها.
    # سبب التغيير: النقر المزدوج على نسخة جديدة كان يسأل «هل توقف القديمة؟»، ولو
    # اختار المستخدم «لا» يخرج البرنامج بلا أي أثر، فيبدو كأن الملف لا يعمل.
    existing = running_instance(a.host, a.port)
    if existing:
        print("نسخة أخرى تعمل على المنفذ %d — جارٍ إيقافها" % a.port)
        stop_running_instance(a.host, a.port)
        if not wait_port_free(a.host, a.port):
            say("توجد نسخة أخرى من برنامج الاسكانر تعمل على المنفذ %d ولا تتوقف.\n\n"
                "أغلقها من إدارة المهام (scanner_app.exe) ثم شغّل هذا الملف مرة أخرى."
                % a.port, "برنامج الاسكانر")
            return 1

    try:
        srv = ThreadingHTTPServer((a.host, a.port), Handler)
    except OSError as e:
        say("تعذر فتح المنفذ %d: %s" % (a.port, e))
        return 1

    # اقرأ قائمة الاسكانرات في الخلفية قبل أول طلب: أول نداء WIA قد يأخذ ثواني
    # (بدء خدمة WIA، COM بارد)، فلا نضعه داخل طلب المتصفح.
    threading.Thread(target=refresh_devices, daemon=True).start()

    print("%s scanner_bridge يعمل على http://%s:%d  (driver=%s)"
          % (time.strftime("%Y-%m-%dT%H:%M:%S"), a.host, a.port, DRIVER.name))
    print("%s السجل: %s" % (time.strftime("%Y-%m-%dT%H:%M:%S"), log_path()))
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    # نسخة exe بلا كونسول: نافذة واحدة تؤكد أنه بدأ فعلاً وتقول الخطوة التالية.
    say("خدمة الاسكانر تعمل الآن على http://%s:%d\n\n"
        "ارجع لصفحة القرارات واضغط «سحب من الاسكانر».\n\n"
        "لو الصفحة قالت إن الخدمة غير متاحة: افتح هذا الرابط في المتصفح\n"
        "http://%s:%d/health\n"
        "إن ظهرت كلمة devices فالخدمة تعمل والمشكلة في الصفحة نفسها.\n"
        "وإن لم يظهر أي اسكانر، افتح http://%s:%d/diagnose لمعرفة السبب.\n\n"
        "السجل: %s\n"
        "للإيقاف: نقر مزدوج على نفس الملف واختيار «نعم»."
        % (a.host, a.port, a.host, a.port, a.host, a.port, log_path()),
        "برنامج الاسكانر")
    try:
        while thread.is_alive():
            thread.join(0.5)
    except KeyboardInterrupt:
        pass
    srv.shutdown()
    print("%s توقفت خدمة المسح." % time.strftime("%Y-%m-%dT%H:%M:%S"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
