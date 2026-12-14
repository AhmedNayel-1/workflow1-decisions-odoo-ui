"""سيناريو أحمد: المذكرة تُرفع للتأشير وتعود بالعهدة، والمستويات بينهما للاطلاع فقط.

يغطي:
1. الموظف المختص على موضوع وارد داخلي يجد من أحاله ضمن أهداف الإحالة (رد العهدة لأعلى).
2. إتمام الخطوة يعيد العهدة إلى المحيل.
3. رئيس مجلس الإدارة يجد رؤساء القطاعات والمديرين العامين كأهداف إحالة حتى لو كان
   الموضوع مسجلاً في قطاع الرئاسة (لا رؤساء قطاعات فيه).
4. المستويات الوسيطة تفتح الموضوع للاطلاع ولا تملك حق الإجراء، ومن لا صلاحية له يُرفض.
"""
from django.core.management import call_command
from django.test import TestCase

from accounts.models import User
from accounts.services import PermissionService
from organization.models import Sector
from subjects.models import Subject
from workflow.models import Referral
from workflow.services import WorkflowEngineService


class EndorsementRoundTrip(TestCase):
    @classmethod
    def setUpTestData(cls):
        with cls.captureOnCommitCallbacks(execute=True):
            call_command("seed_demo_data")

    def u(self, name):
        return User.objects.get(username=name)

    def subject(self):
        return Subject.objects.filter(applicant_name="محمد محمود علي").first()

    def _incoming_chain(self):
        """موضوع وارد داخلي من رئيس المجلس نزل: رئيس القطاع -> المدير العام -> المشرف -> المختص."""
        s = self.subject()
        s.origin_type = Subject.OriginType.INTERNAL
        s.direction = "IN"
        s.current_owner = self.u("transfers_emp")
        s.save(update_fields=["origin_type", "direction", "current_owner"])
        WorkflowEngineService.create_referral(
            subject=s, referred_by=self.u("chairman"), routing_mode=Referral.RoutingMode.DIRECT,
            purpose=Referral.Purpose.FOR_EXECUTION, target_users=[self.u("hr_head")], enforce_hierarchy=False,
        )
        WorkflowEngineService.create_referral(
            subject=s, referred_by=self.u("hr_head"), routing_mode=Referral.RoutingMode.DIRECT,
            purpose=Referral.Purpose.FOR_EXECUTION, target_users=[self.u("personnel_gm")], enforce_hierarchy=False,
        )
        WorkflowEngineService.create_referral(
            subject=s, referred_by=self.u("personnel_gm"), routing_mode=Referral.RoutingMode.DIRECT,
            purpose=Referral.Purpose.FOR_EXECUTION, target_users=[self.u("transfers_sup")], enforce_hierarchy=False,
        )
        ref = WorkflowEngineService.create_referral(
            subject=s, referred_by=self.u("transfers_sup"), routing_mode=Referral.RoutingMode.DIRECT,
            purpose=Referral.Purpose.FOR_EXECUTION, target_users=[self.u("transfers_emp")], enforce_hierarchy=False,
        )
        # المستويات العليا أنهت خطواتها، فلم يبق على الموضوع إلا المختص
        for referrer_ref, who in (
            (Referral.objects.filter(subject=s, referred_by=self.u("chairman")).first(), "hr_head"),
            (Referral.objects.filter(subject=s, referred_by=self.u("hr_head")).first(), "personnel_gm"),
            (Referral.objects.filter(subject=s, referred_by=self.u("personnel_gm")).first(), "transfers_sup"),
        ):
            item = referrer_ref.recipients.get(target_user=self.u(who))
            WorkflowEngineService.acknowledge_or_complete_recipient(
                recipient_item=item, user=self.u(who), response_notes="تمت المراجعة", complete=True,
            )
        s.refresh_from_db()
        s.current_owner = self.u("transfers_emp")
        s.save(update_fields=["current_owner"])
        return s, ref

    def test_specialist_finds_referrer_as_target_on_incoming_subject(self):
        s, _ref = self._incoming_chain()
        targets = set(PermissionService.get_allowed_referral_targets(self.u("transfers_emp"), s).values_list("username", flat=True))
        self.assertIn("transfers_sup", targets, "المختص لازم يقدر يرفع الموضوع لمن أحاله للتأشير")
        self.assertIn("chairman", targets, "سلسلة الرفع تصل لرئيس المجلس")
        self.assertNotIn("penalties_emp", targets, "لا توجيه جانبي لموظف قسم آخر")

    def test_completing_step_returns_custody_to_referrer(self):
        s, ref = self._incoming_chain()
        item = ref.recipients.get(target_user=self.u("transfers_emp"))
        WorkflowEngineService.acknowledge_or_complete_recipient(
            recipient_item=item, user=self.u("transfers_emp"), response_notes="تمت المراجعة", complete=True,
        )
        s.refresh_from_db()
        self.assertEqual(s.current_owner, self.u("transfers_sup"), "العهدة ترجع للمحيل بعد إتمام الخطوة")

    def test_chairman_can_refer_to_sector_head_when_subject_sits_in_board_sector(self):
        s = self.subject()
        s.sector = Sector.objects.get(code="BOARD")
        s.origin_type = Subject.OriginType.INTERNAL
        s.direction = "IN"
        s.save(update_fields=["sector", "origin_type", "direction"])
        targets = set(PermissionService.get_allowed_referral_targets(self.u("chairman"), s).values_list("username", flat=True))
        self.assertIn("hr_head", targets, "رئيس المجلس يوجه لرئيس قطاع الموارد البشرية")
        self.assertIn("personnel_gm", targets)
        units = set(PermissionService.get_allowed_referral_units(self.u("chairman"), s).values_list("code", flat=True))
        self.assertTrue(units, "شجرة التوجيه لازم تحتوي وحدات عليها مستخدمون")

    def test_levels_in_between_view_only_and_outsider_refused(self):
        s, _ref = self._incoming_chain()
        for name in ("hr_head", "personnel_gm", "transfers_sup"):
            self.assertTrue(PermissionService.can_view_subject(self.u(name), s), f"{name} يطلع على الموضوع")
        # المستويان الوسيطان بلا خطوة نشطة: اطلاع بلا إجراء
        for name in ("personnel_gm", "transfers_sup"):
            self.assertFalse(PermissionService.can_act_on_subject(self.u(name), s), f"{name} لا يعمل على الموضوع")
        self.assertFalse(PermissionService.can_view_subject(self.u("settlements_emp"), s), "موظف قسم آخر يُرفض")
        self.assertFalse(PermissionService.can_view_subject(self.u("housing_emp"), s), "قطاع آخر يُرفض")
