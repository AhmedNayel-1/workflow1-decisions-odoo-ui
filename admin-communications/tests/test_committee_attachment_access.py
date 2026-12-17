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
from organization.models import OrgUnit, Sector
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
            # التطبيقان معاً: فحص ناحية اللجان وناحية الاتصالات في نفس الاختبارات
            User.objects.filter(username=name).update(allowed_modules="committee_engine,admin_comms")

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

    # ------------------- (4) ناحية الاتصالات: المرفق تابع للجنة لا للموضوع
    def test_correspondence_side_hides_committee_attachment_until_committee_is_visible(self):
        """قرار أحمد: اللجنة وصلاحياتها تحكم. مرفق اللجنة لا يظهر ولا يُنزَّل في الاتصالات
        إلا لمن يرى اللجنة، حتى لو كان المستند مربوطاً بموضوع يراه المستخدم."""
        committee = self.make_committee(name="لجنة مقيدة", visibility=Committee.Visibility.NAMED)
        session = self.make_session(committee)
        normal = self.make_subject(
            title="طلب نقل عادي", confidentiality_code="NORMAL", number="IN-2026-93004",
            owner=self.member)
        topic = services.create_topic(
            session=session, actor=self.admin, title="نقل موظف عادي", subject=normal)
        link = self.attach(topic)
        document, attachment = link.document, link.attachment
        download_url = reverse("documents:attachment_download", args=[attachment.id])

        # يرى الموضوع ولا يرى اللجنة
        self.assertTrue(PermissionService.can_view_subject(self.member, normal))
        self.assertFalse(services.can_view_committee(self.member, committee))
        self.assertFalse(PermissionService.can_view_document(self.member, document))

        subject_html = client("hr_sec").get(
            reverse("subjects:subject_detail", args=[normal.id])).content.decode()
        self.assertNotIn(document.title, subject_html)
        self.assertNotIn(FILE_NAME, subject_html)
        self.assertNotIn(download_url, subject_html)

        listing = client("hr_sec").get(reverse("documents:document_list")).content.decode()
        self.assertNotIn(document.internal_number, listing)

        self.assertEqual(client("hr_sec").get(download_url).status_code, 403)
        self.assertEqual(
            client("hr_sec").get(
                reverse("documents:attachment_preview", args=[attachment.id])).status_code, 403)
        self.assertEqual(
            client("hr_sec").get(
                reverse("documents:document_detail", args=[document.id])).status_code, 403)
        self.assertEqual(
            client("hr_sec").get(
                reverse("documents:document_export_pdf", args=[document.id])).status_code, 403)

        # بعد منحه مشاهدة اللجنة يظهر المستند ويُنزَّل
        CommitteeAccess.objects.create(committee=committee, user=self.member, granted_by=self.admin)
        granted_html = client("hr_sec").get(
            reverse("subjects:subject_detail", args=[normal.id])).content.decode()
        self.assertIn(FILE_NAME, granted_html)
        self.assertEqual(client("hr_sec").get(download_url).status_code, 200)
        self.assertEqual(
            client("hr_sec").get(
                reverse("documents:document_detail", args=[document.id])).status_code, 200)

    def test_ordinary_subject_document_stays_visible(self):
        """المستند العادي غير التابع للجان لا يتأثر بالقيد."""
        from documents.services import DocumentService
        from core.models import DocumentType

        normal = self.make_subject(
            title="طلب نقل عادي", confidentiality_code="NORMAL", number="IN-2026-93005",
            owner=self.member)
        document = DocumentService.register_document(
            title="مستند عادي على الموضوع", doc_type=DocumentType.objects.first(),
            confidentiality=normal.confidentiality, created_by=self.admin,
            subject=normal, uploaded_file=pdf("مستند-عادي.pdf"),
        )
        attachment = document.versions.first().attachments.first()
        self.assertTrue(PermissionService.can_view_document(self.member, document))
        subject_html = client("hr_sec").get(
            reverse("subjects:subject_detail", args=[normal.id])).content.decode()
        self.assertIn("مستند-عادي.pdf", subject_html)
        self.assertEqual(
            client("hr_sec").get(
                reverse("documents:attachment_download", args=[attachment.id])).status_code, 200)


@override_settings(
    MEDIA_ROOT=tempfile.mkdtemp(prefix="committee-dec-media-"),
    SECURE_STORAGE_ROOT=_pathlib.Path(tempfile.mkdtemp(prefix="committee-dec-vault-")),
)
class SubjectDecisionVisibilityTests(TestCase):
    """قرار اللجنة يظهر على موضوع الاتصالات لكل من يرى الموضوع، حتى لو كان لا يرى اللجنة.

    الأساس: الحالة ورقم اللجنة وسنتها وتاريخها. النص الكامل والنتيجة خلف مفتاح
    COMMITTEE_DECISION_TEXT_ON_SUBJECT (مفتوح لحين قرار صاحب المنظومة).
    """

    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo_data", verbosity=0)
        cls.admin = User.objects.get(username="admin")
        cls.member = User.objects.get(username="hr_sec")
        for name in ("admin", "hr_sec"):
            User.objects.filter(username=name).update(allowed_modules="committee_engine,admin_comms")

    def build(self):
        committee = services.create_committee(
            actor=self.admin, name="لجنة مقيدة", mandate="نظر الطلبات.", quorum_value=5,
            visibility=Committee.Visibility.NAMED,
        )
        session = services.create_session(
            committee=committee, actor=self.admin, number=1, year=2026, date=date(2026, 2, 2))
        subject = Subject.objects.create(
            internal_number="IN-2026-95001", title="طلب نقل عادي",
            transaction_type=TransactionType.objects.first(),
            sector=Sector.objects.get(code="HR"), org_unit=OrgUnit.objects.first(),
            confidentiality=ConfidentialityLevel.objects.get(code="NORMAL"),
            priority=PriorityLevel.objects.first(), current_owner=self.member, created_by=self.admin,
        )
        topic = services.create_topic(
            session=session, actor=self.admin, title="نقل موظف عادي")
        # الإحالة تُسجَّل بسطر نشاط على الموضوع، وهو ما يجب أن يبقى ظاهراً
        services.link_topic_subject(topic=topic, actor=self.admin, subject=subject)
        services.set_decision(
            topic=topic, actor=self.admin, outcome=SessionTopic.Outcome.APPROVED,
            decision="الموافقة على النقل اعتباراً من 2027-01-01 مع حفظ بدل الانتقال.")
        services.hold_session(session=session, actor=self.admin)
        return committee, session, subject, topic

    def subject_html(self):
        return client("hr_sec").get(
            reverse("subjects:subject_detail", args=[self.subject.id])).content.decode()

    def test_identifier_and_status_show_to_subject_owner_who_cannot_see_committee(self):
        self.committee, self.session, self.subject, self.topic = self.build()
        self.assertFalse(services.can_view_committee(self.member, self.committee))
        html = self.subject_html()
        self.assertIn("لجنة مقيدة", html)
        self.assertIn("لجنة رقم 1 لسنة 2026 بتاريخ", html)
        self.assertIn("منعقد", html)
        self.assertIn("قرار مسجَّل في", html)
        self.assertIn("موضوع اللجنة", html)

    def test_decision_text_shown_in_full_by_default(self):
        """قرار صاحب المنظومة: التفاصيل تظهر كاملة لأنه يستلمها ورقياً كذلك."""
        self.committee, self.session, self.subject, self.topic = self.build()
        html = self.subject_html()
        self.assertIn("الموافقة على النقل اعتباراً من 2027-01-01 مع حفظ بدل الانتقال.", html)
        self.assertIn("موافقة", html)

    def test_subject_owner_sees_only_his_topic_and_decision_not_the_whole_committee(self):
        """صاحب موضوع الاتصالات يرى بيانات اللجنة وقرار موضوعه فقط، لا موضوعات اللجنة الأخرى ولا مرفقاتها."""
        committee = services.create_committee(
            actor=self.admin, name="لجنة مقيدة", mandate="نظر الطلبات.", quorum_value=5,
            visibility=Committee.Visibility.NAMED)
        session = services.create_session(
            committee=committee, actor=self.admin, number=1, year=2026, date=date(2026, 2, 2))
        subject = Subject.objects.create(
            internal_number="IN-2026-95002", title="طلب نقل عادي",
            transaction_type=TransactionType.objects.first(),
            sector=Sector.objects.get(code="HR"), org_unit=OrgUnit.objects.first(),
            confidentiality=ConfidentialityLevel.objects.get(code="NORMAL"),
            priority=PriorityLevel.objects.first(), current_owner=self.member, created_by=self.admin)
        topic = services.create_topic(
            session=session, actor=self.admin, title="نقل موظف عادي")
        services.link_topic_subject(topic=topic, actor=self.admin, subject=subject)
        other_topic = services.create_topic(
            session=session, actor=self.admin, title="موضوع آخر لا يخصه")
        services.set_decision(
            topic=other_topic, actor=self.admin, outcome=SessionTopic.Outcome.REJECTED,
            decision="رفض طلب آخر لا علاقة له بصاحب الموضوع.")
        other_link = services.attach_topic_document(
            topic=other_topic, actor=self.admin,
            uploaded_file=pdf("مرفق-موضوع-آخر.pdf"), role=TopicAttachment.Role.TOPIC)
        services.set_decision(
            topic=topic, actor=self.admin, outcome=SessionTopic.Outcome.APPROVED,
            decision="الموافقة على النقل اعتباراً من 2027-01-01 مع حفظ بدل الانتقال.")
        services.hold_session(session=session, actor=self.admin)
        self.committee, self.session, self.subject, self.topic = committee, session, subject, topic
        self.assertFalse(services.can_view_committee(self.member, self.committee))

        html = self.subject_html()
        self.assertIn("الموافقة على النقل اعتباراً من 2027-01-01", html)
        self.assertNotIn("موضوع آخر لا يخصه", html)
        self.assertNotIn("رفض طلب آخر لا علاقة له", html)
        self.assertNotIn("مرفق-موضوع-آخر.pdf", html)
        self.assertEqual(
            client("hr_sec").get(
                reverse("committee_engine:topic_detail", args=[other_topic.id])).status_code, 403)
        self.assertEqual(
            client("hr_sec").get(
                reverse("committee_engine:topic_attachment_download", args=[other_link.id])).status_code, 403)

    def test_formation_member_sees_whole_committee(self):
        self.committee, self.session, self.subject, self.topic = self.build()
        services.add_member(committee=self.committee, user=self.member, actor=self.admin)
        self.assertTrue(services.can_view_committee(self.member, self.committee))
        html = client("hr_sec").get(
            reverse("committee_engine:session_detail", args=[self.session.id])).content.decode()
        self.assertIn("نقل موظف عادي", html)

    def test_referral_activity_line_kept_on_subject(self):
        self.committee, self.session, self.subject, self.topic = self.build()
        html = self.subject_html()
        self.assertIn("عُرض الموضوع على", html)
