"""قفل صفوف المستلمين: Postgres يرفض FOR UPDATE على الجانب الأيمن من LEFT OUTER JOIN.

الخطأ الذي وقع على المعاينة في 9 ديسمبر:
NotSupportedError: FOR UPDATE cannot be applied to the nullable side of an outer join
وسببه select_for_update مع select_related على target_user / target_unit، وهما حقلان قد يكونان فارغين.
"""
from django.core.management import call_command
from django.test import TestCase

from accounts.models import User
from subjects.models import Subject
from workflow.models import ReferralRecipient
from workflow.services import WorkflowEngineService, _lock_recipients


class RecipientLockQuerysetTests(TestCase):
    def test_lock_uses_for_update_of_self(self):
        qs = _lock_recipients(ReferralRecipient.objects.all(), "target_user", "target_unit")
        self.assertTrue(qs.query.select_for_update)
        self.assertEqual(tuple(qs.query.select_for_update_of), ("self",))

    def test_lock_query_joins_nullable_targets(self):
        # الحالة التي كانت تُفشل Postgres: ربط خارجي على حقول فارغة
        sql = str(_lock_recipients(ReferralRecipient.objects.all(), "target_user", "target_unit").query)
        self.assertIn("LEFT OUTER JOIN", sql)


class WithdrawReferralLockTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with cls.captureOnCommitCallbacks(execute=True):
            call_command("seed_demo_data")

    def u(self, n):
        return User.objects.get(username=n)

    def test_withdraw_referral_works_with_locked_recipients(self):
        s = Subject.objects.filter(applicant_name="محمد محمود علي").first()
        ref = WorkflowEngineService.create_referral(
            subject=s,
            referred_by=self.u("chairman"),
            routing_mode="DIRECT",
            purpose="FOR_EXECUTION",
            target_users=[self.u("hr_head")],
            enforce_hierarchy=False,
        )
        WorkflowEngineService.withdraw_referral(referral=ref, user=self.u("chairman"), reason="اختبار السحب")
        ref.refresh_from_db()
        self.assertTrue(ref.is_withdrawn)
        self.assertFalse(ref.recipients.filter(is_active_step=True).exists())
