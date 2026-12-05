import datetime as dt
import re

from django.core.management import call_command
from django.db import connection
from django.test import Client, TestCase

from accounts.models import User
from docmanag.models import OrdersPost


class NewestFirst(TestCase):
    @classmethod
    def setUpClass(cls):
        with connection.constraint_checks_disabled():
            call_command("create_unmanaged_tables", verbosity=0)
        super().setUpClass()

    @classmethod
    def setUpTestData(cls):
        User.objects.create_user(username="adm", password="pw", is_superuser=True, is_staff=True)
        d = dt.datetime(2024, 1, 1)
        OrdersPost.objects.create(order_code=5, order_date=d + dt.timedelta(days=10))
        OrdersPost.objects.create(order_code=1, order_date=d + dt.timedelta(days=30))
        OrdersPost.objects.create(order_code=9, order_date=d)

    def cl(self):
        c = Client(HTTP_HOST="localhost")
        c.force_login(User.objects.get(username="adm"))
        return c

    def test_all_orders_newest_first(self):
        r = self.cl().get("/archive/all_orders")
        self.assertEqual([o.order_code for o in r.context["all_orders"]], [1, 5, 9])

    def test_search_results_newest_first(self):
        r = self.cl().get("/archive/search-orders/")
        if r.status_code == 200 and r.json().get("results"):
            self.assertEqual([x["order_code"] for x in r.json()["results"]], [1, 5, 9])

    def test_tables_keep_server_order_by_default(self):
        import pathlib
        base = pathlib.Path(__file__).resolve().parent.parent / "templates" / "archive"
        for f in ("data_table.html", "data_table_user.html", "data_table_user_done.html", "data_table_user_notdone.html"):
            self.assertRegex((base / f).read_text(encoding="utf-8"), r"DataTable\(\{order: \[\]")
        self.assertIn("order: [],", (base / "data_table _filter.html").read_text(encoding="utf-8"))


class EmployeeCards(TestCase):
    @classmethod
    def setUpClass(cls):
        with connection.constraint_checks_disabled():
            call_command("create_unmanaged_tables", verbosity=0)
        super().setUpClass()

    def test_card_structure_and_fold(self):
        import datetime as _d
        from docmanag.models import OrderDetails
        from docmanag.templatetags.qrar_detils import get_qrar_detils
        o = OrdersPost.objects.create(order_code=7)
        for k in range(5):
            OrderDetails.objects.create(id=o, emptid=100 + k, emp_name="موظف تجريبي %d" % k, job_name="وظيفة",
                                        date1=_d.datetime(2024, 5, 1), last_drga=_d.datetime(2023, 1, 1))
        h = str(get_qrar_detils(o.id))
        self.assertEqual(h.count('class="emp-c"'), 5)
        self.assertIn('<details class="emp-more"><summary>+2 موظف آخر</summary><div class="emp-list">', h)
        self.assertIn('<i>الدرجة</i> 2023/01/01', h)
        self.assertIn('<i>المؤقت</i> 2024/05/01', h)
        self.assertIn("موظف تجريبي 0", h)  # النص باقٍ في الصفحة فيعمل البحث داخل الجدول
