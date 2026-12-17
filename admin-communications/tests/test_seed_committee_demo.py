"""زرع اللجان التجريبية: ثابت وأسماء معروفة، وآمن للتكرار، والقطاعات تظهر في نافذة نوع لجنة جديد."""
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import User
from committee_engine.models import Committee, CommitteeSession, SessionTopic, TopicAttachment
from organization.models import Sector


class SeedCommitteeDemoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo_data", verbosity=0)
        User.objects.filter(username="admin").update(allowed_modules="committee_engine,admin_comms")

    def counts(self):
        return (
            Committee.objects.count(),
            CommitteeSession.objects.count(),
            SessionTopic.objects.count(),
            TopicAttachment.objects.count(),
        )

    def test_seed_twice_is_idempotent_and_keeps_fixed_codes(self):
        call_command("seed_committee_demo", verbosity=0)
        first = self.counts()
        self.assertEqual(first[0], 3)   # ثلاثة أنواع
        self.assertEqual(first[1], 4)   # أربعة انعقادات
        self.assertEqual(first[2], 7)   # سبعة موضوعات
        self.assertEqual(first[3], 2)   # مرفقان صغيران
        call_command("seed_committee_demo", verbosity=0)
        self.assertEqual(self.counts(), first)
        for code in ("DEMO_PERSONNEL", "DEMO_PENALTY", "DEMO_TRAINING"):
            self.assertTrue(Committee.objects.filter(code=code).exists(), code)

    def test_seeded_decision_and_attachment_are_present(self):
        call_command("seed_committee_demo", verbosity=0)
        topic = SessionTopic.objects.get(title="نقل أ. محمود سيد إلى فرع دمنهور")
        self.assertEqual(topic.outcome, SessionTopic.Outcome.APPROVED)
        self.assertIn("الموافقة على النقل اعتباراً", topic.decision)
        self.assertEqual(topic.admin_decision_number, "412/2026")
        self.assertEqual(topic.attachments.count(), 2)
        self.assertTrue(topic.subject_id)  # مرتبط بموضوع اتصالات ثابت

    def test_sector_select_lists_real_sectors(self):
        call_command("seed_committee_demo", verbosity=0)
        client = Client(HTTP_HOST="localhost")
        client.force_login(User.objects.get(username="admin"))
        html = client.get(reverse("committee_engine:committee_list")).content.decode()
        self.assertIn('name="sector_id"', html)
        first_sector = Sector.objects.filter(is_active=True).order_by("name").first()
        self.assertIsNotNone(first_sector)
        self.assertIn(first_sector.name, html)
