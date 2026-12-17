"""نموذج تسجيل قرار اللجنة داخل قائمة موضوعات الانعقاد (popup لكل موضوع).

الغرض: لا صفحة منفصلة لتسجيل البيانات — كل موضوع في القائمة يجاوره زر «تسجيل القرار»
يفتح نافذة فيها النتيجة ونص القرار ومرفق المستند وصورة القرار والربط بموضوع الاتصالات
والمذكرة، والحفظ يعود إلى القائمة نفسها مع رسالة تأكيد قصيرة.
"""
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from committee_engine.models import SessionTopic, TopicAttachment
from subjects.models import Subject

from .test_committee_engine import CommitteeEngineBase, client


def doc_file(name="topic-doc.pdf"):
    return SimpleUploadedFile(name, b"%PDF-1.4\n" + b"0" * 64, content_type="application/pdf")


class TopicPopupFormTests(CommitteeEngineBase):
    def setUp(self):
        self.committee = self.make_master()
        self.session = self.make_session(self.committee)
        self.topic = self.make_topic(self.session)

    def session_url(self):
        return reverse("committee_engine:session_detail", args=[self.session.id])

    def test_each_topic_row_has_decision_button_and_popup(self):
        html = client("admin").get(self.session_url()).content.decode()
        self.assertIn(f'data-open="topic-form-{self.topic.id}"', html)
        self.assertIn(f'id="topic-form-{self.topic.id}"', html)
        self.assertIn("تسجيل القرار", html)
        # الحقول المطلوبة كلها داخل النافذة، ولا صفحة تسجيل منفصلة
        for name in ("outcome", "decision", "doc_file", "doc_scan",
                     "decision_image", "subject_id", "memo_id"):
            self.assertIn(f'name="{name}"', html)
        # القرار الإداري ليس جزءاً من نموذج قرار اللجنة: له نافذة مستقلة
        committee_popup = html.split(f'id="topic-form-{self.topic.id}"')[1].split(
            f'id="topic-admin-{self.topic.id}"')[0]
        self.assertNotIn('name="admin_decision_number"', committee_popup)
        self.assertNotIn('name="admin_decision_date"', committee_popup)
        admin_popup = html.split(f'id="topic-admin-{self.topic.id}"')[1].split("</div></div>")[0]
        self.assertIn('name="admin_decision_number"', admin_popup)
        self.assertIn('name="admin_decision_file"', admin_popup)
        self.assertIn("تسجيل القرار الإداري", admin_popup)

    def test_popup_opens_on_request_and_after_save(self):
        url = f"{self.session_url()}?open={self.topic.id}"
        html = client("admin").get(url).content.decode()
        self.assertIn(f'class="overlay open" id="topic-form-{self.topic.id}"', html)

    def test_save_from_popup_sets_decision_admin_decision_and_document(self):
        subject = Subject.objects.first()
        c = client("admin")
        resp = c.post(self.session_url(), {
            "action": "save_topic",
            "topic_id": self.topic.id,
            "outcome": SessionTopic.Outcome.APPROVED,
            "decision": "الموافقة على النقل اعتباراً من 01-01-2027.",
            "admin_decision_number": "412/2026",
            "admin_decision_date": "2026-12-03",
            "subject_id": subject.id,
            "doc_note": "كتاب النقل المرفق",
            "doc_file": doc_file(),
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp["Location"], f"{self.session_url()}?open={self.topic.id}")

        self.topic.refresh_from_db()
        self.assertEqual(self.topic.outcome, SessionTopic.Outcome.APPROVED)
        # نموذج قرار اللجنة لا يكتب القرار الإداري: يبقى «لم يصدر»
        self.assertFalse(self.topic.has_admin_decision)
        self.assertEqual(self.topic.subject_id, subject.id)
        attachment = TopicAttachment.objects.get(topic=self.topic)
        self.assertEqual(attachment.role, TopicAttachment.Role.TOPIC)
        self.assertEqual(attachment.note, "كتاب النقل المرفق")

        # العودة إلى نفس القائمة مع رسالة تأكيد قصيرة
        html = c.get(resp["Location"]).content.decode()
        self.assertIn(f"تم حفظ موضوع {self.topic.number}", html)

    def test_save_without_optional_fields_still_saves_decision(self):
        resp = client("admin").post(self.session_url(), {
            "action": "save_topic",
            "topic_id": self.topic.id,
            "outcome": SessionTopic.Outcome.REJECTED,
            "decision": "رفض الطلب لعدم استيفاء الشروط.",
        })
        self.assertEqual(resp.status_code, 302)
        self.topic.refresh_from_db()
        self.assertEqual(self.topic.outcome, SessionTopic.Outcome.REJECTED)
        self.assertFalse(TopicAttachment.objects.filter(topic=self.topic).exists())

    def test_closed_session_hides_decision_button(self):
        self.session = self.make_session(self.committee, number=6, year=2026)
        self.topic = self.make_topic(self.session, title="موضوع انعقاد مقفل")
        self.session.refresh_from_db()
        from committee_engine import services
        services.hold_session(session=self.session, actor=self.admin)
        services.close_session(session=self.session, actor=self.admin)
        html = client("admin").get(self.session_url()).content.decode()
        self.assertNotIn(f'data-open="topic-form-{self.topic.id}"', html)
        # صفحة العرض والطباعة باقية
        self.assertIn(reverse("committee_engine:topic_detail", args=[self.topic.id]), html)
