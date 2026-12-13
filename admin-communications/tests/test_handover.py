"""الجسر بين طرق التعامل: الموضوع ينتقل بين الاتصالات/المتابعة والسجل الإداري بنفس صفه وتاريخه.

اللي بيحميه الاختبار:
- التحويل بيفتح صف معالجة في التطبيق التاني، وما بيعملش موضوع جديد ولا بيغيّر الرقم.
- الموضوع المحوَّل ما بيختفيش من التطبيق اللي اتحوّل منه، وبيظهر في التطبيق التاني.
- السجل والإجراءات في التطبيقين بيفضلوا مكانهم.
- اللي ما لوش صلاحية على الموضوع ما يقدرش يحوّله.
"""
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from adminlog.models import LogAction, LogRecord, SubjectClass
from core.models import ConfidentialityLevel, PriorityLevel, TransactionType
from subjects.models import Subject
from subjects.write_service import ADMIN_COMMS, ADMIN_LOG, SubjectWriteService
from tests.docarchive_fixture import build


class HandoverTests(TestCase):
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

    def comms_subject(self, title="طلب نقل"):
        return SubjectWriteService.create_subject(
            app=ADMIN_COMMS, actor=self.u["employee"], title=title, transaction_type=self.tx,
            sector=self.units["employee"].sector, org_unit=self.units["employee"],
            confidentiality=self.conf, priority=self.prio,
        )

    def log_subject(self, title="موضوع سجل"):
        r = self.cl("employee").post(reverse("adminlog:new"), {
            "title": title, "classification": SubjectClass.objects.first().id,
            "start_date": timezone.localdate().isoformat(), "note": "تسجيل",
        })
        self.assertEqual(r.status_code, 302)
        return LogRecord.objects.get(subject__title=title)

    # ------------------------------------------------ الاتصالات ← السجل

    def test_01_comms_subject_is_handed_to_the_log_on_the_same_record(self):
        subject = self.comms_subject()
        before = Subject.all_objects.count()
        page = self.cl("employee").get(reverse("subjects:handover_to_log", args=[subject.id]))
        self.assertEqual(page.status_code, 200)
        r = self.cl("employee").post(reverse("subjects:handover_to_log", args=[subject.id]), {
            "classification": SubjectClass.objects.first().id,
            "start_date": timezone.localdate().isoformat(),
            "assignee": self.u["employee"].id, "note": "محال من الاتصالات",
        })
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Subject.all_objects.count(), before)  # مفيش موضوع جديد
        record = LogRecord.objects.get(pk=subject.id)
        self.assertEqual(record.subject_id, subject.id)
        self.assertEqual(record.subject.internal_number, subject.internal_number)
        self.assertEqual(record.actions.count(), 1)
        self.assertEqual(record.actions.first().note, "محال من الاتصالات")

    def test_02_handed_over_subject_stays_in_the_communications_list(self):
        subject = self.comms_subject()
        self.cl("employee").post(reverse("subjects:handover_to_log", args=[subject.id]), {
            "classification": SubjectClass.objects.first().id,
            "start_date": timezone.localdate().isoformat(),
            "assignee": self.u["employee"].id,
        })
        # نفس الموضوع لسه في قوائم الاتصالات والمتابعة، وبقى ظاهر في السجل كذلك
        self.assertTrue(Subject.objects.filter(pk=subject.id).exists())
        self.assertEqual(self.cl("employee").get(reverse("subjects:subject_detail", args=[subject.id])).status_code, 200)
        browse = self.cl("employee").get(reverse("adminlog:browse"))
        # القائمة بتربط على صفحة الموضوع في السجل، وده اللي يثبت إن الموضوع بقى ظاهر عندهم
        self.assertContains(browse, reverse("adminlog:detail", args=[subject.id]))

    def test_03_comms_history_and_label_are_kept(self):
        subject = self.comms_subject()
        self.cl("employee").post(reverse("subjects:handover_to_log", args=[subject.id]), {
            "classification": SubjectClass.objects.first().id,
            "start_date": timezone.localdate().isoformat(),
            "assignee": self.u["employee"].id,
        })
        labels = list(subject.actions.values_list("label", flat=True))
        self.assertIn("تحويل إلى السجل الإداري", labels)
        self.assertEqual(subject.internal_number, Subject.all_objects.get(pk=subject.id).internal_number)

    def test_04_handing_over_twice_is_refused(self):
        subject = self.comms_subject()
        url = reverse("subjects:handover_to_log", args=[subject.id])
        payload = {"classification": SubjectClass.objects.first().id,
                   "start_date": timezone.localdate().isoformat(), "assignee": self.u["employee"].id}
        self.cl("employee").post(url, payload)
        again = self.cl("employee").get(url)
        self.assertEqual(again.status_code, 403)
        self.assertEqual(LogRecord.objects.filter(pk=subject.id).count(), 1)

    # ------------------------------------------------ السجل ← الاتصالات

    def test_05_log_subject_is_handed_to_communications(self):
        record = self.log_subject()
        subject = record.subject
        self.assertFalse(Subject.objects.filter(pk=subject.id).exists())  # مش في الاتصالات قبل التحويل
        page = self.cl("employee").get(reverse("subjects:handover_to_comms", args=[subject.id]))
        self.assertEqual(page.status_code, 200)
        r = self.cl("employee").post(reverse("subjects:handover_to_comms", args=[subject.id]), {
            "transaction_type": self.tx.id, "direction": "IN",
            "sector": self.units["employee"].sector_id, "org_unit": self.units["employee"].id,
            "confidentiality": self.conf.id, "priority": self.prio.id,
            "owner": self.u["employee"].id, "applicant_name": "فلان", "external_source": "",
        })
        self.assertEqual(r.status_code, 302)
        subject.refresh_from_db()
        self.assertTrue(subject.comms_handled)
        self.assertEqual(subject.transaction_type_id, self.tx.id)
        self.assertEqual(subject.direction, "IN")
        self.assertEqual(subject.status, Subject.Status.INCOMING)
        # ظهر في قوائم الاتصالات، وصف السجل وإجراءاته فضلوا مكانهم
        self.assertTrue(Subject.objects.filter(pk=subject.id).exists())
        self.assertEqual(LogRecord.objects.get(pk=record.pk).actions.count(), 1)
        self.assertEqual(self.cl("employee").get(reverse("subjects:subject_detail", args=[subject.id])).status_code, 200)

    def test_06_handover_to_comms_requires_transaction_data(self):
        record = self.log_subject()
        r = self.cl("employee").post(reverse("subjects:handover_to_comms", args=[record.pk]), {
            "transaction_type": "", "direction": "IN", "confidentiality": self.conf.id,
            "priority": self.prio.id, "owner": self.u["employee"].id,
        })
        self.assertEqual(r.status_code, 200)  # نفس الصفحة بأخطاء
        self.assertContains(r, "نوع المعاملة")
        self.assertFalse(Subject.all_objects.get(pk=record.pk).comms_handled)

    # ------------------------------------------------ الصلاحيات والعرض

    def test_07_outsider_cannot_hand_over(self):
        subject = self.comms_subject()
        c = Client()
        c.login(username="outsider", password="pw")
        self.assertEqual(c.get(reverse("subjects:handover_to_log", args=[subject.id])).status_code, 403)
        record = self.log_subject()
        c2 = Client()
        c2.login(username="outsider", password="pw")
        self.assertEqual(c2.get(reverse("subjects:handover_to_comms", args=[record.pk])).status_code, 403)

    def test_08_bridge_is_visible_on_both_screens(self):
        # 1) موضوع اتصالات اتحوّل للسجل: شاشة الاتصالات بتربط على السجل، والسجل ما بيعرضش
        #    تحويل للاتصالات لأنه معالَج فيها بالفعل.
        subject = self.comms_subject()
        self.cl("employee").post(reverse("subjects:handover_to_log", args=[subject.id]), {
            "classification": SubjectClass.objects.first().id,
            "start_date": timezone.localdate().isoformat(),
            "assignee": self.u["employee"].id,
        })
        comms_page = self.cl("employee").get(reverse("subjects:subject_detail", args=[subject.id]))
        self.assertContains(comms_page, "مُعالَج في السجل الإداري")
        self.assertContains(comms_page, reverse("adminlog:detail", args=[subject.id]))
        log_page = self.cl("employee").get(reverse("adminlog:detail", args=[subject.id]))
        self.assertNotContains(log_page, "تحويل إلى الاتصالات الإدارية")

        # 2) موضوع سجل فقط: شاشة السجل بتعرض التحويل للاتصالات، وبعد التحويل بتربط على موضوع الاتصالات
        record = self.log_subject("موضوع سجل للتحويل")
        log_page = self.cl("employee").get(reverse("adminlog:detail", args=[record.pk]))
        self.assertContains(log_page, "تحويل إلى الاتصالات الإدارية")
        self.cl("employee").post(reverse("subjects:handover_to_comms", args=[record.pk]), {
            "transaction_type": self.tx.id, "direction": "IN",
            "confidentiality": self.conf.id, "priority": self.prio.id,
            "owner": self.u["employee"].id,
        })
        log_page = self.cl("employee").get(reverse("adminlog:detail", args=[record.pk]))
        self.assertContains(log_page, "مُعالَج في الاتصالات الإدارية")
        self.assertContains(log_page, reverse("subjects:subject_detail", args=[record.pk]))

    def test_09_log_only_subjects_stay_out_of_communications(self):
        record = self.log_subject()
        self.assertFalse(Subject.objects.filter(pk=record.pk).exists())
        self.assertEqual(SubjectWriteService.owning_apps(record.subject), [ADMIN_LOG])
