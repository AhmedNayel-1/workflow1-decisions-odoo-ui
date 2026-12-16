"""فحص عزل مرفقات اللجان في الاتجاهين، وحماية المستند عند فك ربط المرفق.

المرفق مرتبط بموضوع اللجنة عبر committee_engine.TopicAttachment.document،
والمستند نفسه مرتبط بموضوع الاتصالات عبر documents.SubjectDocumentLink عندما
يكون لموضوع اللجنة موضوع اتصالات. لذلك يجب أن يحكم المشاهدة شرطان معاً:
مشاهدة اللجنة (can_view_committee) ومشاهدة موضوع الاتصالات (can_view_subject).
هذا الملف يثبت الشرطين بمرفقات حقيقية على الخزينة.
"""
import tempfile
from datetime import date

import pathlib as _pathlib

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from accounts.services import PermissionService
from core.models import ConfidentialityLevel, PriorityLevel, TransactionType
from subjects.models import Subject, SubjectAccessGrant

from committee_engine import services
from committee_engine.models import Committee, CommitteeAccess, SessionTopic, TopicAttachment

PDF_BYTES = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\n"
    b"trailer<</Root 1 0 R>>\n%%EOF\n"
)
FILE_NAME = "محضر-لجنة-سري.pdf"
SUBJECT_TITLE = "موضوع سري للغاية في الاتصالات"


def client(username):
    c = Client(HTTP_HOST="localhost")
    c.force_login(User.objects.get(username=username))
    return c


def pdf(name=FILE_NAME):
    return SimpleUploadedFile(name, PDF_BYTES, content_type="application/pdf")


@override_settings(
    MEDIA_ROOT=tempfile.mkdtemp(prefix="committee-att-media-"),
    SECURE_STORAGE_ROOT=_pathlib.Path(tempfile.mkdtemp(prefix="committee-att-vault-")),
)
class AttachmentIsolationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo_data", verbosity=0)
        cls.admin = User.objects.get(username="admin")
        cls.member = User.objects.get(username="hr_sec")     # عضو لجنة لكنه ممنوع من الموضوع السري
        cls.outsider = User.objects.get(username="transfers_emp")
        for name in ("admin", "hr_sec", "transfers_emp"):
            User.objects.filter(username=name).update(allowed_modules="committee_engine")

    # ---------------------------------------------------------------- أدوات
    def make_committee(self, **kw):
        return services.create_committee(
            actor=self.admin, name=kw.pop("name", "لجنة شئون العاملين"),
            mandate="نظر طلبات النقل والترقية.", quorum_value=5, **kw,
        )

    def make_session(self, committee):
        return services.create_session(
            committee=committee, actor=self.admin, number=1, year=2026, date=date(2026, 2, 2))

    def make_subject(self, *, title, confidentiality_code, number, owner=None):
        from organization.models import OrgUnit, Sector

        return Subject.objects.create(
            internal_number=number, title=title,
            transaction_type=TransactionType.objects.first(),
            sector=Sector.objects.get(code="HR"), org_unit=OrgUnit.objects.first(),
            confidentiality=ConfidentialityLevel.objects.get(code=confidentiality_code),
            priority=PriorityLevel.objects.first(),
            current_owner=owner or self.admin, created_by=self.admin,
        )

    def attach(self, topic, role=TopicAttachment.Role.TOPIC, name=FILE_NAME):
        return services.attach_topic_document(
            topic=topic, actor=self.admin, uploaded_file=pdf(name), role=role,
            note="مرفق اختباري",
        )

    # ------------------------------------- (1) لجنة عادية + موضوع اتصالات ممنوع
    def test_secret_subject_hides_topic_and_attachment_from_committee_member(self):
        committee = self.make_committee()
        services.add_member(committee=committee, user=self.member, actor=self.admin)
        session = self.make_session(committee)
        secret = self.make_subject(
            title=SUBJECT_TITLE, confidentiality_code="TOP_SECRET", number="IN-2026-93001")
        SubjectAccessGrant.objects.create(
            subject=secret, user=self.member, access_type="DENY",
            granted_by=self.admin, reason="اختبار عزل",
        )
        topic = services.create_topic(
            session=session, actor=self.admin, title="نقل موظف إلى فرع دمنهور", subject=secret)
        link = self.attach(topic)
        download_url = reverse("committee_engine:topic_attachment_download", args=[link.id])

        # العضو يرى اللجنة لكنه لا يرى موضوع الاتصالات، فلا يرى الموضوع ولا مرفقه
        self.assertTrue(services.can_view_committee(self.member, committee))
        self.assertFalse(PermissionService.can_view_subject(self.member, secret))
        self.assertFalse(services.can_view_topic(self.member, topic))

        for name, url in (
            ("session_detail", reverse("committee_engine:session_detail", args=[session.id])),
            ("session_print", reverse("committee_engine:session_print", args=[session.id])),
            ("topic_list", reverse("committee_engine:topic_list")),
        ):
            resp = client("hr_sec").get(url)
            self.assertEqual(resp.status_code, 200, name)
            html = resp.content.decode()
            self.assertNotIn("نقل موظف إلى فرع دمنهور", html, name)
            self.assertNotIn(FILE_NAME, html, name)
            self.assertNotIn(SUBJECT_TITLE, html, name)
            self.assertNotIn(download_url, html, name)

        self.assertEqual(
            client("hr_sec").get(
                reverse("committee_engine:topic_detail", args=[topic.id])).status_code, 403)
        self.assertEqual(client("hr_sec").get(download_url).status_code, 403)

        # المدير (بصلاحية كاملة) يرى العنوان واسم الملف ويحمّل الملف
        admin_html = client("admin").get(
            reverse("committee_engine:session_detail", args=[session.id])).content.decode()
        self.assertIn("نقل موظف إلى فرع دمنهور", admin_html)
        self.assertIn(FILE_NAME, admin_html)
        self.assertEqual(client("admin").get(download_url).status_code, 200)

    # --------------------------------- (2) لجنة مقيدة + موضوع اتصالات عادي مسموح
    def test_restricted_committee_hides_attachment_even_when_subject_is_visible(self):
        committee = self.make_committee(name="لجنة مقيدة", visibility=Committee.Visibility.NAMED)
        session = self.make_session(committee)
        normal = self.make_subject(
            title="طلب نقل عادي", confidentiality_code="NORMAL", number="IN-2026-93002",
            owner=self.member)
        topic = services.create_topic(
            session=session, actor=self.admin, title="نقل موظف عادي", subject=normal)
        link = self.attach(topic, role=TopicAttachment.Role.DECISION, name="قرار-اللجنة.pdf")
        download_url = reverse("committee_engine:topic_attachment_download", args=[link.id])

        # العضو يرى موضوع الاتصالات لكنه ليس عضواً في اللجنة ولا يملك منحاً
        self.assertTrue(PermissionService.can_view_subject(self.member, normal))
        self.assertFalse(services.can_view_committee(self.member, committee))
        self.assertFalse(services.can_view_topic(self.member, topic))

        for name, url in (
            ("session_detail", reverse("committee_engine:session_detail", args=[session.id])),
            ("session_print", reverse("committee_engine:session_print", args=[session.id])),
            ("topic_list", reverse("committee_engine:topic_list")),
        ):
            resp = client("hr_sec").get(url)
            html = resp.content.decode()
            self.assertNotIn("نقل موظف عادي", html, name)
            self.assertNotIn("قرار-اللجنة.pdf", html, name)
            self.assertNotIn(download_url, html, name)
        self.assertEqual(
            client("hr_sec").get(
                reverse("committee_engine:topic_detail", args=[topic.id])).status_code, 403)
        self.assertEqual(client("hr_sec").get(download_url).status_code, 403)

        # وبعد منحه مشاهدة اللجنة فقط، يظهر الموضوع ومرفقه
        CommitteeAccess.objects.create(committee=committee, user=self.member, granted_by=self.admin)
        granted_html = client("hr_sec").get(
            reverse("committee_engine:session_detail", args=[session.id])).content.decode()
        self.assertIn("نقل موظف عادي", granted_html)
        self.assertIn("قرار-اللجنة.pdf", granted_html)
        self.assertEqual(client("hr_sec").get(download_url).status_code, 200)

    # ---------------------------- (3) فك الربط لا يمسح مستنداً مستخدماً في مكان آخر
    def test_detach_keeps_document_still_used_by_another_topic(self):
        committee = self.make_committee()
        session = self.make_session(committee)
        first = services.create_topic(session=session, actor=self.admin, title="موضوع أول")
        second = services.create_topic(session=session, actor=self.admin, title="موضوع ثانٍ")
        link = self.attach(first)
        document = link.document
        TopicAttachment.objects.create(
            topic=second, document=document, role=TopicAttachment.Role.DECISION,
            linked_by=self.admin,
        )
        vault_path = document.versions.first().attachments.first().stored_relative_path

        services.detach_topic_document(link=link, actor=self.admin)

        from documents.models import Document
        self.assertTrue(Document.objects.filter(id=document.id).exists())
        self.assertEqual(TopicAttachment.objects.filter(document=document).count(), 1)
        self.assertEqual(TopicAttachment.objects.get(document=document).topic_id, second.id)
        from django.conf import settings
        self.assertTrue((settings.SECURE_STORAGE_ROOT / vault_path).is_file())

    def test_detach_keeps_document_linked_to_subject(self):
        committee = self.make_committee()
        session = self.make_session(committee)
        normal = self.make_subject(
            title="طلب نقل عادي", confidentiality_code="NORMAL", number="IN-2026-93003",
            owner=self.member)
        topic = services.create_topic(
            session=session, actor=self.admin, title="موضوع مرتبط", subject=normal)
        link = self.attach(topic)
        document = link.document

        services.detach_topic_document(link=link, actor=self.admin)

        from documents.models import Document
        self.assertTrue(Document.objects.filter(id=document.id).exists())
        self.assertTrue(document.subjectdocumentlink_set.exists())
        self.assertFalse(TopicAttachment.objects.filter(document=document).exists())

    def test_detach_removes_document_when_unused(self):
        committee = self.make_committee()
        session = self.make_session(committee)
        topic = services.create_topic(session=session, actor=self.admin, title="موضوع بلا ارتباط")
        link = self.attach(topic)
        document_id = link.document_id

        services.detach_topic_document(link=link, actor=self.admin)

        from documents.models import Document
        self.assertFalse(Document.objects.filter(id=document_id).exists())
        self.assertFalse(TopicAttachment.objects.filter(document_id=document_id).exists())
