from django.core.management import call_command
from django.db import connection
from django.test import Client, TestCase

from accounts.models import User


class ArchiveNewButton(TestCase):
    @classmethod
    def setUpClass(cls):
        with connection.constraint_checks_disabled():
            call_command("create_unmanaged_tables", verbosity=0)
        super().setUpClass()

    @classmethod
    def setUpTestData(cls):
        User.objects.create_user(username="adm", password="pw", is_superuser=True, is_staff=True)

    def page(self, url):
        c = Client(HTTP_HOST="localhost")
        c.force_login(User.objects.get(username="adm"))
        return c.get(url).content.decode()

    def test_new_button_in_archive_opens_decision_form(self):
        html = self.page("/archive/all_orders")
        self.assertIn('href="/archive/order/1"', html)
        self.assertNotIn('data-compose="document"', html.split("ox-cp-end", 1)[1].split("</div>", 1)[0])

    def test_decision_type_search_is_present_in_form(self):
        html = self.page("/archive/order/1")
        self.assertIn("ss-in", html)
        self.assertIn('select[name="kind"]', html)

    def test_archive_menus_close_each_other(self):
        html = self.page("/archive/all_orders")
        self.assertIn("window.__ddClose", html)
        self.assertIn("details.ar-dd", html)

    def test_archive_search_stays_in_archive(self):
        c = Client(HTTP_HOST="localhost")
        c.force_login(User.objects.get(username="adm"))
        for url in ("/archive/ordersearch/", "/archive/datafilter", "/archive/empfilter", "/archive/lookups_search/"):
            r = c.get(url)
            self.assertEqual(r.status_code, 302, url)
            self.assertTrue(r["Location"].startswith("/archive/search/"), (url, r["Location"]))
        r = c.get("/archive/search/?scope=decisions")
        html = r.content.decode()
        self.assertEqual(r.status_code, 200)
        self.assertIn("أرشيف القرارات", html)           # قائمة الأرشيف
        self.assertNotIn("scope=subjects", html)        # لا توجد تبويبات المعاملات
        # نطاق غير مسموح داخل الأرشيف يعود إلى القرارات
        self.assertEqual(c.get("/archive/search/?scope=subjects").context["scope"], "decisions")
        # البحث العام خارج الأرشيف يبقى كما هو
        self.assertEqual(c.get("/search/?scope=subjects").context["scope"], "subjects")
