import tempfile

from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.db import connection
from django.urls import reverse

from accounts.models import User
from core.models import ConfidentialityLevel
from docmanag.models import EmpReservers, OrdersPost, uploadfile

_MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=_MEDIA)
class ArchiveAttachmentAccess(TestCase):
    @classmethod
    def setUpClass(cls):
        # جداول الأرشيف غير المُدارة تُنشأ خارج المعاملة (SQLite لا يسمح بتعديل المخطط داخلها).
        with connection.constraint_checks_disabled():
            call_command("create_unmanaged_tables", verbosity=0)
        super().setUpClass()

    @classmethod
    def setUpTestData(cls):
        mk = lambda n, **k: User.objects.create_user(username=n, password="pw", **k)
        cls.creator, cls.receiver, cls.other = mk("creator"), mk("receiver"), mk("plain")
        cls.admin = mk("sysadmin", is_superuser=True, is_staff=True)
        secret, _ = ConfidentialityLevel.objects.get_or_create(code="T_SECRET", defaults={"name": "سري", "rank": 2})
        normal, _ = ConfidentialityLevel.objects.get_or_create(code="T_NORMAL", defaults={"name": "عادي", "rank": 1})
        cls.sec_order = OrdersPost.objects.create(order_code=1, confidentiality=secret, created_by_id=cls.creator.id)
        cls.pub_order = OrdersPost.objects.create(order_code=2, confidentiality=normal, created_by_id=cls.creator.id)
        EmpReservers.objects.create(id=cls.sec_order, user_re_id=cls.receiver.id)
        mkf = lambda o, n: uploadfile.objects.create(order=o, files=ContentFile(b"%PDF-1.4 test", name=n))
        cls.f_sec, cls.f_pub = mkf(cls.sec_order, "s.pdf"), mkf(cls.pub_order, "p.pdf")

    def get(self, user, f):
        if user:
            self.client.login(username=user.username, password="pw")
        return self.client.get(reverse("docmanag:archive_file", args=[f.id]))

    def test_logged_out_redirects_to_login(self):
        r = self.get(None, self.f_sec)
        self.assertEqual(r.status_code, 302)
        self.assertIn("/accounts/login/", r["Location"])

    def test_plain_user_cannot_open_secret_attachment(self):
        self.assertEqual(self.get(self.other, self.f_sec).status_code, 404)

    def test_creator_receiver_and_admin_can_open_secret_attachment(self):
        for u in (self.creator, self.receiver, self.admin):
            self.client.logout()
            r = self.get(u, self.f_sec)
            self.assertEqual(r.status_code, 200, u.username)
            self.assertEqual(b"".join(r.streaming_content), b"%PDF-1.4 test")

    def test_plain_user_can_open_normal_attachment(self):
        self.assertEqual(self.get(self.other, self.f_pub).status_code, 200)

    def test_media_is_not_served_publicly(self):
        for u in (self.f_sec.files.url, self.f_pub.files.url):
            self.assertEqual(self.client.get(u).status_code, 404)
        self.client.login(username="plain", password="pw")
        self.assertEqual(self.client.get(self.f_sec.files.url).status_code, 404)

    def test_hidden_attachment_only_for_creator_or_admin(self):
        self.f_pub.is_hidden = True
        self.f_pub.save()
        self.assertEqual(self.get(self.other, self.f_pub).status_code, 404)
        self.client.logout()
        self.assertEqual(self.get(self.creator, self.f_pub).status_code, 200)


@override_settings(MEDIA_ROOT=_MEDIA)
class ArchivePdfPreview(TestCase):
    """معاينة PDF في صفحة تفاصيل القرار: تُرسم بـpdf.js داخل الصفحة، لا بإطار يعرض مربعاً فارغاً."""

    @classmethod
    def setUpClass(cls):
        with connection.constraint_checks_disabled():
            call_command("create_unmanaged_tables", verbosity=0)
        super().setUpClass()

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(username="prev_admin", password="pw", is_superuser=True, is_staff=True)
        normal, _ = ConfidentialityLevel.objects.get_or_create(code="T_PREV", defaults={"name": "عادي", "rank": 1})
        cls.order = OrdersPost.objects.create(order_code=77, confidentiality=normal, created_by_id=cls.admin.id)
        cls.pdf = uploadfile.objects.create(order=cls.order, files=ContentFile(b"%PDF-1.4 test", name="scan_test.pdf"))
        cls.img = uploadfile.objects.create(order=cls.order, files=ContentFile(b"\x89PNG\r\n\x1a\n", name="scan_test.png"))

    def test_details_page_previews_pdf_with_pdfjs_not_iframe(self):
        self.client.login(username="prev_admin", password="pw")
        r = self.client.get(reverse("docmanag:get_qrar_detils", args=[self.order.id]))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        self.assertIn('data-pdf="/archive/file/%d/"' % self.pdf.id, html)
        self.assertIn("lite-thumbs.js", html)
        self.assertNotIn('/archive/file/%d/#page=1' % self.pdf.id, html)
        self.assertIn('src="/archive/file/%d/"' % self.img.id, html)
