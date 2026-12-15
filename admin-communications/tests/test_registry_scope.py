"""السجل الإداري ما يعرضش موضوعاً لمستخدم ممنوع منه في الاتصالات الإدارية.

التسجيل التلقائي بيفتح صف معالجة في السجل لكل موضوع اتصالات، فالاختبارات دي بتتأكد إن الصف
اللي اتفتح لوحده ما بيفتحش باباً جانبي: نفس المستخدم اللي بيترفض من الموضوع في الاتصالات
بيترفض كمان من عنوانه في قائمة السجل، ومن عدّاداته، ومن صفحة التفاصيل، ومن مرفقاته.

البيانات وهمية بالكامل (tests.docarchive_fixture): قطاعين، هيكل أربع طبقات، ومستخدم بدون دور.
"""
import tempfile
from datetime import date
from pathlib import Path

from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import Role, User, UserRoleAssignment
from adminlog.models import ActionType, LogAction, LogFile, State
from adminlog.visibility import visible_records
from core.models import ConfidentialityLevel, PriorityLevel, TransactionType
from organization.models import Employee, OrgUnit, OrgUnitType
from subjects.models import SubjectAccessGrant
from subjects.write_service import ADMIN_COMMS, SubjectWriteService
from tests.docarchive_fixture import build

VAULT = tempfile.mkdtemp()


@override_settings(SECURE_STORAGE_ROOT=VAULT)
class RegistryScopeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.u, cls.units = build()
        unit_type = OrgUnitType.objects.get(code="T")
        sector_a = cls.units["employee"].sector

        # وحدة جذر تانية جوه نفس القطاع، ومعاها رئيس وحدة (SUPERVISOR)
        cls.root2 = OrgUnit.objects.create(code="HQ2", name="رئاسة ثانية", unit_type=unit_type, sector=sector_a)
        emp = Employee.objects.create(employee_number="root2_head", full_name="رئيس رئاسة ثانية",
                                      job_title="رئيس", current_unit=cls.root2)
        cls.root2_user = User.objects.create_user(username="root2_head", password="pw", employee=emp)
        role, _ = Role.objects.get_or_create(code="SUPERVISOR", defaults={"name": "SUPERVISOR"})
        UserRoleAssignment.objects.create(user=cls.root2_user, role=role, org_unit=cls.root2)
        cls.u["root2_head"] = cls.root2_user
        cls.units["root2_head"] = cls.root2
        # رئيس القسم ومدير الإدارة بأدوارهم الحقيقية: دول اللي المفروض يشوفوا موضوعات وحدتهم
        UserRoleAssignment.objects.create(user=cls.u["section_head"], role=role, org_unit=cls.units["section_head"])
        UserRoleAssignment.objects.create(user=cls.u["dept_head"], role=role, org_unit=cls.units["dept_head"])

        # مستخدم بدون أي دور
        emp2 = Employee.objects.create(employee_number="norole", full_name="بدون دور", job_title="موظف",
                                       current_unit=cls.units["employee"])
        cls.norole = User.objects.create_user(username="norole", password="pw", employee=emp2)
        cls.u["norole"] = cls.norole

        cls.tx, _ = TransactionType.objects.get_or_create(code="REG_SCOPE_TX", defaults={"name": "طلب", "is_active": True})
        cls.conf_secret, _ = ConfidentialityLevel.objects.get_or_create(
            code="CONFIDENTIAL", defaults={"name": "سري", "rank": 2, "overrides_hierarchy": False})
        cls.conf_normal, _ = ConfidentialityLevel.objects.get_or_create(
            code="NORMAL", defaults={"name": "عادي", "rank": 1, "overrides_hierarchy": False})
        cls.prio, _ = PriorityLevel.objects.get_or_create(
            code="NORMAL", defaults={"name": "عادي", "rank": 1, "sla_days": 7})
        cls.state, _ = State.objects.get_or_create(name="جديد", defaults={"sort": 1, "is_active": True})
        cls.atype, _ = ActionType.objects.get_or_create(name="تسجيل", defaults={"sort": 1, "is_active": True})

    # ---------- أدوات ----------
    def cl(self, key):
        client = Client()
        client.login(username=self.u[key].username, password="pw")
        return client

    def mk(self, actor_key, title, unit_key, confidentiality=None):
        """موضوع اتصالات حقيقي؛ التسجيل التلقائي بيفتح له صف في السجل."""
        actor = self.u[actor_key]
        unit = self.units[unit_key]
        subject = SubjectWriteService.create_subject(
            app=ADMIN_COMMS, actor=actor, title=title, transaction_type=self.tx,
            sector=unit.sector, org_unit=unit, confidentiality=confidentiality or self.conf_normal,
            priority=self.prio, current_owner=actor,
        )
        self.assertTrue(hasattr(subject, "adminlog_record"), "التسجيل التلقائي ما فتحش صف في السجل")
        return subject

    def add_file(self, subject, name="مستند-سري.pdf"):
        record = subject.adminlog_record
        action = LogAction.objects.create(record=record, action_type=self.atype, state=self.state, note="",
                                          action_date=date.today(), created_by=subject.created_by)
        rel = "scope/%s.pdf" % record.pk
        path = Path(VAULT) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"%PDF-1.4\n%%EOF\n")
        return LogFile.objects.create(action=action, original_filename=name, stored_relative_path=rel,
                                      mime_type="application/pdf", file_size=path.stat().st_size,
                                      sha256_hash="0" * 64)

    def assert_refused_everywhere(self, key, subject, attachment=None):
        client = self.cl(key)
        user = self.u[key]
        # الاتصالات الإدارية: الصفحة نفسها مرفوضة والقائمة ما فيهاش العنوان
        self.assertIn(client.get(reverse("subjects:subject_detail", args=[subject.pk])).status_code, (403, 404),
                      "الاتصالات ما رفضتش الموضوع لـ %s" % key)
        self.assertNotIn(subject.title, client.get(reverse("subjects:subject_list")).content.decode(),
                         "الموضوع ظاهر في قائمة الاتصالات لـ %s" % key)
        # السجل: الاستعلام، القائمة (العنوان والعدادات)، التفاصيل، المرفقات
        self.assertFalse(visible_records(user).filter(pk=subject.pk).exists(),
                         "صف السجل داخل في visible_records لـ %s" % key)
        browse = client.get(reverse("adminlog:browse")).content.decode()
        self.assertNotIn(subject.title, browse, "عنوان الموضوع ظاهر في قائمة السجل لـ %s" % key)
        self.assertNotIn(str(subject.internal_number), browse,
                         "رقم الموضوع ظاهر في قائمة السجل لـ %s" % key)
        self.assertEqual(client.get(reverse("adminlog:detail", args=[subject.pk])).status_code, 404,
                         "صفحة تفاصيل السجل مفتوحة لـ %s" % key)
        if attachment is not None:
            self.assertEqual(client.get(reverse("adminlog:file", args=[attachment.pk])).status_code, 404,
                             "مرفق السجل مفتوح لـ %s" % key)

    def assert_sees_both(self, key, subject, attachment=None):
        client = self.cl(key)
        self.assertTrue(visible_records(self.u[key]).filter(pk=subject.pk).exists(),
                        "صاحب الحق ما بيشوفش صف السجل (%s)" % key)
        self.assertEqual(client.get(reverse("adminlog:detail", args=[subject.pk])).status_code, 200)
        self.assertEqual(client.get(reverse("subjects:subject_detail", args=[subject.pk])).status_code, 200)
        if attachment is not None:
            self.assertEqual(client.get(reverse("adminlog:file", args=[attachment.pk])).status_code, 200)

    # ---------- الحالات ----------
    def test_confidential_subject_of_another_sector_office(self):
        """موضوع «سري» في مكتب قطاع تاني: اللي في القطاع أ ما يشوفهوش في السجل بأي شكل."""
        subject = self.mk("other_sector", "موضوع سري في مكتب قطاع ب", "other_sector",
                          confidentiality=self.conf_secret)
        attachment = self.add_file(subject)
        self.assert_refused_everywhere("section_head", subject, attachment)
        self.assert_refused_everywhere("general_manager", subject, attachment)
        # صاحب الموضوع نفسه لازم يشوفه، وإلا الاختبار بيمر لأن كل حاجة مقفولة
        self.assert_sees_both("other_sector", subject, attachment)

    def test_subject_in_another_root_unit(self):
        """موضوع في وحدة جذر تانية بنفس القطاع: رئيس وحدة تانية ما يشوفهوش."""
        subject = self.mk("root2_head", "موضوع في الرئاسة التانية", "root2_head")
        attachment = self.add_file(subject)
        self.assert_refused_everywhere("section_head", subject, attachment)
        self.assert_sees_both("root2_head", subject, attachment)

    def test_user_without_any_role(self):
        """مستخدم من غير أي دور: ما يشوفش موضوع زميله في نفس القسم."""
        subject = self.mk("colleague", "موضوع زميل في نفس القسم", "colleague")
        attachment = self.add_file(subject)
        self.assert_refused_everywhere("norole", subject, attachment)
        self.assert_sees_both("colleague", subject, attachment)

    def test_explicit_deny_in_comms_also_hides_the_registry_row(self):
        """منع صريح على الموضوع في الاتصالات لازم يمنعه في السجل كمان."""
        subject = self.mk("colleague", "موضوع عليه منع صريح", "colleague")
        attachment = self.add_file(subject)
        # رئيس القسم بيشوف موضوع قسمه في الحالتين قبل المنع
        self.assert_sees_both("section_head", subject, attachment)
        SubjectAccessGrant.objects.create(subject=subject, user=self.u["section_head"],
                                          access_type=SubjectAccessGrant.AccessType.DENY,
                                          granted_by=self.u["colleague"])
        self.assert_refused_everywhere("section_head", subject, attachment)

    def test_explicit_grant_in_comms_also_opens_the_registry_row(self):
        """منح صريح لمستخدم من بره نطاق الموضوع: يشوفه في السجل زي ما بيشوفه في الاتصالات."""
        subject = self.mk("other_sector", "موضوع ممنوح لمستخدم من قطاع تاني", "other_sector")
        attachment = self.add_file(subject)
        self.assert_refused_everywhere("section_head", subject, attachment)
        SubjectAccessGrant.objects.create(subject=subject, user=self.u["section_head"],
                                          access_type=SubjectAccessGrant.AccessType.GRANT,
                                          granted_by=self.u["other_sector"])
        self.assert_sees_both("section_head", subject, attachment)


class NewCommsSubjectInRegistryTests(TestCase):
    """موضوع جديد في الاتصالات (سجّلته السكرتارية لرئيس القسم) لازم يظهر في السجل لصاحب الصلاحية.

    نفس شكل الحالة الواقعية: موضوع وارد سجّلته السكرتارية لرئيس القسم، والتسجيل التلقائي فتح له صف
    معالجة في السجل. الاختبار بيتأكد إن الصف ظاهر بعنوانه ورقمه في قائمة السجل لصاحب الصلاحية،
    وإن صفحته بتفتح، وإنه مش ظاهر لمستخدم مش من حقه.
    """

    @classmethod
    def setUpTestData(cls):
        cls.u, cls.units = build()
        cls.tx, _ = TransactionType.objects.get_or_create(code="REG_NEW_TX", defaults={"name": "طلب", "is_active": True})
        cls.conf, _ = ConfidentialityLevel.objects.get_or_create(
            code="NORMAL", defaults={"name": "عادي", "rank": 1, "overrides_hierarchy": False})
        cls.prio, _ = PriorityLevel.objects.get_or_create(
            code="NORMAL", defaults={"name": "عادي", "rank": 1, "sla_days": 7})
        cls.state, _ = State.objects.get_or_create(name="جديد", defaults={"sort": 1, "is_active": True})
        cls.atype, _ = ActionType.objects.get_or_create(name="تسجيل", defaults={"sort": 1, "is_active": True})

    def cl(self, key):
        client = Client()
        client.login(username=self.u[key].username, password="pw")
        return client

    def test_new_comms_subject_appears_in_registry_for_permitted_user(self):
        secretary = self.u["secretary"]
        owner = self.u["section_head"]
        unit = self.units["secretary"]
        subject = SubjectWriteService.create_subject(
            app=ADMIN_COMMS, actor=secretary, title="طلب نقل سجّلته السكرتارية لرئيس القسم",
            transaction_type=self.tx, sector=unit.sector, org_unit=unit,
            confidentiality=self.conf, priority=self.prio, current_owner=owner,
        )
        self.assertTrue(hasattr(subject, "adminlog_record"), "التسجيل التلقائي ما فتحش صف في السجل")

        # صاحب الصلاحية (المسؤول الحالي): القائمة والتفاصيل والاستعلام
        client = self.cl("section_head")
        browse = client.get(reverse("adminlog:browse")).content.decode()
        self.assertIn(subject.title, browse, "الموضوع الجديد مش ظاهر في قائمة السجل لصاحب الصلاحية")
        detail = client.get(reverse("adminlog:detail", args=[subject.pk]))
        self.assertEqual(detail.status_code, 200, "صفحة تفاصيل الموضوع الجديد مش بتفتح في السجل لصاحب الصلاحية")
        self.assertIn(str(subject.internal_number), detail.content.decode(),
                      "رقم الموضوع الجديد مش ظاهر في صفحة تفاصيله بالسجل")
        self.assertTrue(visible_records(owner).filter(pk=subject.pk).exists(),
                        "صف الموضوع الجديد مش داخل في visible_records لصاحب الصلاحية")

        # السكرتارية اللي سجّلته: تشوفه برضه
        sec_browse = self.cl("secretary").get(reverse("adminlog:browse")).content.decode()
        self.assertIn(subject.title, sec_browse, "الموضوع الجديد مش ظاهر في السجل لمن سجّله")

        # موظف بدون دور في نفس القسم، ومستخدم من قطاع تاني: ما يشوفهوش
        for key in ("employee", "other_sector"):
            other = self.cl(key).get(reverse("adminlog:browse")).content.decode()
            self.assertNotIn(subject.title, other,
                             "الموضوع الجديد ظاهر في السجل لـ %s وهو مش من حقه" % key)
