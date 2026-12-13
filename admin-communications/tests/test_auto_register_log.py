"""موضوع الاتصالات/المتابعة بيتسجل في السجل الإداري تلقائياً من لحظة إنشائه.

اللي بيحميه الاختبار:
- الموضوع اللي بيتسجل في الاتصالات بيبقى له صف معالجة حقيقي في السجل بنفس رقمه وتاريخه.
- التصنيف لما محدش اختاره «غير مصنّف»، وأول إجراء على الحالة «جديد» ونوع الإجراء «تسجيل».
- ما فيش صف تاني لموضوع السجل نفسه، والتسجيل التلقائي آمن للتكرار.
- شاشة السجل بتعرض الموضوع من غير أي علامة فرق، وبتفضل محترمة للعزل.
- تحديد تصنيف الموضوع بعد كده بيحدّث نفس الصف ونفس الإجراء، مش بيفتح صف جديد.
"""
from datetime import timedelta

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from adminlog.auto import AUTO_NOTE, UNCLASSIFIED_NAME, auto_register
from adminlog.models import LogAction, LogRecord, SubjectClass
from core.models import ConfidentialityLevel, PriorityLevel, TransactionType
from subjects.models import Subject
from subjects.write_service import ADMIN_COMMS, ADMIN_LOG, SubjectWriteService
from tests.docarchive_fixture import build


class AutoRegisterTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.u, cls.units = build()
        cls.tx = TransactionType.objects.create(code="TRANSFER", name="نقل", is_active=True)
        cls.conf = ConfidentialityLevel.objects.create(code="NORMAL", name="عادي", rank=1)
        cls.prio = PriorityLevel.objects.create(code="NORMAL", name="عادي", rank=1, sla_days=7)
        cls.outsider = User.objects.create_user(username="outsider", password="pw")

    def cl(self, who):
        c = Client()
        c.login(username=self.u[who].username, password="pw")
        return c

    def comms_subject(self, title="طلب تجديد إجازة", **fields):
        values = dict(
            app=ADMIN_COMMS, actor=self.u["employee"], title=title, transaction_type=self.tx,
            sector=self.units["employee"].sector, org_unit=self.units["employee"],
            confidentiality=self.conf, priority=self.prio, current_owner=self.u["colleague"],
            incoming_number="444", direction="IN",
        )
        values.update(fields)
        return SubjectWriteService.create_subject(**values)

    # ------------------------------------------------ التسجيل التلقائي

    def test_01_comms_subject_gets_a_log_row_with_the_same_number_and_date(self):
        subject = self.comms_subject()
        record = LogRecord.objects.get(pk=subject.pk)
        self.assertEqual(record.subject_id, subject.pk)
        self.assertEqual(record.classification.name, self.tx.name)
        self.assertEqual(record.start_date, timezone.localdate(subject.created_at))
        action = record.actions.get()
        self.assertEqual(action.state.name, "جديد")
        self.assertEqual(action.action_type.name, "تسجيل")
        self.assertEqual(action.note, AUTO_NOTE)
        self.assertEqual(action.assigned_to_id, self.u["colleague"].id)
        self.assertEqual(action.created_by_id, self.u["employee"].id)

    def test_02_log_screen_creation_is_not_registered_twice(self):
        r = self.cl("employee").post(reverse("adminlog:new"), {
            "title": "موضوع سجل مباشر", "tx": TransactionType.objects.filter(is_active=True).exclude(code="ADMIN_LOG").first().id,
            "start_date": timezone.localdate().isoformat(), "note": "تسجيل",
        })
        self.assertEqual(r.status_code, 302)
        record = LogRecord.objects.get(subject__title="موضوع سجل مباشر")
        self.assertEqual(record.actions.count(), 1)
        self.assertEqual(record.classification.name, record.subject.transaction_type.name)
        self.assertFalse(record.subject.comms_handled)

    def test_03_auto_register_is_idempotent(self):
        subject = self.comms_subject()
        before = LogAction.objects.count()
        auto_register(subject, actor=self.u["employee"])
        self.assertEqual(LogRecord.objects.filter(pk=subject.pk).count(), 1)
        self.assertEqual(LogAction.objects.count(), before)

    # ------------------------------------------------ شاشة السجل

    def test_04_owner_sees_the_subject_in_the_log_with_no_extra_step(self):
        subject = self.comms_subject(title="طلب تجديد إجازة بدون مرتب")
        html = self.cl("colleague").get(reverse("adminlog:browse")).content.decode()
        self.assertIn("طلب تجديد إجازة بدون مرتب", html)
        self.assertNotIn("غير مسجل", html)
        self.assertEqual(
            self.cl("colleague").get(reverse("adminlog:detail", args=[subject.pk])).status_code, 200
        )

    def test_05_subject_outside_the_log_scope_stays_hidden(self):
        self.comms_subject(title="موضوع قطاع تاني")
        html = self.cl("other_sector").get(reverse("adminlog:browse")).content.decode()
        self.assertNotIn("موضوع قطاع تاني", html)

    # ------------------------------------------------ تحديد التصنيف بعد التسجيل

    def test_06_classifying_an_auto_row_updates_the_same_row_and_action(self):
        subject = self.comms_subject()
        self.assertTrue(
            self.cl("employee").get(reverse("adminlog:browse")).content.decode().count("طلب تجديد إجازة") >= 1
        )
        page = self.cl("employee").get(reverse("subjects:handover_to_log", args=[subject.pk]))
        self.assertContains(page, "تحديد تصنيف السجل")
        classification = SubjectClass.objects.exclude(name=UNCLASSIFIED_NAME).first()
        r = self.cl("employee").post(reverse("subjects:handover_to_log", args=[subject.pk]), {
            "classification": classification.id,
            "start_date": (timezone.localdate() - timedelta(days=1)).isoformat(),
            "assignee": self.u["colleague"].id, "note": "تصنيف من الاتصالات",
        })
        self.assertEqual(r.status_code, 302)
        self.assertEqual(LogRecord.objects.filter(pk=subject.pk).count(), 1)
        record = LogRecord.objects.get(pk=subject.pk)
        self.assertEqual(record.classification_id, classification.id)
        self.assertEqual(record.actions.count(), 1)
        action = record.actions.get()
        self.assertEqual(action.note, "تصنيف من الاتصالات")
        self.assertEqual(action.assigned_to_id, self.u["colleague"].id)
        # وبعد التصنيف مفيش تحويل تاني معروض
        self.assertNotIn(
            "تحديد تصنيف السجل",
            self.cl("employee").get(reverse("subjects:subject_detail", args=[subject.pk])).content.decode(),
        )

    def test_07_outsider_cannot_classify_someone_elses_subject(self):
        subject = self.comms_subject()
        outsider_client = Client()
        outsider_client.login(username="outsider", password="pw")
        r = outsider_client.post(reverse("subjects:handover_to_log", args=[subject.pk]), {
            "classification": SubjectClass.objects.exclude(name=UNCLASSIFIED_NAME).first().id,
            "start_date": timezone.localdate().isoformat(), "assignee": self.outsider.id,
        })
        self.assertEqual(r.status_code, 403)
        self.assertEqual(LogRecord.objects.get(pk=subject.pk).classification.name, subject.transaction_type.name)

    def test_08_subject_created_directly_on_the_model_is_not_auto_registered(self):
        # الحد الفاصل: التسجيل التلقائي على مسار الكتابة الواحد (SubjectService)، لا على أي صف يُنشأ يدوياً
        subject = Subject.objects.create(
            internal_number="IN-TEST-0001", title="صف يدوي", transaction_type=self.tx,
            sector=self.units["employee"].sector, org_unit=self.units["employee"],
            confidentiality=self.conf, priority=self.prio, created_by=self.u["employee"],
            current_owner=self.u["employee"],
        )
        self.assertFalse(LogRecord.objects.filter(pk=subject.pk).exists())
