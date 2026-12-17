"""فصل القرار الإداري عن قرار اللجنة.

قرار اللجنة يُسجَّل في نافذة الموضوع. القرار الإداري تسجيل مستقل واختياري: قد يصدر
بناءً على قرار اللجنة، وقد لا يصدر، وحالته الافتراضية «لم يصدر».
"""
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from committee_engine import services
from committee_engine.models import SessionTopic
from subjects.models import Subject

from .test_committee_engine import CommitteeEngineBase, client


def pdf_file(name="admin-decision.pdf"):
    return SimpleUploadedFile(name, b"%PDF-1.4\n" + b"0" * 64, content_type="application/pdf")


class AdminDecisionSeparateTests(CommitteeEngineBase):
    def setUp(self):
        self.committee = self.make_master()
        self.session = self.make_session(self.committee)
        self.topic = self.make_topic(self.session)
        self.c = client("admin")

    def session_url(self):
        return reverse("committee_engine:session_detail", args=[self.session.id])

    def approve(self):
        self.c.post(self.session_url(), {
            "action": "save_topic", "topic_id": self.topic.id,
            "outcome": SessionTopic.Outcome.APPROVED,
            "decision": "الموافقة على النقل اعتباراً من 01-01-2027.",
        })
        self.topic.refresh_from_db()

    def test_committee_decision_alone_leaves_admin_decision_unissued(self):
        self.approve()
        self.assertEqual(self.topic.outcome, SessionTopic.Outcome.APPROVED)
        self.assertFalse(self.topic.has_admin_decision)
        self.assertEqual(self.topic.admin_decision_state, "لم يصدر")
        html = self.c.get(self.session_url()).content.decode()
        self.assertIn("القرار الإداري: لم يصدر", html)

    def test_admin_decision_saved_as_separate_record(self):
        self.approve()
        resp = self.c.post(self.session_url(), {
            "action": "save_admin_decision", "topic_id": self.topic.id,
            "admin_decision_number": "412/2026",
            "admin_decision_date": "2026-12-20",
            "admin_decision_note": "صدر بعد اعتماد الميزانية.",
            "admin_decision_file": pdf_file(),
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp["Location"], f"{self.session_url()}?open_admin={self.topic.id}")
        self.topic.refresh_from_db()
        self.assertEqual(self.topic.admin_decision_number, "412/2026")
        self.assertEqual(str(self.topic.admin_decision_date), "2026-12-20")
        self.assertEqual(self.topic.admin_decision_note, "صدر بعد اعتماد الميزانية.")
        self.assertTrue(self.topic.admin_decision_file)
        # قرار اللجنة لم يتغير
        self.assertEqual(self.topic.decision, "الموافقة على النقل اعتباراً من 01-01-2027.")
        html = self.c.get(resp["Location"]).content.decode()
        self.assertIn(f'class="overlay open" id="topic-admin-{self.topic.id}"', html)
        self.assertIn("412/2026", html)

    def test_admin_decision_can_go_back_to_unissued(self):
        self.approve()
        services.set_admin_decision(topic=self.topic, actor=self.admin, number="412/2026")
        self.c.post(self.session_url(), {
            "action": "clear_admin_decision", "topic_id": self.topic.id,
        })
        self.topic.refresh_from_db()
        self.assertFalse(self.topic.has_admin_decision)
        self.assertEqual(self.topic.admin_decision_number, "")

    def test_admin_decision_needs_committee_approval(self):
        resp = self.c.post(self.session_url(), {
            "action": "save_admin_decision", "topic_id": self.topic.id,
            "admin_decision_number": "99/2026",
        }, follow=True)
        self.topic.refresh_from_db()
        self.assertEqual(self.topic.admin_decision_number, "")
        self.assertIn("القرار الإداري يُسجَّل للموضوعات التي وافقت عليها اللجنة فقط",
                      resp.content.decode())

    def test_admin_decision_file_access_follows_committee_permission(self):
        self.approve()
        services.set_admin_decision(topic=self.topic, actor=self.admin, number="412/2026")
        services.save_admin_decision_file(topic=self.topic, actor=self.admin,
                                          uploaded_file=pdf_file())
        services.add_member(committee=self.committee, user=self.member, actor=self.admin)
        url = reverse("committee_engine:admin_decision_file", args=[self.topic.id])
        self.assertEqual(client("hr_sec").get(url).status_code, 200)
        self.assertEqual(client("transfers_emp").get(url).status_code, 403)

    def test_subject_page_shows_admin_decision_only_when_issued(self):
        subject = Subject.objects.first()
        self.approve()
        services.link_topic_subject(topic=self.topic, actor=self.admin, subject=subject, memo=None)
        url = reverse("subjects:subject_detail", args=[subject.id])
        before = self.c.get(url).content.decode()
        self.assertIn("قرار اللجنة", before)
        self.assertNotIn("القرار الإداري", before.split("committee-decisions")[1].split("</section>")[0])

        services.set_admin_decision(topic=self.topic, actor=self.admin, number="412/2026",
                                    date=self.topic.admin_decision_date)
        after = self.c.get(url).content.decode()
        block = after.split("committee-decisions")[1].split("</section>")[0]
        self.assertIn("القرار الإداري", block)
        self.assertIn("412/2026", block)

    def test_close_checklist_does_not_require_admin_decision(self):
        self.approve()
        labels = [i["label"] for i in services.close_checklist(self.session)]
        self.assertFalse([l for l in labels if "قرار إداري" in l])

    def test_print_shows_both_separately(self):
        self.approve()
        services.set_admin_decision(topic=self.topic, actor=self.admin, number="412/2026")
        html = self.c.get(reverse("committee_engine:session_print", args=[self.session.id])).content.decode()
        self.assertIn("قرار اللجنة", html)
        self.assertIn("القرار الإداري", html)
        self.assertIn("412/2026", html)
