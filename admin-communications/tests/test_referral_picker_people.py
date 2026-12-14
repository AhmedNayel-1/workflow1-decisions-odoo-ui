"""شاشة الإحالة: تُظهر الأشخاص المسموح التوجيه إليهم حتى لو لم تكن وحدتهم قابلة للاختيار.

الحالة: مشرف قسم يجوز له التوجيه لموظف مختص بعينه دون أن تكون الوحدة كلها هدفاً.
الاختبار يفشل لو حُذف الموظف من الشجرة لأن وحدته ليست في قائمة الوحدات المسموحة،
ويتأكد أيضاً أن من لا صلاحية له لا يظهر.
"""
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import User
from accounts.services import PermissionService
from subjects.models import Subject
from workflow.models import Referral
from workflow.services import WorkflowEngineService


class ReferralPickerShowsAllowedPeople(TestCase):
    @classmethod
    def setUpTestData(cls):
        with cls.captureOnCommitCallbacks(execute=True):
            call_command("seed_demo_data")

    def u(self, name):
        return User.objects.get(username=name)

    def setUp(self):
        self.subject = Subject.objects.filter(applicant_name="محمد محمود علي").first()
        # موضوع سري في عهدة مشرف قسم الجزاءات، والمختص وحده هدف إحالة مسموح
        self.subject.confidentiality = self.subject.confidentiality.__class__.objects.get(code="NORMAL")
        self.subject.origin_type = Subject.OriginType.INTERNAL
        self.subject.direction = "IN"
        self.subject.current_owner = self.u("penalties_sup")
        self.subject.save(update_fields=["confidentiality", "origin_type", "direction", "current_owner"])
        WorkflowEngineService.create_referral(
            subject=self.subject, referred_by=self.u("personnel_gm"), routing_mode=Referral.RoutingMode.DIRECT,
            purpose=Referral.Purpose.FOR_EXECUTION, target_users=[self.u("penalties_sup")], enforce_hierarchy=False,
        )

    def test_supervisor_sees_his_specialist_even_when_no_unit_is_allowed(self):
        sup = self.u("penalties_sup")
        allowed = set(PermissionService.get_allowed_referral_targets(sup, self.subject).values_list("username", flat=True))
        self.assertIn("penalties_emp", allowed)
        allowed_units = PermissionService.get_allowed_referral_units(sup, self.subject)
        self.assertFalse(allowed_units.filter(code="UNIT_PENALTIES").exists(), "الوحدة كلها ليست هدفاً في هذه الحالة")

        c = Client()
        c.force_login(sup)
        resp = c.get(reverse("workflow:referral_create", args=[self.subject.id]))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode()
        emp = self.u("penalties_emp")
        self.assertIn(f'name="target_user_ids" value="{emp.id}"', html,
                      "المختص لازم يظهر في شاشة الإحالة رغم أن وحدته غير قابلة للاختيار")
        outsider = self.u("settlements_emp")
        self.assertNotIn(f'name="target_user_ids" value="{outsider.id}"', html,
                         "من لا صلاحية له لا يظهر في الشجرة")
