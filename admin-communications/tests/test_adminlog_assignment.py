"""تكليف الإجراء التالي في السجل الإداري: المسؤول الحالي، تاريخ الاستحقاق، علامة التأخير، والتنبيه."""
import tempfile
from datetime import timedelta

from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from adminlog.models import ActionType, LogAction, LogRecord, State, SubjectClass
from notifications.models import Notification
from tests.docarchive_fixture import build


def _first_tx_id():
    """أول نوع معاملة حقيقي؛ يتعمل لو القاعدة فاضية (الاختبارات اللي ما بتزرعش البيانات)."""
    from core.models import TransactionType

    tx = TransactionType.objects.filter(is_active=True).exclude(code="ADMIN_LOG").first()
    if tx is None:
        tx = TransactionType.objects.create(code="TEST_TX", name="نوع تجريبي", is_active=True)
    return tx.id

_VAULT = tempfile.mkdtemp()


@override_settings(SECURE_STORAGE_ROOT=_VAULT)
class LogAssignment(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.u, cls.units = build()
        cls.yesterday = (timezone.localdate() - timedelta(days=3)).isoformat()
        cls.tomorrow = (timezone.localdate() + timedelta(days=3)).isoformat()

    def cl(self, r):
        c = Client()
        c.login(username=self.u[r].username, password="pw")
        return c

    def mk(self, title="موضوع التكليف"):
        c = self.cl("employee")
        c.post(reverse("adminlog:new"), {"title": title, "tx": _first_tx_id(),
                                         "start_date": "2026-12-01", "note": "تسجيل"})
        return LogRecord.objects.get(subject__title=title)

    def add(self, s, state=None, assignee=None, due=None, who="employee"):
        today = timezone.localdate()
        # الاستحقاق الماضي يحتاج تاريخ إجراء سابق أو مساوٍ (الشاشة بترفض الاستحقاق قبل الإجراء)
        action_day = due if (due and due < today.isoformat()) else today.isoformat()
        data = {"action_type": ActionType.objects.first().id,
                "state": (state or State.objects.get(name="تحت الإجراء")).id,
                "action_date": action_day, "note": "إجراء بمهمة تالية"}
        if assignee is not None:
            data["assigned_to"] = assignee.id
        if due is not None:
            data["due_date"] = due
        return self.cl(who).post(reverse("adminlog:action_add", args=[s.id]), data)

    def test_01_assign_next_step_sets_holder_and_overdue_mark(self):
        s = self.mk()
        r = self.add(s, assignee=self.u["colleague"], due=self.yesterday)
        self.assertEqual(r.status_code, 302)
        s.refresh_from_db()
        self.assertEqual(s.current_holder_id, self.u["colleague"].id)
        self.assertEqual(s.due_date.isoformat(), self.yesterday)
        self.assertTrue(s.is_overdue)

        html = self.cl("employee").get(reverse("adminlog:browse")).content.decode()
        self.assertIn("المسؤول الحالي", html)
        self.assertIn("data-holder=\"colleague\"", html)
        self.assertIn("data-overdue=\"1\"", html)
        self.assertIn("متأخر", html)

        detail = self.cl("employee").get(reverse("adminlog:detail", args=[s.id])).content.decode()
        self.assertIn("الإجراء التالي مسند إلى", detail)
        self.assertIn("تاريخ الاستحقاق", detail)
        self.assertIn("متأخر", detail)

    def test_02_clearing_assignment_clears_holder_and_due(self):
        s = self.mk()
        self.add(s, assignee=self.u["colleague"], due=self.yesterday)
        self.add(s)  # آخر إجراء بلا إسناد
        s.refresh_from_db()
        self.assertIsNone(s.current_holder_id)
        self.assertIsNone(s.due_date)
        self.assertFalse(s.is_overdue)
        html = self.cl("employee").get(reverse("adminlog:browse")).content.decode()
        self.assertIn("بدون إسناد", html)
        self.assertNotIn("data-overdue=\"1\"", html)

    def test_03_finished_state_is_not_overdue(self):
        s = self.mk()
        self.add(s, state=State.objects.get(name="تم"), assignee=self.u["colleague"], due=self.yesterday)
        s.refresh_from_db()
        self.assertTrue(s.is_finished)
        self.assertFalse(s.is_overdue)
        html = self.cl("employee").get(reverse("adminlog:browse")).content.decode()
        self.assertNotIn("data-overdue=\"1\"", html)

    def test_04_assignment_notifies_assigned_user(self):
        s = self.mk()
        self.add(s, assignee=self.u["colleague"], due=self.tomorrow)
        n = Notification.objects.filter(recipient=self.u["colleague"]).first()
        self.assertIsNotNone(n)
        self.assertEqual(n.link_url, reverse("adminlog:detail", args=[s.id]))
        self.assertEqual(n.category, Notification.Category.TASK)
        self.assertIn("تاريخ الاستحقاق", n.message)

    def test_05_editing_older_action_does_not_notify(self):
        s = self.mk()
        first = LogAction.objects.get(record=s)
        self.add(s, assignee=self.u["colleague"], due=self.tomorrow)
        Notification.objects.all().delete()
        self.cl("employee").post(reverse("adminlog:action_edit", args=[first.id]),
                                 {"action_type": ActionType.objects.first().id, "state": State.objects.first().id,
                                  "action_date": "2026-12-01", "note": "تعديل إجراء قديم",
                                  "assigned_to": self.u["section_head"].id, "due_date": self.yesterday})
        self.assertFalse(Notification.objects.exists())

    def test_06_bad_due_date_is_rejected(self):
        s = self.mk()
        r = self.add(s, assignee=self.u["colleague"], due="2026-13-01")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(s.actions.count(), 1)  # لم يُحفظ إجراء جديد
        html = self.cl("employee").get(reverse("adminlog:detail", args=[s.id]) + "?e=x").content.decode()
        self.assertIn("تاريخ الاستحقاق", html)

    def test_07_unknown_assignee_is_rejected(self):
        s = self.mk()
        r = self.add(s, assignee=self.u["colleague"], due=self.tomorrow)
        self.assertEqual(r.status_code, 302)
        self.cl("employee").post(reverse("adminlog:action_add", args=[s.id]),
                                 {"action_type": ActionType.objects.first().id, "state": State.objects.first().id,
                                  "action_date": timezone.localdate().isoformat(), "assigned_to": "999999"})
        self.assertEqual(s.actions.count(), 2)  # الإجراء الأول + الإجراء المسند فقط

    def test_08_assignment_to_user_outside_scope_hides_title(self):
        s = self.mk("موضوع بعيد عن نطاق المسند إليه")
        self.add(s, assignee=self.u["other_sector"], due=self.tomorrow)
        n = Notification.objects.filter(recipient=self.u["other_sector"]).first()
        self.assertIsNotNone(n)
        self.assertNotIn(s.title, n.message)
        self.assertIn("تاريخ الاستحقاق", n.message)
