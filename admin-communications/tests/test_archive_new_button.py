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
        self.assertNotIn('class="chips"', html)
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

    def test_decisions_and_employees_pages_are_separate(self):
        c = Client(HTTP_HOST="localhost")
        c.force_login(User.objects.get(username="adm"))
        d = c.get("/archive/search/?scope=decisions&q=1").content.decode()
        e = c.get("/archive/search/?scope=employees").content.decode()
        self.assertIn("<h2>بحث في القرارات</h2>", d)
        self.assertNotIn("الموظفون</a>", d)
        self.assertIn("<h2>قرارات الموظفين</h2>", e)
        self.assertIn('placeholder="اسم الموظف أو رقمه"', e)
        self.assertNotIn("القرارات</a>", e.split('id="us-form"', 1)[1].split("</form>", 1)[0])
        self.assertIn('name="scope" value="employees"', e)
        # قرارات موظف: عنوان خاص وبلا نموذج بحث وفيه رابط الرجوع
        r = c.get("/archive/search/?scope=employees&emp=5")
        h = r.content.decode()
        self.assertIn("قرارات الموظف:", h)
        self.assertIn("بحث عن موظف آخر", h)
        self.assertNotIn('id="us-form"', h)
        self.assertEqual(r.context["scope"], "decisions")
        # القديم: قرارات الموظفين تفتح تبويب الموظفين
        self.assertIn("scope=employees", c.get("/archive/empfilter?emp_name=x")["Location"])
        self.assertNotIn("مرشحات متقدمة", e)

    def test_decision_results_have_full_columns_and_permissions(self):
        from docmanag.models import OrdersPost
        a = OrdersPost.objects.create(order_code=777001, order_note_1="ملاحظة اختبار", efect_tarkea=1, efect_alwat=0, created_by_id=99999)
        c = Client(HTTP_HOST="localhost")
        c.force_login(User.objects.get(username="adm"))
        h = c.get("/archive/search/?scope=decisions&q=777001").content.decode()
        for t in ("رقم القرار", "نوع القرار", "اعتبارا من", "المنفذ عليهم", "الملاحظات", "ترقيات", "تقارير", "علاوات", "إسقاط", "تفاصيل", "حذف", "تعديل"):
            self.assertIn(t, h)
        self.assertIn('title="ملاحظة اختبار"', h)
        self.assertEqual(h.count("pill ok nodot"), 1)
        self.assertIn("/archive/edit/%d" % a.id, h)
        self.assertIn("/archive/delet/%d" % a.id, h)
        # موظف عادي: تفاصيل فقط، بلا تعديل أو حذف
        u = User.objects.create_user(username="plain", password="pw")
        c2 = Client(HTTP_HOST="localhost")
        c2.force_login(u)
        h2 = c2.get("/archive/search/?scope=decisions&q=777001").content.decode()
        if "777001" in h2:
            self.assertNotIn("/archive/edit/%d" % a.id, h2)
            self.assertNotIn("/archive/delet/%d" % a.id, h2)

    def test_employee_search_shows_decisions_directly_for_one_match(self):
        from docmanag.models import OrdersPost, OrderDetails, VSearch
        VSearch.objects.create(id=880001, empname="سامي اختبار (تجريبي)")
        VSearch.objects.create(id=880002, empname="سامي ثاني (تجريبي)")
        o = OrdersPost.objects.create(order_code=777002, order_note_1="x")
        OrderDetails.objects.create(id=o, emptid=880001, emp_name="سامي اختبار (تجريبي)", job_name="و")
        c = Client(HTTP_HOST="localhost")
        c.force_login(User.objects.get(username="adm"))
        r = c.get("/archive/search/?scope=employees&q=880001")
        h = r.content.decode()
        self.assertTrue(r.context["emp_auto"])
        self.assertEqual([x.id for x in r.context["rows"]], [o.id])
        self.assertIn("قرارات الموظف: سامي اختبار", h)
        self.assertIn('id="us-form"', h)            # نموذج البحث يبقى
        self.assertIn('value="880001"', h)
        # أكثر من موظف: قائمة الموظفين أولاً
        r = c.get("/archive/search/?scope=employees&q=سامي")
        self.assertFalse(r.context["emp_auto"])
        self.assertEqual(r.context["scope"], "employees")

    def test_digits_use_same_font_weight_rules(self):
        css = open("static/css/odoo-refined.css", encoding="utf-8").read()
        self.assertIn("font-synthesis:none", css)
        self.assertIn("tajawal-latin-400-normal.woff2", css)
        self.assertIn("odoo-refined.css?v=20", self.page("/archive/search/?scope=decisions&q=1"))

    def test_decisions_header_order_matches_old_table(self):
        import re
        c = Client(HTTP_HOST="localhost")
        c.force_login(User.objects.get(username="adm"))
        h = c.get("/archive/search/?scope=decisions&q=1").content.decode()
        heads = re.findall(r"<th[^>]*>(.*?)</th>", h.split("<thead>", 1)[1].split("</thead>", 1)[0])
        self.assertEqual(heads, ["رقم القرار", "نوع القرار", "تاريخ القرار", "اعتبارا من", "الملاحظات", "المنفذ عليهم",
                                 "ترقيات", "تقارير", "علاوات", "إسقاط", "تفاصيل", "حذف", "تعديل"])

    def test_list_view_has_side_panel_and_short_rows(self):
        from docmanag.models import OrdersPost, OrderDetails
        o = OrdersPost.objects.create(order_code=777003, order_note_1="ملاحظة طويلة " * 20)
        for k in range(3):
            OrderDetails.objects.create(id=o, emptid=870000 + k, emp_name="موظف %d (تجريبي)" % k, job_name="و")
        c = Client(HTTP_HOST="localhost")
        c.force_login(User.objects.get(username="adm"))
        h = c.get("/archive/search/?scope=decisions&q=777003").content.decode()
        self.assertIn('id="dl-pane"', h)                 # اللوحة الجانبية بدل النافذة
        self.assertNotIn("orderDetailsModal", h)
        self.assertIn('class="dl-emp">موظف 0 (تجريبي)</span> <span class="dl-more" dir="ltr">+2</span>', h)
        self.assertIn('<template class="dl-src">', h)    # بطاقات الموظفين والملاحظات كاملة في اللوحة
        self.assertEqual(h.split('class="dl-emp-t"', 1)[1].split("</table>", 1)[0].count("<tr><td>"), 3)  # جدول المنفذ عليهم
        self.assertIn("…", h.split('class="dl-note"', 1)[1].split("</td>", 1)[0])  # الملاحظة مقصوصة في الصف
        self.assertIn("ملاحظة طويلة " * 20, h.split('class="dl-notes"', 1)[1])      # كاملة في اللوحة
        self.assertIn("dl-arch", h)
        # صفحة قرارات الموظفين: لا جدول موظفين (القائمة المنسدلة فقط)، والجدول للقرارات
        e = c.get("/archive/search/?scope=employees").content.decode()
        self.assertNotIn('class="tbl"', e)
        self.assertNotIn("emp-row-tpl", e)
        self.assertIn("اختر موظفاً لعرض قراراته", e)
        self.assertIn("emp-dd.js", e)

    def test_employee_decisions_kind_chips_and_filter(self):
        """تصنيف قرارات الموظف حسب نوع القرار بالعدد، من قاعدة البيانات، مع فلترة بالنوع."""
        from docmanag.models import OrdersPost, OrderDetails, QararKinds
        k1 = QararKinds.objects.create(help_name="قرار ترقية (تجريبي)")
        k2 = QararKinds.objects.create(help_name="قرار جزاء (تجريبي)")
        emp = 871001
        for i, k in enumerate((k1, k1, k2)):
            o = OrdersPost.objects.create(order_code=778100 + i, id_help=k)
            OrderDetails.objects.create(id=o, emptid=emp, emp_name="موظف تصنيف (تجريبي)", job_name="و")
        c = Client(HTTP_HOST="localhost")
        c.force_login(User.objects.get(username="adm"))
        h = c.get("/archive/search/?scope=employees&emp=%d" % emp).content.decode()
        self.assertIn('class="dl-kinds"', h)
        self.assertIn("الكل", h)
        self.assertIn("قرار ترقية (تجريبي)", h)
        self.assertIn("قرار جزاء (تجريبي)", h)
        self.assertIn("kind_id=%d" % k1.id, h)                     # روابط الأنواع من قاعدة البيانات
        self.assertIn("3 نتيجة", h)                                # عدد قرارات الموظف
        # فلترة بنوع واحد
        h2 = c.get("/archive/search/?scope=employees&emp=%d&kind_id=%d" % (emp, k2.id)).content.decode()
        self.assertIn("1 نتيجة", h2)
        self.assertNotIn("778100", h2)                             # قرارات النوع الآخر غير معروضة
        self.assertIn("778102", h2)
        # النوع المختار معلَّم
        self.assertIn('aria-selected="true"', h2)

    def test_my_decisions_pages_have_kind_tabs(self):
        """شرائح نوع القرار في صفحات قراراتي الثلاث، والأعداد من فلتر الصفحة نفسه."""
        from docmanag.models import Alldataforuser
        import datetime
        u = User.objects.get(username="adm")
        # صفان في «كل قراراتي»: نوعان مختلفان، وواحد منهما غير مستلم
        Alldataforuser.objects.create(id=990001, user_re_id=u.id, order_code=880001, order_date=datetime.datetime(2026, 1, 2),
                                      help_name="نوع أ (تجريبي)", id_help=901, done=1)
        Alldataforuser.objects.create(id=990002, user_re_id=u.id, order_code=880002, order_date=datetime.datetime(2026, 1, 3),
                                      help_name="نوع ب (تجريبي)", id_help=902, done=None)
        c = Client(HTTP_HOST="localhost")
        c.force_login(u)
        h = c.get("/archive/all_orders_user").content.decode()
        self.assertIn('class="dl-kinds"', h)
        self.assertIn("نوع أ (تجريبي)", h)
        self.assertIn("نوع ب (تجريبي)", h)
        # الأعداد من هذه الصفحة فقط: كل نوع 1
        self.assertIn("نوع أ (تجريبي) (1)", h)
        # صفحة «لم تُستلم» ترى صفا واحدا فقط -> تبويب واحد
        h2 = c.get("/archive/qrarnotdone").content.decode()
        self.assertIn("نوع ب (تجريبي) (1)", h2)
        self.assertNotIn("نوع أ (تجريبي)", h2)
        # فلترة بنوع: صفحة «كل قراراتي» تعرض صف النوع المطلوب فقط
        h3 = c.get("/archive/all_orders_user?kind_id=902").content.decode()
        self.assertIn("880002", h3)
        self.assertNotIn("880001", h3)

    def test_my_decisions_pages_use_new_style_and_side_panel(self):
        """الصفحات الثلاث: نمط الجدول الجديد + لوحة التفاصيل الجانبية + بقاء الأعمدة والأزرار."""
        from docmanag.models import Alldataforuser
        import datetime
        u = User.objects.get(username="adm")
        Alldataforuser.objects.create(id=990011, user_re_id=u.id, order_code=881001, order_date=datetime.datetime(2026, 2, 2),
                                      help_name="نوع ج (تجريبي)", id_help=911, done=1)
        Alldataforuser.objects.create(id=990012, user_re_id=u.id, order_code=881002, order_date=datetime.datetime(2026, 2, 3),
                                      help_name="نوع د (تجريبي)", id_help=912, done=None)
        c = Client(HTTP_HOST="localhost")
        c.force_login(u)
        for url in ("/archive/all_orders_user", "/archive/qrarnotdone", "/archive/qrardone"):
            h = c.get(url).content.decode()
            self.assertIn('id="dl-pane"', h, url)                  # لوحة التفاصيل نفسها
            self.assertIn('class="dl-src"', h, url)                # ملخص الصف داخل اللوحة
            self.assertIn("data-dl-open", h, url)                  # زر تفاصيل يفتح اللوحة
            self.assertIn("dl-arch", h, url)                       # نمط الجدول الجديد
            self.assertIn("/archive/order/preview/", h, url)       # صورة القرار عبر نفس نقطة البحث
            self.assertIn("صفحة التفاصيل", h, url)                  # رابط الصفحة الكاملة داخل اللوحة
        # الأعمدة لم تتغير
        h = c.get("/archive/all_orders_user").content.decode()
        heads = h.split("<thead>", 1)[1].split("</thead>", 1)[0].count("<th")
        self.assertEqual(heads, 12)

    def test_search_inputs_disable_browser_autofill(self):
        c = Client(HTTP_HOST="localhost")
        c.force_login(User.objects.get(username="adm"))
        h = c.get("/archive/search/?scope=employees").content.decode()
        self.assertIn('autocomplete="new-password"', h)
        self.assertIn('autocapitalize="off"', h)
        self.assertIn("no-autofill.js", h)

    def test_panel_is_summary_with_table_and_scan(self):
        from docmanag.models import OrdersPost
        h = open("templates/core/unified_search.html", encoding="utf-8").read()
        self.assertIn("/archive/order/preview/", h)
        self.assertNotIn("/archive/order/details/", h)
        o = OrdersPost.objects.create(order_code=777004)
        c = Client(HTTP_HOST="localhost")
        c.force_login(User.objects.get(username="adm"))
        r = c.get("/archive/order/preview/%d/" % o.id)
        self.assertEqual(r.json()["kind"], "none")
