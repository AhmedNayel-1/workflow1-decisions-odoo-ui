"""منح اللجان من إعدادات المستخدم: CommitteeAccess هو مصدر الرؤية لسياسة «مستخدمون محددون».

الاختبارات تثبت: بلا منح لا رؤية، وبعد منح «اطلاع» تظهر اللجنة بلا تحرير،
وبعد «تحرير» يصبح التعديل متاحاً، والسحب يعيد المنع، وقسم المنح لمدير المستخدمين فقط،
وسياسة المشاهدة قابلة للتعديل بعد الإنشاء.
"""
import tempfile
from datetime import date

from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from committee_engine import services
from committee_engine.models import Committee, CommitteeAccess, CommitteeSession


def client(username):
    c = Client(HTTP_HOST="localhost")
    c.force_login(User.objects.get(username=username))
    return c


class CommitteeGrantTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo_data", verbosity=0)
        cls.admin = User.objects.get(username="admin")
        cls.user = User.objects.get(username="transfers_emp")   # موظف عادي بلا لجان
        cls.sector_head = User.objects.get(username="hr_head")
        for name in ("admin", "transfers_emp", "hr_head"):
            User.objects.filter(username=name).update(allowed_modules="committee_engine,admin_comms")

    def make_restricted_committee(self):
        committee = services.create_committee(
            actor=self.admin, name="لجنة مقيدة", mandate="نظر الطلبات.", quorum_value=5,
            visibility=Committee.Visibility.NAMED,
        )
        session = services.create_session(
            committee=committee, actor=self.admin, number=1, year=2026, date=date(2026, 2, 2))
        return committee, session

    # ------------------------------------------------ الرؤية قبل المنح وبعده
    def test_grant_from_user_settings_grants_view_access(self):
        committee, session = self.make_restricted_committee()
        self.assertFalse(services.can_view_committee(self.user, committee))
        self.assertEqual(
            client("transfers_emp").get(
                reverse("committee_engine:session_detail", args=[session.id])).status_code, 403)

        resp = client("admin").post(reverse("accounts:users_list"), {
            "action": "grant_committee", "user_id": self.user.id,
            "committee_id": committee.id, "level": CommitteeAccess.Level.VIEW,
        })
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(services.can_view_committee(self.user, committee))
        self.assertEqual(
            client("transfers_emp").get(
                reverse("committee_engine:session_detail", args=[session.id])).status_code, 200)

    def test_view_level_does_not_manage_and_edit_level_does(self):
        committee, session = self.make_restricted_committee()
        client("admin").post(reverse("accounts:users_list"), {
            "action": "grant_committee", "user_id": self.user.id,
            "committee_id": committee.id, "level": CommitteeAccess.Level.VIEW,
        })
        self.assertTrue(services.can_view_committee(self.user, committee))
        self.assertFalse(services.can_manage_committee(self.user, committee))

        client("admin").post(reverse("accounts:users_list"), {
            "action": "grant_committee", "user_id": self.user.id,
            "committee_id": committee.id, "level": CommitteeAccess.Level.EDIT,
        })
        grant = CommitteeAccess.objects.get(committee=committee, user=self.user)
        self.assertEqual(grant.level, CommitteeAccess.Level.EDIT)
        self.assertTrue(services.can_manage_committee(self.user, committee))

    def test_revoke_removes_access(self):
        committee, session = self.make_restricted_committee()
        client("admin").post(reverse("accounts:users_list"), {
            "action": "grant_committee", "user_id": self.user.id,
            "committee_id": committee.id, "level": CommitteeAccess.Level.VIEW,
        })
        grant = CommitteeAccess.objects.get(committee=committee, user=self.user)
        client("admin").post(reverse("accounts:users_list"), {
            "action": "revoke_committee", "grant_id": grant.id,
        })
        self.assertFalse(CommitteeAccess.objects.filter(id=grant.id).exists())
        self.assertFalse(services.can_view_committee(self.user, committee))

    def test_three_levels_view_edit_manage(self):
        committee, session = self.make_restricted_committee()
        client("admin").post(reverse("accounts:users_list"), {
            "action": "grant_committee", "user_id": self.user.id,
            "committee_id": committee.id, "level": CommitteeAccess.Level.VIEW,
        })
        self.assertTrue(services.can_view_committee(self.user, committee))
        self.assertFalse(services.can_manage_committee(self.user, committee))
        self.assertFalse(services.can_edit_master(self.user, committee))

        client("admin").post(reverse("accounts:users_list"), {
            "action": "grant_committee", "user_id": self.user.id,
            "committee_id": committee.id, "level": CommitteeAccess.Level.EDIT,
        })
        self.assertTrue(services.can_manage_committee(self.user, committee))
        self.assertFalse(services.can_edit_master(self.user, committee))
        html = client("transfers_emp").get(
            reverse("committee_engine:committee_detail", args=[committee.id])).content.decode()
        self.assertNotIn("update_master", html)

        client("admin").post(reverse("accounts:users_list"), {
            "action": "grant_committee", "user_id": self.user.id,
            "committee_id": committee.id, "level": CommitteeAccess.Level.MANAGE,
        })
        self.assertTrue(services.can_edit_master(self.user, committee))
        html = client("transfers_emp").get(
            reverse("committee_engine:committee_detail", args=[committee.id])).content.decode()
        self.assertIn("update_master", html)

    def test_three_level_hints_visible_in_users_screen(self):
        self.make_restricted_committee()
        html = client("admin").get(reverse("accounts:users_list")).content.decode()
        for label in ("اطلاع", "تحرير", "تعديل"):
            self.assertIn(label, html)
        self.assertIn("يضيف ويعدّل الموضوعات والقرارات", html)

    def test_grants_section_is_for_user_managers_only(self):
        self.make_restricted_committee()
        self.assertEqual(client("transfers_emp").get(reverse("accounts:users_list")).status_code, 403)
        html = client("admin").get(reverse("accounts:users_list")).content.decode()
        self.assertIn("grant_committee", html)

    # ------------------------------------- سياسة المشاهدة قابلة للتعديل بعد الإنشاء
    def test_visibility_editable_after_creation(self):
        committee = services.create_committee(
            actor=self.admin, name="لجنة قابلة للتغيير", mandate="نظر الطلبات.", quorum_value=5)
        self.assertEqual(committee.visibility, Committee.Visibility.MEMBERS)
        resp = client("admin").post(
            reverse("committee_engine:committee_detail", args=[committee.id]), {
                "action": "update_master", "name": committee.name, "code": "",
                "mandate": committee.mandate, "quorum_kind": Committee.QuorumKind.COUNT,
                "quorum_value": "5", "is_active": "on", "visibility": Committee.Visibility.NAMED,
            })
        self.assertEqual(resp.status_code, 302)
        committee.refresh_from_db()
        self.assertEqual(committee.visibility, Committee.Visibility.NAMED)

    def test_grant_picker_label_follows_scope_flag(self):
        committee, session = self.make_restricted_committee()
        html = client("admin").get(reverse("accounts:users_list")).content.decode()
        self.assertIn("لجنة مقيدة — لجنة رقم 1 لسنة 2026", html)
        with override_settings(COMMITTEE_GRANT_LABEL_SCOPE="TYPE"):
            html = client("admin").get(reverse("accounts:users_list")).content.decode()
            self.assertNotIn("لجنة مقيدة — لجنة رقم 1 لسنة 2026", html)
            self.assertIn("لجنة مقيدة", html)
