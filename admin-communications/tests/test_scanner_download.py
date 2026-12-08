# -*- coding: utf-8 -*-
"""رابط تحميل برنامج الاسكانر: يقدّم حزمة حقيقية لا صفحة خطأ HTML."""
import io
import os
import tempfile
import zipfile

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

User = get_user_model()


class ScannerDownloadTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="scanuser", password="pw")

    def login(self):
        self.client.login(username="scanuser", password="pw")

    def body(self, r):
        return b"".join(r.streaming_content) if getattr(r, "streaming", False) else r.content

    def test_anonymous_redirects_to_login(self):
        r = self.client.get(reverse("docmanag:scanner_app"))
        self.assertEqual(r.status_code, 302)
        self.assertIn("/accounts/login/", r["Location"])

    @override_settings(SCANNER_APP_PATH="")
    def test_serves_real_zip_package(self):
        """الرابط يعطي ZIP فعلياً يحتوي برنامج المسح، لا صفحة HTML."""
        self.login()
        r = self.client.get(reverse("docmanag:scanner_app"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/zip")
        self.assertIn("scanner_bridge.zip", r["Content-Disposition"])
        blob = self.body(r)
        self.assertTrue(blob.startswith(b"PK"), "الملف ليس ZIP")
        self.assertEqual(int(r["Content-Length"]), len(blob))
        names = zipfile.ZipFile(io.BytesIO(blob)).namelist()
        self.assertIn("scanner_bridge/scanner_bridge.py", names)
        self.assertIn("scanner_bridge/install_and_run.bat", names)
        self.assertIn("scanner_bridge/run.bat", names)
        self.assertIn("scanner_bridge/requirements-scanner.txt", names)
        self.assertFalse([n for n in names if "__pycache__" in n or n.endswith(".pyc")])

    @override_settings(SCANNER_APP_PATH="/tmp/does-not-exist/scanner_app.exe")
    def test_missing_exe_falls_back_to_package(self):
        self.login()
        r = self.client.get(reverse("docmanag:scanner_app"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/zip")

    @override_settings(SCANNER_APP_PATH="")
    def test_empty_exe_path_falls_back_to_package(self):
        self.login()
        r = self.client.get(reverse("docmanag:scanner_app"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/zip")

    def test_configured_exe_is_served_when_present(self):
        """لو وُضع exe مبني على السيرفر يُقدَّم هو بدل الحزمة، بنوع ثنائي واضح."""
        fd, path = tempfile.mkstemp(suffix=".exe")
        os.write(fd, b"MZ fake scanner exe")
        os.close(fd)
        try:
            with override_settings(SCANNER_APP_PATH=path):
                self.login()
                r = self.client.get(reverse("docmanag:scanner_app"))
                self.assertEqual(r.status_code, 200)
                self.assertEqual(r["Content-Type"], "application/octet-stream")
                self.assertIn("scanner_app.exe", r["Content-Disposition"])
                self.assertEqual(int(r["Content-Length"]), len(b"MZ fake scanner exe"))
                self.assertEqual(self.body(r), b"MZ fake scanner exe")
        finally:
            os.unlink(path)

    def test_exe_served_behind_login_only(self):
        """الملف التنفيذي لا يُسرّب لزائر غير مسجل."""
        fd, path = tempfile.mkstemp(suffix=".exe")
        os.write(fd, b"MZ fake scanner exe")
        os.close(fd)
        try:
            with override_settings(SCANNER_APP_PATH=path):
                r = self.client.get(reverse("docmanag:scanner_app"))
                self.assertEqual(r.status_code, 302)
                self.assertIn("/accounts/login/", r["Location"])
        finally:
            os.unlink(path)
