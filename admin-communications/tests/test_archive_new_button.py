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

    def test_decisions_search_is_empty_until_a_query_or_filter(self):
        from docmanag.models import OrdersPost
        OrdersPost.objects.create(order_code=4242, order_note_1="كلمة")
        c = Client(HTTP_HOST="localhost")
        c.force_login(User.objects.get(username="adm"))
        r = c.get("/archive/search/?scope=decisions")
        self.assertTrue(r.context["need_query"])
        self.assertEqual(len(r.context["rows"]), 0)
        self.assertIn("لا نعرض كل القرارات قبل البحث", r.content.decode())
        for qs in ("q=4242", "order_year=2024", "emp=1"):
            r = c.get("/archive/search/?scope=decisions&" + qs)
            self.assertFalse(r.context.get("need_query"), qs)
        self.assertEqual(len(c.get("/archive/search/?scope=decisions&q=4242").context["rows"]), 1)

    def test_archive_search_loads_archive_menu_css(self):
        c = Client(HTTP_HOST="localhost")
        c.force_login(User.objects.get(username="adm"))
        self.assertIn("archive-theme.css", c.get("/archive/search/?scope=employees").content.decode())
        self.assertIn("archive-theme.css", c.get("/archive/search/?scope=decisions&q=1").content.decode())
        self.assertNotIn("archive-theme.css", c.get("/search/?scope=subjects").content.decode())

    def test_archive_menu_has_two_search_entries(self):
        html = self.page("/archive/all_orders")
        self.assertIn('href="/archive/search/?scope=decisions">بحث في القرارات', html)
        self.assertIn('href="/archive/search/?scope=employees">قرارات الموظفين', html)
        self.assertNotIn("تصفية القرارات", html)
        c = Client(HTTP_HOST="localhost")
        c.force_login(User.objects.get(username="adm"))
        r = c.get("/archive/datafilter")  # الرابط القديم يعمل
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r["Location"].startswith("/archive/search/?scope=decisions"))

    def test_single_new_decision_entry_in_menu(self):
        html = self.page("/archive/all_orders")
        self.assertEqual(html.count("تسجيل قرار جديد"), 1)
