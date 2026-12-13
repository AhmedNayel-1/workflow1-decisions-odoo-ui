"""جوهر الموضوع الموحد: موضوع واحد في subjects.Subject، ومعالجة السجل الإداري في جدول تابع.

الاختبارات دي بتحمي الحدود اللي طلبها أحمد (11 ديسمبر 2026):
- موضوع السجل الإداري صف واحد في الجدول المشترك، مش جدول موضوع تاني.
- جدول المعالجة ما بيكرّرش حقول الموضوع، والحالة الحالية مشتقة من آخر إجراء.
- عزل التطبيقات كما هو: موضوعات السجل الإداري ما تظهرش في موضوعات الاتصالات الإدارية.
"""
from unittest import mock

from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from adminlog.models import LogAction, LogRecord, State, SubjectClass
from accounts.models import User
from core.models import ConfidentialityLevel, PriorityLevel, TransactionType
from subjects.models import Subject
from subjects.write_service import ADMIN_COMMS, ADMIN_LOG_TX_CODE, FOLLOWUP, SubjectWriteService
from tests.docarchive_fixture import build


def _first_tx_id():
    """أول نوع معاملة حقيقي؛ يتعمل لو القاعدة فاضية (الاختبارات اللي ما بتزرعش البيانات)."""
    tx = TransactionType.objects.filter(is_active=True).exclude(code="ADMIN_LOG").first()
    if tx is None:
        tx = TransactionType.objects.create(code="TEST_TX", name="نوع تجريبي", is_active=True)
    return tx.id


class UnifiedSubjectCoreTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.u, cls.units = build()

    def cl(self, who):
        c = Client()
        c.login(username=self.u[who].username, password="pw")
        return c

    def register(self, title="موضوع موحّد"):
        r = self.cl("employee").post(
            reverse("adminlog:new"),
            {"title": title, "tx": _first_tx_id(),
             "start_date": timezone.localdate().isoformat(), "note": "تسجيل"},
        )
        self.assertEqual(r.status_code, 302)
        return LogRecord.objects.get(subject__title=title)

    def test_01_registration_writes_one_shared_subject_and_one_processing_record(self):
        record = self.register()
        self.assertEqual(Subject.all_objects.filter(title="موضوع موحّد").count(), 1)
        self.assertEqual(record.subject.title, "موضوع موحّد")
        self.assertEqual(record.subject.transaction_type_id, _first_tx_id())
        self.assertEqual(record.subject.created_by, self.u["employee"])
        self.assertEqual(record.subject.org_unit, self.units["employee"])

    def test_02_processing_record_has_no_duplicated_subject_fields(self):
        record = self.register()
        field_names = {f.name for f in LogRecord._meta.get_fields()}
        for duplicated in ("title", "owner", "created_by", "sector", "org_unit",
                           "current_state", "current_holder", "last_action_date", "due_date"):
            self.assertNotIn(duplicated, field_names)
        # القيم نفسها متاحة للشاشات من مكانها الواحد
        self.assertEqual(record.title, record.subject.title)
        self.assertEqual(record.owner, record.subject.current_owner)

    def test_03_current_state_is_derived_from_the_latest_action(self):
        record = self.register()
        self.assertEqual(record.current_state.name, "جديد")
        later = State.objects.get_or_create(name="تحت الإجراء", defaults={"sort": 20})[0]
        LogAction.objects.create(record=record, action_type=record.actions.first().action_type, state=later,
                                 action_date=timezone.localdate(), created_by=self.u["employee"], note="إجراء أحدث")
        self.assertEqual(LogRecord.objects.get(pk=record.pk).current_state.name, "تحت الإجراء")

    def test_04_admin_log_subjects_stay_out_of_the_communications_app(self):
        record = self.register()
        # قوائم الاتصالات الإدارية والمتابعة تقرأ Subject.objects، والسجل الإداري يقرأ all_objects
        self.assertFalse(Subject.objects.filter(title="موضوع موحّد").exists())
        self.assertTrue(Subject.all_objects.filter(title="موضوع موحّد").exists())
        self.assertTrue(LogRecord.objects.filter(pk=record.pk).exists())
        # ونوع معاملة السجل غير مفعّل، فلا يظهر في قوائم إنشاء موضوع في الاتصالات الإدارية
        self.assertFalse(TransactionType.objects.filter(code=ADMIN_LOG_TX_CODE, is_active=True).exists())

    def test_05_communications_subjects_stay_out_of_the_admin_log(self):
        subject = Subject.objects.create(
            internal_number="INT-TEST-0001", title="موضوع اتصالات",
            transaction_type=TransactionType.objects.get_or_create(
                code="T", defaults={"name": "نوع", "is_active": True})[0],
            sector=self.units["employee"].sector, org_unit=self.units["employee"],
            confidentiality=ConfidentialityLevel.objects.get_or_create(
                code="NORMAL", defaults={"name": "عادي", "rank": 1})[0],
            priority=PriorityLevel.objects.get_or_create(
                code="NORMAL", defaults={"name": "عادي", "rank": 1, "sla_days": 7})[0],
            current_owner=self.u["employee"],
            created_by=self.u["employee"],
        )
        self.assertFalse(LogRecord.objects.filter(pk=subject.pk).exists())
        html = self.cl("employee").get(reverse("adminlog:browse")).content.decode()
        self.assertNotIn("موضوع اتصالات", html)


class OneWritePathTests(TestCase):
    """كل تطبيق بيكتب الموضوع المشترك من طبقة واحدة، والتسمية بتوضّح التطبيق اللي كتب."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo_data", verbosity=0)

    def payload(self, username, title):
        u = User.objects.get(username=username)
        return {"title": title,
                "transaction_type_id": TransactionType.objects.filter(is_active=True).first().id,
                "priority_id": PriorityLevel.objects.filter(is_active=True).first().id,
                "confidentiality_id": ConfidentialityLevel.objects.filter(
                    is_active=True, overrides_hierarchy=False).order_by("rank").first().id,
                "sector_id": u.employee.current_unit.sector_id,
                "org_unit_id": u.employee.current_unit_id}

    def spy(self, calls):
        original = SubjectWriteService.create_subject

        def wrapper(*args, **kwargs):
            calls.append(kwargs.get("app"))
            return original(*args, **kwargs)

        return mock.patch.object(SubjectWriteService, "create_subject", side_effect=wrapper)

    def test_01_followup_creation_writes_through_the_layer(self):
        c = Client(HTTP_HOST="localhost")
        c.force_login(User.objects.get(username="hr_sec"))
        calls = []
        with self.spy(calls):
            r = c.post("/followup/subjects/new/", self.payload("hr_sec", "موضوع من المتابعة"))
        self.assertEqual(r.status_code, 302, r.content[:300])
        self.assertEqual(calls, [FOLLOWUP])

    def test_02_communications_creation_writes_through_the_layer(self):
        c = Client(HTTP_HOST="localhost")
        c.force_login(User.objects.get(username="hr_sec"))
        calls = []
        with self.spy(calls):
            r = c.post(reverse("subjects:subject_create"), self.payload("hr_sec", "موضوع من الاتصالات"))
        self.assertIn(r.status_code, (200, 302))
        self.assertEqual(calls, [ADMIN_COMMS])
