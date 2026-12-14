"""«متابعة إدارية» ما تعرضش موضوعاً لمستخدم ممنوع منه في الاتصالات الإدارية.

نفس قاعدة test_registry_scope: المنع الصريح للموضوع يتقدّم على أي قاعدة، والمنح الصريح بيفتح
الموضوع. الاختبارات هنا بتفحص كل مسار في المتابعة ممكن يطلّع صف موضوع أو عنوانه:
قائمة الموضوعات، صفحة الموضوع، تصدير PDF، التقرير وملف Excel، الصفحة الرئيسية وعدّاداتها،
صندوق الإحالات، والمستندات والمرفقات المربوطة بالموضوع.

البيانات وهمية بالكامل (tests.docarchive_fixture): قطاعين، هيكل أربع طبقات، ومستخدم بدون دور.
"""
import hashlib
import tempfile
from io import BytesIO
from pathlib import Path

from django.test import Client, TestCase, override_settings
from django.urls import reverse
from openpyxl import load_workbook

from accounts.models import PermissionCode, Role, RolePermission, User, UserRoleAssignment
from accounts.services import PermissionService
from core.models import ConfidentialityLevel, DocumentType, PriorityLevel, TransactionType
from documents.models import Attachment, Document, DocumentVersion, SubjectDocumentLink
from organization.models import Employee, OrgUnit, OrgUnitType
from subjects.models import SubjectAccessGrant
from subjects.write_service import ADMIN_COMMS, SubjectWriteService
from tests.docarchive_fixture import build
from workflow.models import Referral, ReferralRecipient

VAULT = tempfile.mkdtemp()
ALL_MODULES = "admin_comms,followup,admin_log,doc_archive"


@override_settings(SECURE_STORAGE_ROOT=VAULT)
class FollowupScopeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.u, cls.units = build()
        # التطبيقات الأربعة مفتوحة لكل المستخدمين، عشان الرفض اللي بنقيسه يكون رفض موضوع
        # مش رفض فتح تطبيق (middleware الوحدات بيرمي 403 برضه).
        User.objects.update(allowed_modules=ALL_MODULES)

        unit_type = OrgUnitType.objects.get(code="T")
        sector_a = cls.units["employee"].sector
        cls.root2 = OrgUnit.objects.create(code="HQ2", name="رئاسة ثانية", unit_type=unit_type, sector=sector_a)
        emp = Employee.objects.create(employee_number="root2_head", full_name="رئيس رئاسة ثانية",
                                      job_title="رئيس", current_unit=cls.root2)
        cls.root2_user = User.objects.create_user(username="root2_head", password="pw", employee=emp,
                                                  allowed_modules=ALL_MODULES)
        role, _ = Role.objects.get_or_create(code="SUPERVISOR", defaults={"name": "SUPERVISOR"})
        UserRoleAssignment.objects.create(user=cls.root2_user, role=role, org_unit=cls.root2)
        cls.u["root2_head"] = cls.root2_user
        cls.units["root2_head"] = cls.root2
        UserRoleAssignment.objects.create(user=cls.u["section_head"], role=role, org_unit=cls.units["section_head"])
        UserRoleAssignment.objects.create(user=cls.u["dept_head"], role=role, org_unit=cls.units["dept_head"])

        emp2 = Employee.objects.create(employee_number="norole", full_name="بدون دور", job_title="موظف",
                                       current_unit=cls.units["employee"])
        cls.norole = User.objects.create_user(username="norole", password="pw", employee=emp2,
                                              allowed_modules=ALL_MODULES)
        cls.u["norole"] = cls.norole

        cls.tx, _ = TransactionType.objects.get_or_create(code="FU_SCOPE_TX", defaults={"name": "طلب", "is_active": True})
        cls.conf_secret, _ = ConfidentialityLevel.objects.get_or_create(
            code="CONFIDENTIAL", defaults={"name": "سري", "rank": 2, "overrides_hierarchy": False})
        cls.conf_normal, _ = ConfidentialityLevel.objects.get_or_create(
            code="NORMAL", defaults={"name": "عادي", "rank": 1, "overrides_hierarchy": False})
        cls.prio, _ = PriorityLevel.objects.get_or_create(
            code="NORMAL", defaults={"name": "عادي", "rank": 1, "sla_days": 7})
        cls.doc_type, _ = DocumentType.objects.get_or_create(code="FU_DOC", defaults={"name": "مستند", "is_active": True})

        # دور تنفيذي عادي بصلاحية تنزيل المرفقات، عشان رفض المرفق يقيس منع الموضوع
        # مش مجرد غياب صلاحية عامة.
        dl_perm, _ = PermissionCode.objects.get_or_create(code="ATTACHMENT_DOWNLOAD",
                                                         defaults={"name": "تنزيل مرفق", "category": "مستندات"})
        staff_role, _ = Role.objects.get_or_create(code="SPECIALIST", defaults={"name": "أخصائي"})
        RolePermission.objects.get_or_create(role=staff_role, permission=dl_perm,
                                             defaults={"max_confidentiality_rank": 3})
        for key, user in cls.u.items():
            if key == "norole":
                continue
            UserRoleAssignment.objects.create(user=user, role=staff_role, org_unit=cls.units.get(key))

    # ---------- أدوات ----------
    def cl(self, key):
        client = Client(HTTP_HOST="localhost")
        client.login(username=self.u[key].username, password="pw")
        return client

    def mk(self, actor_key, title, unit_key, confidentiality=None):
        actor = self.u[actor_key]
        unit = self.units[unit_key]
        return SubjectWriteService.create_subject(
            app=ADMIN_COMMS, actor=actor, title=title, transaction_type=self.tx,
            sector=unit.sector, org_unit=unit, confidentiality=confidentiality or self.conf_normal,
            priority=self.prio, current_owner=actor,
        )

    def add_document(self, subject, name="مستند-الموضوع.pdf"):
        """مستند مربوط بالموضوع بمرفق حقيقي في الخزينة المعزولة."""
        doc = Document.objects.create(
            internal_number="DOC-%s" % subject.pk, doc_type=self.doc_type, title="مستند %s" % subject.title,
            confidentiality=subject.confidentiality, created_by=subject.created_by,
        )
        ver = DocumentVersion.objects.create(document=doc, version_number=1, created_by=subject.created_by)
        rel = "fu-scope/%s.pdf" % subject.pk
        path = Path(VAULT) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        body = b"%PDF-1.4\n%%EOF\n"
        path.write_bytes(body)
        att = Attachment.objects.create(document_version=ver, original_filename=name, stored_relative_path=rel,
                                        mime_type="application/pdf", file_size=len(body),
                                        sha256_hash=hashlib.sha256(body).hexdigest(), uploaded_by=subject.created_by)
        SubjectDocumentLink.objects.create(subject=subject, document=doc, is_primary_subject=True,
                                           linked_by=subject.created_by)
        return att

    def refer(self, subject, from_key, to_key):
        """إحالة نشطة بانتظار الاستلام، عشان عدّاد «بانتظار استلامك» يبقى له معنى."""
        r = Referral.objects.create(subject=subject, referred_by=self.u[from_key],
                                    routing_mode=Referral.RoutingMode.DIRECT, purpose=Referral.Purpose.FOR_EXECUTION,
                                    confidentiality=subject.confidentiality, priority=subject.priority,
                                    notes="إحالة اختبار")
        return ReferralRecipient.objects.create(referral=r, target_user=self.u[to_key], is_active_step=True,
                                                status=ReferralRecipient.RecipientStatus.PENDING)

    def report_xlsx_text(self, key):
        resp = self.cl(key).get(reverse("followup:report") + "?export=xlsx")
        self.assertEqual(resp.status_code, 200, "تصدير Excel للتقرير فشل لـ %s" % key)
        ws = load_workbook(BytesIO(resp.content)).active
        return "\n".join(str(c.value) for row in ws.iter_rows() for c in row if c.value is not None)

    # ---------- التوكيدات ----------
    def assert_refused_everywhere(self, key, subject, attachment=None):
        client = self.cl(key)
        # الاتصالات الإدارية: المرجع اللي بنقارن بيه
        self.assertIn(client.get(reverse("subjects:subject_detail", args=[subject.pk])).status_code, (403, 404),
                      "الاتصالات ما رفضتش الموضوع لـ %s" % key)

        # المتابعة: القائمة
        html = client.get(reverse("followup:list")).content.decode()
        self.assertNotIn(subject.title, html, "عنوان الموضوع ظاهر في قائمة المتابعة لـ %s" % key)
        self.assertNotIn(str(subject.internal_number), html, "رقم الموضوع ظاهر في قائمة المتابعة لـ %s" % key)

        # المتابعة: صفحة الموضوع وتصدير PDF
        self.assertIn(client.get(reverse("followup:detail", args=[subject.pk])).status_code, (403, 404),
                      "صفحة موضوع المتابعة مفتوحة لـ %s" % key)
        self.assertIn(client.get(reverse("followup:pdf", args=[subject.pk])).status_code, (403, 404),
                      "تصدير PDF من المتابعة مفتوح لـ %s" % key)

        # المتابعة: التقرير (HTML و Excel)
        rep = client.get(reverse("followup:report")).content.decode()
        self.assertNotIn(subject.title, rep, "عنوان الموضوع ظاهر في تقرير المتابعة لـ %s" % key)
        self.assertNotIn(str(subject.internal_number), rep, "رقم الموضوع ظاهر في تقرير المتابعة لـ %s" % key)
        xls = self.report_xlsx_text(key)
        self.assertNotIn(subject.title, xls, "عنوان الموضوع ظاهر في ملف Excel لـ %s" % key)
        self.assertNotIn(str(subject.internal_number), xls, "رقم الموضوع ظاهر في ملف Excel لـ %s" % key)

        # المتابعة: الصفحة الرئيسية وصندوق الإحالات
        home = client.get(reverse("followup:home"))
        self.assertEqual(home.status_code, 200)
        self.assertNotIn(subject.title, home.content.decode(), "عنوان الموضوع ظاهر في رئيسية المتابعة لـ %s" % key)
        inbox = client.get(reverse("followup:inbox")).content.decode()
        self.assertNotIn(subject.title, inbox, "عنوان الموضوع ظاهر في صندوق إحالات المتابعة لـ %s" % key)

        # المستند والمرفق المربوطين بالموضوع
        if attachment is not None:
            doc = attachment.document_version.document
            self.assertFalse(PermissionService.can_view_document(self.u[key], doc),
                             "مستند الموضوع متاح في المتابعة لـ %s" % key)
            self.assertIn(client.get(reverse("documents:attachment_download", args=[attachment.id])).status_code,
                          (403, 404), "مرفق الموضوع مفتوح للتنزيل لـ %s" % key)

    def assert_sees_everywhere(self, key, subject, attachment=None):
        client = self.cl(key)
        html = client.get(reverse("followup:list")).content.decode()
        self.assertIn(subject.title, html, "صاحب الحق ما بيشوفش الموضوع في قائمة المتابعة (%s)" % key)
        page = client.get(reverse("followup:detail", args=[subject.pk]))
        self.assertEqual(page.status_code, 200, "صاحب الحق ما بيفتحش صفحة الموضوع في المتابعة (%s)" % key)
        self.assertEqual(client.get(reverse("followup:pdf", args=[subject.pk])).status_code, 200,
                         "صاحب الحق ما بيصدّرش PDF من المتابعة (%s)" % key)
        self.assertIn(subject.title, client.get(reverse("followup:report")).content.decode(),
                      "الموضوع ناقص من تقرير المتابعة لصاحب الحق (%s)" % key)
        if attachment is not None:
            doc = attachment.document_version.document
            self.assertTrue(PermissionService.can_view_document(self.u[key], doc),
                            "مستند الموضوع مش متاح لصاحب الحق (%s)" % key)
            self.assertIn(doc.title, page.content.decode(),
                          "مستند الموضوع ناقص من صفحة المتابعة لصاحب الحق (%s)" % key)

    # ---------- الحالات ----------
    def test_confidential_subject_of_another_sector_office(self):
        """موضوع «سري» في مكتب قطاع تاني: اللي في القطاع أ ما يشوفهوش في المتابعة بأي شكل."""
        subject = self.mk("other_sector", "موضوع سري في مكتب قطاع ب", "other_sector",
                          confidentiality=self.conf_secret)
        attachment = self.add_document(subject)
        self.assert_refused_everywhere("section_head", subject, attachment)
        self.assert_refused_everywhere("general_manager", subject, attachment)
        self.assert_sees_everywhere("other_sector", subject, attachment)

    def test_subject_in_another_root_unit(self):
        """موضوع في وحدة جذر تانية بنفس القطاع: رئيس وحدة تانية ما يشوفهوش في المتابعة."""
        subject = self.mk("root2_head", "موضوع في الرئاسة التانية", "root2_head")
        attachment = self.add_document(subject)
        self.assert_refused_everywhere("section_head", subject, attachment)
        self.assert_sees_everywhere("root2_head", subject, attachment)

    def test_user_without_any_role(self):
        """مستخدم من غير أي دور: ما يشوفش موضوع زميله في نفس القسم في المتابعة."""
        subject = self.mk("colleague", "موضوع زميل في نفس القسم", "colleague")
        attachment = self.add_document(subject)
        self.assert_refused_everywhere("norole", subject, attachment)
        self.assert_sees_everywhere("colleague", subject, attachment)

    def test_explicit_deny_in_comms_also_hides_the_followup_row(self):
        """منع صريح على الموضوع في الاتصالات لازم يمنعه في المتابعة كمان."""
        subject = self.mk("colleague", "موضوع عليه منع صريح", "colleague")
        attachment = self.add_document(subject)
        self.assert_sees_everywhere("section_head", subject, attachment)
        self.assertEqual(self.cl("section_head").get(
            reverse("documents:attachment_download", args=[attachment.id])).status_code, 200,
            "مرفق الموضوع ما كانش مفتوح لرئيس القسم قبل المنع، فالاختبار مش بيقيس المنع")
        SubjectAccessGrant.objects.create(subject=subject, user=self.u["section_head"],
                                          access_type=SubjectAccessGrant.AccessType.DENY,
                                          granted_by=self.u["colleague"])
        self.assert_refused_everywhere("section_head", subject, attachment)
        self.assertEqual(self.cl("section_head").get(
            reverse("documents:attachment_download", args=[attachment.id])).status_code, 403,
            "المرفق لسه بيتنزّل بعد منع الموضوع")

    def test_explicit_grant_in_comms_also_opens_the_followup_row(self):
        """منح صريح لمستخدم من بره نطاق الموضوع: يشوفه في المتابعة زي ما بيشوفه في الاتصالات."""
        subject = self.mk("other_sector", "موضوع ممنوح لمستخدم من قطاع تاني", "other_sector")
        attachment = self.add_document(subject)
        self.assert_refused_everywhere("section_head", subject, attachment)
        SubjectAccessGrant.objects.create(subject=subject, user=self.u["section_head"],
                                          access_type=SubjectAccessGrant.AccessType.GRANT,
                                          granted_by=self.u["other_sector"])
        self.assert_sees_everywhere("section_head", subject, attachment)

    def test_denied_subject_does_not_count_as_pending_work(self):
        """منع صريح على موضوع محال: عدّادات الرئيسية ما تحسبوش، زي ما القوايم ما بتعرضوش."""
        subject = self.mk("colleague", "موضوع محال وعليه منع", "colleague")
        self.refer(subject, "colleague", "section_head")
        self.assertEqual(self.cl("section_head").get(reverse("followup:home")).context["c_pending"], 1,
                         "الإحالة النشطة ما وصلتش لعدّاد المحال إليه قبل المنع")
        self.assertEqual(self.cl("colleague").get(reverse("followup:home")).context["c_sent"], 1,
                         "الموضوع ما وصلش لعدّاد «أرسلتها» عند المحيل قبل المنع")
        for key in ("section_head", "colleague"):
            SubjectAccessGrant.objects.create(subject=subject, user=self.u[key],
                                              access_type=SubjectAccessGrant.AccessType.DENY,
                                              granted_by=self.u["other_sector"])
        home = self.cl("section_head").get(reverse("followup:home"))
        self.assertEqual(home.context["c_pending"], 0,
                         "عدّاد «بانتظار استلامك» لسه بيحسب موضوعاً ممنوعاً على المستخدم")
        self.assertEqual(self.cl("colleague").get(reverse("followup:home")).context["c_sent"], 0,
                         "عدّاد «أرسلتها» لسه بيحسب موضوعاً ممنوعاً على المستخدم")
        self.assertNotIn(subject.title, home.content.decode(),
                         "عنوان الموضوع الممنوع ظاهر في رئيسية المتابعة")
