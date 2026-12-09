# -*- coding: utf-8 -*-
"""عقد /health: خدمة تعمل لا تُعلن نفسها غائبة لأن قراءة الاسكانر فشلت.

الخطأ الذي دفع لهذا الاختبار: الخدمة كانت تعمل وتردّ، لكن قراءة WIA فشلت
بخطأ COM (CoInitialize has not been called) لأن كل طلب يعمل على خيط جديد،
فكان الرد {"ok": false} والصفحة تقول «الخدمة غير متاحة» وهي متاحة.
"""
import json
import os
import sys
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "scanner_bridge"))

import scanner_bridge as bridge  # noqa: E402


class OkDriver(bridge.BaseDriver):
    name = "stub-ok"

    def devices(self):
        return [{"id": "dev-1", "name": "HP ScanJet", "feeder": False}]


class EmptyDriver(bridge.BaseDriver):
    name = "stub-empty"

    def devices(self):
        return []


class BrokenDriver(bridge.BaseDriver):
    name = "stub-broken"

    def devices(self):
        raise bridge.DriverError(
            "(-2147221008, 'CoInitialize has not been called.', None, None)")


class HealthContractTests(unittest.TestCase):
    def serve(self, driver):
        bridge.DRIVER = driver
        bridge.refresh_devices()   # /health يقرأ من الذاكرة، فنملأها أولاً
        srv = ThreadingHTTPServer(("127.0.0.1", 0), bridge.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv

    def post(self, srv, path, body):
        port = srv.server_address[1]
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path),
                                     data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, r.headers.get("Content-Type"), r.read()

    def get(self, srv, path):
        port = srv.server_address[1]
        with urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, path), timeout=5) as r:
            return r.status, json.loads(r.read().decode("utf-8"))

    def test_health_ok_with_a_device(self):
        code, body = self.get(self.serve(OkDriver()), "/health")
        self.assertEqual(code, 200)
        self.assertTrue(body["ok"])
        self.assertTrue(body["ready"])
        self.assertEqual(len(body["devices"]), 1)
        self.assertNotIn("error", body)

    def test_health_running_with_no_scanner_attached(self):
        code, body = self.get(self.serve(EmptyDriver()), "/health")
        self.assertEqual(code, 200)
        self.assertTrue(body["ok"], "الخدمة شغالة، فلا يجوز أن تقول ok=false")
        self.assertTrue(body["ready"])
        self.assertEqual(body["devices"], [])
        self.assertIn("note", body)

    def test_health_scan_read_failure_is_not_service_absence(self):
        code, body = self.get(self.serve(BrokenDriver()), "/health")
        self.assertEqual(code, 200)
        self.assertTrue(body["ok"], "خدمة تردّ ليست غائبة")
        self.assertFalse(body["ready"])
        self.assertIn("CoInitialize", body["error"])

    def test_diagnose_explains_why_no_device(self):
        code, body = self.get(self.serve(EmptyDriver()), "/diagnose")
        self.assertEqual(code, 200)
        diag = body["diagnose"]
        self.assertIn("summary", diag)
        self.assertTrue(diag["summary"], "التشخيص لازم يقول سبباً ولو جملة واحدة")
        self.assertIn("devices", diag)
        self.assertIn("twain_sources", diag)

    def test_devices_endpoint_same_contract(self):
        code, body = self.get(self.serve(BrokenDriver()), "/devices")
        self.assertEqual(code, 200)
        self.assertTrue(body["ok"])
        self.assertFalse(body["ready"])
        self.assertIn("error", body)


class WiaHintTests(unittest.TestCase):
    """رسالة عربية مفهومة لكل خطأ WIA بدل نص الخطأ الإنجليزي وحده."""

    def test_device_communication_error_tells_him_to_reconnect(self):
        err = Exception(-2145320950, "An error occurred while communicating with the HP imaging device")
        self.assertEqual(bridge.wia_code(err), 0x8021000A)
        hint = bridge.wia_hint(err)
        self.assertIn("افصل كابل USB", hint)

    def test_busy_error_has_its_own_message(self):
        hint = bridge.wia_hint(Exception(0x80210006 - (1 << 32), "busy"))
        self.assertIn("مشغول", hint)

    def test_unknown_error_falls_back_to_generic_advice(self):
        hint = bridge.wia_hint(Exception("something else"))
        self.assertIn("افصل كابل USB", hint)


class ScanOutputTests(unittest.TestCase):
    """مخرج /scan: الافتراضي صورة JPEG لكل صفحة (تُعاين)، وPDF اختياري."""

    serve = HealthContractTests.serve
    post = HealthContractTests.post

    def test_default_is_one_jpeg_page(self):
        code, ctype, body = self.post(self.serve(bridge.MockDriver()), "/scan", {"source": "flatbed"})
        self.assertEqual(code, 200)
        self.assertEqual(ctype, "image/jpeg")
        self.assertTrue(body.startswith(b"\xff\xd8\xff"), "لازم JPEG حقيقي لا PNG بامتداد jpg")

    def test_pdf_still_selectable(self):
        code, ctype, body = self.post(self.serve(bridge.MockDriver()), "/scan", {"format": "pdf"})
        self.assertEqual(ctype, "application/pdf")
        self.assertTrue(body.startswith(b"%PDF"))

    def test_multi_page_names_and_mime_are_honest(self):
        code, ctype, body = self.post(self.serve(bridge.MockDriver()), "/scan", {"source": "adf"})
        d = json.loads(body.decode("utf-8"))
        self.assertEqual(d["count"], 3)
        for p in d["pages"]:
            self.assertTrue(p["name"].endswith(".jpg"), p["name"])
            self.assertEqual(p["mime"], "image/jpeg")


class SlowDriver(bridge.BaseDriver):
    """قراءة قائمة الاسكانرات بطيئة (أول نداء WIA بارد): الطلب يجب ألا ينتظرها."""
    name = "stub-slow"

    def devices(self):
        import time as _t
        _t.sleep(6)
        return [{"id": "slow", "name": "slow"}]


class FastHealthTests(unittest.TestCase):
    def test_health_answers_immediately_while_enumeration_is_pending(self):
        import time as _t
        bridge.DRIVER = SlowDriver()
        bridge._DEV.update({"devices": None, "error": None, "at": 0.0, "pending": True})
        srv = ThreadingHTTPServer(("127.0.0.1", 0), bridge.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        port = srv.server_address[1]
        t0 = _t.time()
        with urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=5) as r:
            body = json.loads(r.read().decode("utf-8"))
        elapsed = _t.time() - t0
        self.assertLess(elapsed, 1.0, "الطلب انتظر قراءة الاسكانرات بدل أن يرد فوراً")
        self.assertTrue(body["ok"])
        self.assertTrue(body["pending"])
        self.assertFalse(body["ready"])


if __name__ == "__main__":
    unittest.main()
