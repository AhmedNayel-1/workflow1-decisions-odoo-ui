"""تطبيق اللجان (committee_engine) على الموديل الثلاثي: ماستر اللجنة ← الانعقاد ← الموضوعات
والقرارات، مع القرار الإداري للموضوعات الموافق عليها."""
import tempfile
from datetime import date

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from core.app_registry import APPS
from core.models import ConfidentialityLevel, PriorityLevel, TransactionType
from organization.models import OrgUnit, Sector
from subjects.models import Subject, SubjectAccessGrant

from committee_engine import services
from committee_engine.models import (
    Committee,
    CommitteeAccess,
    CommitteeMember,
    CommitteeSession,
    SessionTopic,
)


def client(username):
    c = Client(HTTP_HOST="localhost")
    c.force_login(User.objects.get(username=username))
    return c


def allow(username, modules="committee_engine"):
    User.objects.filter(username=username).update(allowed_modules=modules)


def image_file(name="decision.png"):
    return SimpleUploadedFile(name, b"\x89PNG\r\n\x1a\n" + b"0" * 64, content_type="image/png")


def _d(iso: str) -> str:
    """التاريخ كما يظهر في محدد الانعقاد: يوم-شهر-سنة، معزولاً باتجاه LTR داخل سطر عربي."""
    year, month, day = iso.split("-")
    return f"\u2066{day}-{month}-{year}\u2069"


@override_settings(MEDIA_ROOT=tempfile.mkdtemp(prefix="committee-media-"))

class CommitteeEngineBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo_data", verbosity=0)
        cls.admin = User.objects.get(username="admin")
        cls.member = User.objects.get(username="hr_sec")
        cls.outsider = User.objects.get(username="transfers_emp")
        cls.sector_head = User.objects.get(username="hr_head")
        for name in ("admin", "hr_sec", "transfers_emp", "hr_head"):
            allow(name)

    def make_master(self, **kw):
        fields = dict(
            name=kw.pop("name", "لجنة شئون العاملين"),
            code=kw.pop("code", None),
            mandate=kw.pop("mandate", "نظر طلبات العلاوات والترقيات والنقل."),
            quorum_kind=kw.pop("quorum_kind", Committee.QuorumKind.COUNT),
            quorum_value=kw.pop("quorum_value", 5),
        )
        fields.update(kw)
        return services.create_committee(actor=self.admin, **fields)

    def make_session(self, committee, number=5, year=2026, day=date(2026, 12, 1)):
        return services.create_session(
            committee=committee, actor=self.admin, number=number, year=year, date=day,
        )

    def make_open_session(self, committee, day=date(2026, 12, 1)):
        """انعقاد جديد مفتوح بلا رقم — الشكل الافتراضي الذي يبدأ به العمل."""
        return services.create_session(committee=committee, actor=self.admin, date=day)

    def make_topic(self, session, title="نقل موظف إلى فرع دمنهور", **kw):
        return services.create_topic(session=session, actor=self.admin, title=title, **kw)


class MasterTests(CommitteeEngineBase):
    def test_master_created_from_screen_with_quorum_and_mandate(self):
        resp = client("admin").post(reverse("committee_engine:committee_list"), {
            "name": "لجنة شئون العاملين", "code": "PERSONNEL", "mandate": "نظر العلاوات.",
            "quorum_kind": Committee.QuorumKind.COUNT, "quorum_value": "5",
        })
        self.assertEqual(resp.status_code, 302)
        committee = Committee.objects.get(code="PERSONNEL")
        self.assertEqual(committee.name, "لجنة شئون العاملين")
        self.assertEqual(committee.quorum_display, "5 أعضاء")
        self.assertTrue(committee.is_active)

    def test_quorum_percent_display(self):
        committee = self.make_master(quorum_kind=Committee.QuorumKind.PERCENT, quorum_value=50)
        self.assertEqual(committee.quorum_display, "50% من الأعضاء")

    def test_duplicate_code_rejected(self):
        self.make_master(code="PERSONNEL")
        resp = client("admin").post(reverse("committee_engine:committee_list"), {
            "name": "لجنة أخرى", "code": "PERSONNEL",
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Committee.objects.filter(code="PERSONNEL").count(), 1)

    def test_master_editable_after_session_closed(self):
        committee = self.make_master()
        session = self.make_session(committee)
        services.hold_session(session=session, actor=self.admin)
        services.close_session(session=session, actor=self.admin)

        client("admin").post(reverse("committee_engine:committee_detail", args=[committee.id]), {
            "action": "update_master", "name": "لجنة شئون العاملين (معدلة)",
            "mandate": "اختصاصات محدثة.", "quorum_kind": Committee.QuorumKind.PERCENT,
            "quorum_value": "60", "is_active": "on",
        })
        committee.refresh_from_db()
        self.assertEqual(committee.name, "لجنة شئون العاملين (معدلة)")
        self.assertEqual(committee.quorum_display, "60% من الأعضاء")
        # التشكيل والنصاب يُقرآن من الماستر: الانعقاد المقفل يعرض القيمة الجديدة
        session.refresh_from_db()
        self.assertEqual(session.committee.quorum_display, "60% من الأعضاء")

    def test_members_added_and_removed_after_closing(self):
        committee = self.make_master()
        session = self.make_session(committee)
        services.hold_session(session=session, actor=self.admin)
        services.close_session(session=session, actor=self.admin)
        services.add_member(committee=committee, user=self.member, actor=self.admin,
                            role=CommitteeMember.Role.SECRETARY)
        self.assertEqual(committee.members.count(), 1)
        seat = committee.members.first()
        services.remove_member(seat=seat, actor=self.admin)
        self.assertEqual(committee.members.count(), 0)

    def test_same_member_not_added_twice(self):
        committee = self.make_master()
        services.add_member(committee=committee, user=self.member, actor=self.admin)
        with self.assertRaises(ValueError):
            services.add_member(committee=committee, user=self.member, actor=self.admin)

    def test_non_manager_cannot_create_master(self):
        resp = client("transfers_emp").post(reverse("committee_engine:committee_list"), {
            "name": "لجنة بلا صلاحية",
        })
        self.assertEqual(resp.status_code, 403)
        self.assertFalse(Committee.objects.filter(name="لجنة بلا صلاحية").exists())


class SessionTests(CommitteeEngineBase):
    def setUp(self):
        self.committee = self.make_master()

    def test_session_opens_without_number(self):
        session = self.make_open_session(self.committee)
        self.assertIsNone(session.number)
        self.assertIsNone(session.year)
        self.assertFalse(session.has_number)
        self.assertEqual(session.status, CommitteeSession.Status.OPEN)
        self.assertEqual(session.title, "لجنة جديدة بلا رقم")
        self.assertEqual(session.title_with_date, f"لجنة جديدة بلا رقم بتاريخ {_d('2026-12-01')}")
        undated = services.create_session(committee=self.committee, actor=self.admin)
        self.assertIn("التاريخ لم يُحدَّد", undated.title_with_date)

    def test_topics_prepared_before_numbering(self):
        session = self.make_open_session(self.committee)
        topic = self.make_topic(session, title="نقل موظف إلى فرع دمنهور")
        self.assertEqual(session.topics.count(), 1)
        self.assertEqual(topic.session_id, session.id)

    def test_number_given_after_meeting_and_after_closing(self):
        session = self.make_open_session(self.committee)
        services.hold_session(session=session, actor=self.admin)
        services.assign_session_number(session=session, actor=self.admin, number=5, year=2026,
                                       date=date(2026, 12, 1))
        session.refresh_from_db()
        self.assertEqual(session.title_with_date, f"لجنة رقم 5 لسنة 2026 بتاريخ {_d('2026-12-01')}")

        services.close_session(session=session, actor=self.admin)
        services.assign_session_number(session=session, actor=self.admin, number=6, year=2026)
        session.refresh_from_db()
        self.assertEqual(session.number, 6)
        self.assertEqual(session.status, CommitteeSession.Status.CLOSED)

    def test_assign_number_requires_both_and_rejects_duplicates(self):
        session = self.make_open_session(self.committee)
        with self.assertRaises(ValueError):
            services.assign_session_number(session=session, actor=self.admin, number=5, year=None)
        self.make_session(self.committee, number=5, year=2026)
        with self.assertRaises(ValueError):
            services.assign_session_number(session=session, actor=self.admin, number=5, year=2026)

    def test_assign_number_from_screen(self):
        session = self.make_open_session(self.committee)
        resp = client("admin").post(reverse("committee_engine:session_detail", args=[session.id]), {
            "action": "assign_number", "number": "7", "year": "2026", "date": "2026-11-20",
        })
        self.assertEqual(resp.status_code, 302)
        session.refresh_from_db()
        self.assertEqual(session.title_with_date, f"لجنة رقم 7 لسنة 2026 بتاريخ {_d('2026-11-20')}")

    def test_close_checklist_marks_missing_number(self):
        session = self.make_open_session(self.committee)
        items = {i["label"]: i["ok"] for i in services.close_checklist(session)}
        self.assertFalse(items["رقم الانعقاد وسنته محددان"])
        services.assign_session_number(session=session, actor=self.admin, number=5, year=2026)
        items = {i["label"]: i["ok"] for i in services.close_checklist(session)}
        self.assertTrue(items["رقم الانعقاد وسنته محددان"])

    def test_session_screen_shows_number_step_and_sequence(self):
        session = self.make_open_session(self.committee)
        html = client("admin").get(
            reverse("committee_engine:session_detail", args=[session.id])).content.decode()
        self.assertIn("إعطاء الرقم", html)
        self.assertNotIn("التسلسل:", html)
        self.assertIn("بلا رقم", html)

    def test_session_created_from_master_screen(self):
        resp = client("admin").post(reverse("committee_engine:committee_detail", args=[self.committee.id]), {
            "action": "create_session", "number": "5", "year": "2026", "date": "2026-12-01",
            "notes": "قاعة الاجتماعات",
        })
        self.assertEqual(resp.status_code, 302)
        session = CommitteeSession.objects.get(committee=self.committee)
        self.assertEqual((session.number, session.year), (5, 2026))
        self.assertEqual(session.date, date(2026, 12, 1))
        self.assertEqual(session.status, CommitteeSession.Status.OPEN)

    def test_duplicate_session_number_rejected(self):
        self.make_session(self.committee, number=5, year=2026)
        with self.assertRaises(ValueError):
            self.make_session(self.committee, number=5, year=2026)

    def test_hold_then_close(self):
        session = self.make_session(self.committee)
        services.hold_session(session=session, actor=self.admin)
        session.refresh_from_db()
        self.assertEqual(session.status, CommitteeSession.Status.HELD)
        self.assertIsNotNone(session.held_at)
        services.close_session(session=session, actor=self.admin)
        session.refresh_from_db()
        self.assertEqual(session.status, CommitteeSession.Status.CLOSED)
        self.assertEqual(session.closed_by, self.admin)

    def test_invalid_transitions(self):
        session = self.make_session(self.committee)
        with self.assertRaises(services.InvalidTransitionError):
            services.close_session(session=session, actor=self.admin)
        services.hold_session(session=session, actor=self.admin)
        with self.assertRaises(services.InvalidTransitionError):
            services.hold_session(session=session, actor=self.admin)
        services.close_session(session=session, actor=self.admin)
        with self.assertRaises(services.InvalidTransitionError):
            services.close_session(session=session, actor=self.admin)


class TopicTests(CommitteeEngineBase):
    def setUp(self):
        self.committee = self.make_master()
        self.session = self.make_session(self.committee)

    def test_topic_created_with_kind_and_free_text_requester(self):
        client("admin").post(reverse("committee_engine:session_detail", args=[self.session.id]), {
            "action": "create_topic", "title": "نقل موظف إلى فرع دمنهور",
            "kind": SessionTopic.Kind.TRANSFER, "requester_name": "أ. محمد علي — إدارة المشتريات",
            "summary": "طلب الموظف لظروف اجتماعية.",
        })
        topic = SessionTopic.objects.get(session=self.session)
        self.assertTrue(topic.number.startswith("CTP-"))
        self.assertEqual(topic.kind, SessionTopic.Kind.TRANSFER)
        self.assertEqual(topic.requester_name, "أ. محمد علي — إدارة المشتريات")
        self.assertEqual(topic.requester_display, "أ. محمد علي — إدارة المشتريات")
        self.assertEqual(topic.outcome, SessionTopic.Outcome.PENDING)

    def test_requester_is_free_text_not_a_system_user(self):
        services.create_topic(session=self.session, actor=self.admin,
                              title="طلب علاوة", requester_name="سيدة من خارج الشركة — وكيلة عن الموظف")
        topic = SessionTopic.objects.get(title="طلب علاوة")
        self.assertEqual(topic.requester_display, "سيدة من خارج الشركة — وكيلة عن الموظف")

    def test_requester_field_is_text_with_employee_suggestions(self):
        from organization.models import Employee, OrgUnit
        Employee.objects.create(employee_number="EMP-9001", full_name="أ. هدى سعيد",
                                job_title="أخصائي شئون عاملين", current_unit=OrgUnit.objects.first())
        html = client("admin").get(
            reverse("committee_engine:session_detail", args=[self.session.id])).content.decode()
        self.assertIn('name="requester_name"', html)
        self.assertNotIn('name="employee_id"', html)
        self.assertIn('list="employees-list"', html)
        self.assertIn("أ. هدى سعيد", html)

    def test_duplicate_topic_rejected_in_same_session(self):
        self.make_topic(self.session, title="ترقية إلى الدرجة الأولى")
        with self.assertRaises(services.DuplicateTopicError):
            self.make_topic(self.session, title="  ترقية إلى الدرجة الأولى ")

    def test_same_title_allowed_in_another_session(self):
        other = self.make_session(self.committee, number=6)
        self.make_topic(self.session, title="ترقية إلى الدرجة الأولى")
        topic = self.make_topic(other, title="ترقية إلى الدرجة الأولى")
        self.assertEqual(topic.session_id, other.id)

    def test_topic_not_added_after_meeting_or_closing(self):
        services.hold_session(session=self.session, actor=self.admin)
        with self.assertRaises(services.ClosedSessionError):
            self.make_topic(self.session, title="موضوع متأخر")

        other = self.make_session(self.committee, number=7)
        services.hold_session(session=other, actor=self.admin)
        services.close_session(session=other, actor=self.admin)
        with self.assertRaises(services.ClosedSessionError):
            self.make_topic(other, title="موضوع بعد الإقفال")

    def test_decision_per_topic_and_locked_after_closing(self):
        topic = self.make_topic(self.session)
        services.hold_session(session=self.session, actor=self.admin)
        services.set_decision(topic=topic, actor=self.admin,
                              outcome=SessionTopic.Outcome.APPROVED, decision="الموافقة على النقل.")
        topic.refresh_from_db()
        self.assertEqual(topic.outcome, SessionTopic.Outcome.APPROVED)
        self.assertIsNotNone(topic.decided_at)

        services.close_session(session=self.session, actor=self.admin)
        with self.assertRaises(services.ClosedSessionError):
            services.set_decision(topic=topic, actor=self.admin,
                                  outcome=SessionTopic.Outcome.REJECTED, decision="تغيير بعد الإقفال")

    def test_admin_decision_only_for_approved(self):
        topic = self.make_topic(self.session)
        with self.assertRaises(ValueError):
            services.set_admin_decision(topic=topic, actor=self.admin, number="12/2026")

        services.set_decision(topic=topic, actor=self.admin,
                              outcome=SessionTopic.Outcome.APPROVED, decision="الموافقة.")
        services.set_admin_decision(topic=topic, actor=self.admin,
                                    number="12/2026", date=date(2026, 12, 3))
        topic.refresh_from_db()
        self.assertTrue(topic.has_admin_decision)
        self.assertEqual(topic.admin_decision_number, "12/2026")

    def test_admin_decision_cleared_when_outcome_changes(self):
        topic = self.make_topic(self.session)
        services.set_decision(topic=topic, actor=self.admin,
                              outcome=SessionTopic.Outcome.APPROVED, decision="الموافقة.")
        services.set_admin_decision(topic=topic, actor=self.admin, number="12/2026")
        services.set_decision(topic=topic, actor=self.admin,
                              outcome=SessionTopic.Outcome.DEFERRED, decision="تأجيل.")
        topic.refresh_from_db()
        self.assertEqual(topic.admin_decision_number, "")

    def test_admin_decision_image_upload_and_access(self):
        topic = self.make_topic(self.session)
        services.set_decision(topic=topic, actor=self.admin,
                              outcome=SessionTopic.Outcome.APPROVED, decision="الموافقة.")
        services.save_admin_decision_image(topic=topic, actor=self.admin, image=image_file())
        services.add_member(committee=self.committee, user=self.member, actor=self.admin)
        url = reverse("committee_engine:admin_decision_image", args=[topic.id])
        self.assertEqual(client("hr_sec").get(url).status_code, 200)
        self.assertEqual(client("transfers_emp").get(url).status_code, 403)

    def test_closing_locks_admin_decision_and_image(self):
        topic = self.make_topic(self.session)
        services.set_decision(topic=topic, actor=self.admin,
                              outcome=SessionTopic.Outcome.APPROVED, decision="الموافقة.")
        services.hold_session(session=self.session, actor=self.admin)
        services.close_session(session=self.session, actor=self.admin)
        with self.assertRaises(services.ClosedSessionError):
            services.set_admin_decision(topic=topic, actor=self.admin, number="99/2026")
        with self.assertRaises(services.ClosedSessionError):
            services.save_admin_decision_image(topic=topic, actor=self.admin, image=image_file())


class ScreenTests(CommitteeEngineBase):
    def setUp(self):
        self.committee = self.make_master()
        services.add_member(committee=self.committee, user=self.sector_head, actor=self.admin,
                            role=CommitteeMember.Role.CHAIR)
        self.session = self.make_session(self.committee)

    def test_master_page_shows_mandate_quorum_and_sessions(self):
        html = client("admin").get(
            reverse("committee_engine:committee_detail", args=[self.committee.id])).content.decode()
        self.assertIn("نظر طلبات العلاوات والترقيات والنقل.", html)
        # النصاب يُعرض في النموذج نفسه، ولا شريط ملخص مكرر فوقه
        self.assertIn('name="quorum_value"', html)
        self.assertIn("عدد أعضاء", html)
        self.assertNotIn("case-meta", html)
        self.assertIn(self.session.title, html)

    def test_session_page_shows_master_formation_and_topics(self):
        topic = self.make_topic(self.session, title="ترقية أخصائي أول")
        services.hold_session(session=self.session, actor=self.admin)
        services.set_decision(topic=topic, actor=self.admin,
                              outcome=SessionTopic.Outcome.APPROVED, decision="الموافقة على الترقية.")
        services.set_admin_decision(topic=topic, actor=self.admin, number="44/2026",
                                    date=date(2026, 12, 5))
        html = client("admin").get(
            reverse("committee_engine:session_detail", args=[self.session.id])).content.decode()
        self.assertIn("ترقية أخصائي أول", html)
        self.assertIn("الموافقة على الترقية.", html)
        self.assertIn("44/2026", html)
        self.assertIn("النصاب", html)

    def test_print_shows_topics_decisions_and_admin_decision(self):
        topic = self.make_topic(self.session, title="نقل موظف")
        services.set_decision(topic=topic, actor=self.admin,
                              outcome=SessionTopic.Outcome.APPROVED, decision="الموافقة على النقل.")
        services.set_admin_decision(topic=topic, actor=self.admin, number="77/2026",
                                    date=date(2026, 12, 6))
        services.hold_session(session=self.session, actor=self.admin)
        services.close_session(session=self.session, actor=self.admin)
        html = client("admin").get(
            reverse("committee_engine:session_print", args=[self.session.id])).content.decode()
        self.assertIn("نقل موظف", html)
        self.assertIn("الموافقة على النقل.", html)
        self.assertIn("77/2026", html)
        self.assertIn("5 أعضاء", html)
        self.assertIn("انعقاد مقفل", html)

    def test_linked_secret_subject_hidden_from_unauthorized_print(self):
        services.add_member(committee=self.committee, user=self.member, actor=self.admin)
        top_secret = ConfidentialityLevel.objects.get(code="TOP_SECRET")
        subject = Subject.objects.create(
            internal_number="IN-2026-90001", title="موضوع سري للغاية",
            transaction_type=TransactionType.objects.first(),
            confidentiality=top_secret, priority=PriorityLevel.objects.first(),
            current_owner=self.admin, created_by=self.admin,
        )
        SubjectAccessGrant.objects.create(
            subject=subject, user=self.member, access_type="DENY", granted_by=self.admin, reason="اختبار",
        )
        topic = self.make_topic(self.session, title="موضوع سري للغاية")
        services.link_topic_subject(topic=topic, actor=self.admin, subject=subject)
        self.assertFalse(services.can_view_topic(self.member, topic))
        html = client("hr_sec").get(
            reverse("committee_engine:session_print", args=[self.session.id])).content.decode()
        self.assertNotIn("موضوع سري للغاية", html)
        admin_html = client("admin").get(
            reverse("committee_engine:session_print", args=[self.session.id])).content.decode()
        self.assertIn("موضوع سري للغاية", admin_html)


class AccessTests(CommitteeEngineBase):
    def test_outsider_denied_member_allowed(self):
        committee = self.make_master()
        services.add_member(committee=committee, user=self.member, actor=self.admin)
        self.assertEqual(
            client("transfers_emp").get(
                reverse("committee_engine:committee_detail", args=[committee.id])).status_code, 403)
        self.assertEqual(
            client("hr_sec").get(
                reverse("committee_engine:committee_detail", args=[committee.id])).status_code, 200)

    def test_sector_visibility_shows_committee_to_sector_head(self):
        sector = self.sector_head.current_sector or Sector.objects.get(code="HR")
        committee = self.make_master(visibility=Committee.Visibility.SECTOR, sector=sector)
        self.assertTrue(services.can_view_committee(self.sector_head, committee))

    def test_named_visibility_requires_grant(self):
        committee = self.make_master(visibility=Committee.Visibility.NAMED)
        self.assertFalse(services.can_view_committee(self.member, committee))
        CommitteeAccess.objects.create(committee=committee, user=self.member, granted_by=self.admin)
        self.assertTrue(services.can_view_committee(self.member, committee))

    def test_module_tile_and_path_gate(self):
        entry = next(a for a in APPS if a["key"] == "committee_engine")
        self.assertTrue(entry["default"])
        self.assertEqual(entry["name"], "اللجان")
        self.assertEqual(entry["icon"], "app_committees")
        self.assertEqual(entry["launcher_check"], "can_open_committees")
        User.objects.filter(username="transfers_emp").update(allowed_modules="admin_comms")
        self.assertEqual(client("transfers_emp").get("/committees/").status_code, 403)
        allow("transfers_emp")
        self.assertEqual(client("transfers_emp").get("/committees/").status_code, 200)

    def test_outsider_cannot_manage(self):
        committee = self.make_master()
        session = self.make_session(committee)
        resp = client("transfers_emp").post(
            reverse("committee_engine:session_detail", args=[session.id]),
            {"action": "create_topic", "title": "موضوع بلا صلاحية"})
        self.assertEqual(resp.status_code, 403)
        self.assertFalse(session.topics.exists())


class SubjectLinkTests(CommitteeEngineBase):
    def setUp(self):
        self.committee = self.make_master()
        self.session = self.make_session(self.committee)
        self.topic = self.make_topic(self.session, title="منح علاوة تشجيعية")
        self.subject = Subject.objects.create(
            internal_number="IN-2026-91001", title="طلب منح علاوة تشجيعية",
            transaction_type=TransactionType.objects.first(),
            sector=Sector.objects.get(code="HR"),
            org_unit=OrgUnit.objects.first(),
            confidentiality=ConfidentialityLevel.objects.get(code="NORMAL"),
            priority=PriorityLevel.objects.first(), current_owner=self.admin, created_by=self.admin,
        )

    def test_link_writes_one_line_on_subject_and_keeps_status(self):
        before_status = self.subject.status
        client("admin").post(reverse("committee_engine:topic_detail", args=[self.topic.id]), {
            "action": "link_subject", "subject_id": self.subject.id,
        })
        self.topic.refresh_from_db()
        self.subject.refresh_from_db()
        self.assertEqual(self.topic.subject_id, self.subject.id)
        self.assertEqual(self.subject.status, before_status)
        logs = self.subject.activity_logs.filter(action_type="COMMITTEE_TOPIC_LINKED")
        self.assertEqual(logs.count(), 1)
        self.assertIn(self.topic.number, logs.first().description)

    def test_subject_page_shows_committee_topic_block(self):
        services.link_topic_subject(topic=self.topic, actor=self.admin, subject=self.subject)
        html = client("admin").get(reverse("subjects:subject_detail", args=[self.subject.id])).content.decode()
        self.assertIn("موضوعات اللجان", html)
        self.assertIn(self.topic.number, html)

    def test_link_blocked_after_closing(self):
        services.hold_session(session=self.session, actor=self.admin)
        services.close_session(session=self.session, actor=self.admin)
        with self.assertRaises(services.ClosedSessionError):
            services.link_topic_subject(topic=self.topic, actor=self.admin, subject=self.subject)


class NavigationAndLauncherTests(CommitteeEngineBase):
    """فصل تطبيق اللجان: بلا تاب في ترويسة التطبيقات، وبلاطة مستقلة بأيقونة خاصة."""

    def test_committees_tab_removed_from_headers(self):
        html = client("admin").get("/subjects/").content.decode()
        self.assertNotIn("/committees-legacy/", html)
        self.assertNotIn("اللجان والاجتماعات", html)
        self.assertNotIn(reverse("committees:committee_list"), html)

    def test_tile_shown_without_allowed_modules(self):
        User.objects.filter(username="admin").update(allowed_modules=None)
        html = client("admin").get(reverse("core:apps")).content.decode()
        self.assertIn(reverse("committee_engine:committee_list"), html)
        self.assertIn('cx="12" cy="3.9"', html)  # أيقونة اللجان الخاصة على البلاطة

    def test_tile_shown_for_committee_member(self):
        committee = self.make_master()
        services.add_member(committee=committee, user=self.member, actor=self.admin)
        User.objects.filter(username="hr_sec").update(allowed_modules=None)
        html = client("hr_sec").get(reverse("core:apps")).content.decode()
        self.assertIn(reverse("committee_engine:committee_list"), html)

    def test_tile_hidden_for_user_without_any_committee(self):
        User.objects.filter(username="transfers_emp").update(allowed_modules=None)
        html = client("transfers_emp").get(reverse("core:apps")).content.decode()
        self.assertNotIn(reverse("committee_engine:committee_list"), html)

    def test_tile_hidden_when_module_not_granted(self):
        User.objects.filter(username="transfers_emp").update(allowed_modules="admin_comms,followup")
        html = client("transfers_emp").get(reverse("core:apps")).content.decode()
        self.assertNotIn(reverse("committee_engine:committee_list"), html)

    def test_legacy_committees_module_isolated(self):
        # القديم يعمل على مسار مستقل للمصرح له بالاتصالات فقط، والجديد يملك /committees/
        User.objects.filter(username="transfers_emp").update(allowed_modules="admin_comms")
        self.assertEqual(client("transfers_emp").get("/committees-legacy/").status_code, 200)
        self.assertEqual(client("transfers_emp").get("/committees/").status_code, 403)
        html = client("admin").get("/committees/").content.decode()
        self.assertIn("نوع لجنة جديد", html)


class ImportExportTests(CommitteeEngineBase):
    """إحالة موضوع من الاتصالات إلى اللجنة، واستيراده من داخل الانعقاد — نفس الربط ونفس البيانات."""

    def setUp(self):
        self.master = self.make_master()
        self.session = self.make_session(self.master)
        self.subject = Subject.objects.create(
            internal_number="IN-2026-92001", title="طلب نقل إلى فرع دمنهور",
            transaction_type=TransactionType.objects.first(),
            sector=Sector.objects.get(code="HR"), org_unit=OrgUnit.objects.first(),
            confidentiality=ConfidentialityLevel.objects.get(code="NORMAL"),
            priority=PriorityLevel.objects.first(), current_owner=self.admin, created_by=self.admin,
        )

    def test_import_from_session_page_links_subject(self):
        resp = client("admin").post(reverse("committee_engine:topic_import"), {
            "session_id": self.session.id, "subject_id": self.subject.id,
            "next": reverse("committee_engine:session_detail", args=[self.session.id]),
        })
        self.assertEqual(resp.status_code, 302)
        topic = self.session.topics.get()
        self.assertEqual(topic.subject_id, self.subject.id)
        self.assertEqual(topic.title, self.subject.title)
        self.assertEqual(
            self.subject.activity_logs.filter(action_type="COMMITTEE_TOPIC_LINKED").count(), 1)

    def test_export_from_subject_page_returns_to_subject(self):
        target = reverse("subjects:subject_detail", args=[self.subject.id])
        resp = client("admin").post(reverse("committee_engine:topic_import"), {
            "session_id": self.session.id, "subject_id": self.subject.id, "next": target,
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp["Location"], target)
        self.assertTrue(self.session.topics.filter(subject=self.subject).exists())

    def test_duplicate_import_rejected(self):
        services.import_subject(session=self.session, actor=self.admin, subject=self.subject)
        with self.assertRaises(services.DuplicateTopicError):
            services.import_subject(session=self.session, actor=self.admin, subject=self.subject)
        self.assertEqual(self.session.topics.count(), 1)

    def test_import_requires_open_session(self):
        services.hold_session(session=self.session, actor=self.admin)
        with self.assertRaises(services.ClosedSessionError):
            services.import_subject(session=self.session, actor=self.admin, subject=self.subject)

    def test_import_denied_without_manage_permission(self):
        resp = client("transfers_emp").post(reverse("committee_engine:topic_import"), {
            "session_id": self.session.id, "subject_id": self.subject.id,
        })
        self.assertEqual(resp.status_code, 403)
        self.assertFalse(self.session.topics.exists())

    def test_subject_page_shows_export_form_for_manager(self):
        html = client("admin").get(
            reverse("subjects:subject_detail", args=[self.subject.id])).content.decode()
        self.assertIn("إحالة الموضوع إلى لجنة", html)
        self.assertIn(self.session.title, html)

    def test_subject_page_hides_export_form_from_non_manager(self):
        # مستخدم لا يدير أي لجنة: إما لا يرى الموضوع أصلاً، أو يراه بلا زر إحالة
        self.assertFalse(services.can_manage_committee(self.outsider, self.master))
        resp = client("transfers_emp").get(reverse("subjects:subject_detail", args=[self.subject.id]))
        self.assertIn(resp.status_code, (200, 403))
        if resp.status_code == 200:
            self.assertNotIn("إحالة الموضوع إلى لجنة", resp.content.decode())

    def test_session_page_search_finds_subject(self):
        resp = client("admin").get(
            reverse("committee_engine:session_detail", args=[self.session.id]),
            {"q": "طلب نقل"})
        html = resp.content.decode()
        self.assertEqual(resp.status_code, 200)
        self.assertIn(self.subject.internal_number, html)
        self.assertIn("استيراد موضوع من الاتصالات", html)


class PresentationTests(CommitteeEngineBase):
    """بلا كروت أرقام، وكل شاشة تعرض موضوعات تحمل المحدد الكامل للانعقاد وحالته."""

    def setUp(self):
        self.committee = self.make_master()
        self.session = self.make_session(self.committee, number=5, year=2026, day=date(2026, 12, 1))
        self.topic = self.make_topic(self.session, title="نقل موظف إلى فرع دمنهور")
        self.full = f"لجنة رقم 5 لسنة 2026 بتاريخ {_d('2026-12-01')}"

    def test_no_stat_cards_on_list(self):
        html = client("admin").get(reverse("committee_engine:committee_list")).content.decode()
        self.assertNotIn('class="stat"', html)
        self.assertNotIn("كل اللجان", html)

    def test_master_page_has_no_counters_and_full_session_identifier(self):
        html = client("admin").get(
            reverse("committee_engine:committee_detail", args=[self.committee.id])).content.decode()
        self.assertNotIn('class="stat"', html)
        self.assertNotIn('class="cnt"', html)
        self.assertIn(self.full, html)
        self.assertIn("انعقاد جديد", html)

    def test_session_page_titles_carry_full_identifier_and_status(self):
        services.hold_session(session=self.session, actor=self.admin)
        html = client("admin").get(
            reverse("committee_engine:session_detail", args=[self.session.id])).content.decode()
        self.assertIn(self.full, html)
        self.assertIn(f"موضوعات {self.full}", html)
        self.assertIn("منعقد", html)
        self.assertNotIn('class="stat"', html)
        self.assertNotIn('class="cnt"', html)

    def test_closed_session_offers_new_session_action(self):
        services.hold_session(session=self.session, actor=self.admin)
        services.close_session(session=self.session, actor=self.admin)
        html = client("admin").get(
            reverse("committee_engine:session_detail", args=[self.session.id])).content.decode()
        self.assertIn("هذا الانعقاد انتهى وأُقفل", html)
        self.assertIn(reverse("committee_engine:committee_detail", args=[self.committee.id]), html)
        self.assertIn("مقفل", html)

    def test_session_without_date_says_so(self):
        session = self.make_session(self.committee, number=9, year=2026, day=None)
        html = client("admin").get(
            reverse("committee_engine:session_detail", args=[session.id])).content.decode()
        self.assertIn("لجنة رقم 9 لسنة 2026 — التاريخ لم يُحدَّد", html)

    def test_print_and_topic_carry_full_identifier(self):
        html = client("admin").get(
            reverse("committee_engine:session_print", args=[self.session.id])).content.decode()
        self.assertIn(self.full, html)
        html = client("admin").get(
            reverse("committee_engine:topic_detail", args=[self.topic.id])).content.decode()
        self.assertIn(self.full, html)
        self.assertIn(self.committee.name, html)


class AppNavTests(CommitteeEngineBase):
    """تطبيق اللجان له ترويسة وقائمة جانبية بقوائمه فقط، والتنقل بين التطبيقات من أيقونة التطبيقات."""

    def setUp(self):
        self.committee = self.make_master()
        self.session = self.make_session(self.committee)
        self.topic = self.make_topic(self.session, title="نقل موظف إلى فرع دمنهور")

    def pages(self):
        return (
            reverse("committee_engine:committee_list"),
            reverse("committee_engine:committee_detail", args=[self.committee.id]),
            reverse("committee_engine:session_list"),
            reverse("committee_engine:session_detail", args=[self.session.id]),
            reverse("committee_engine:topic_list"),
            reverse("committee_engine:topic_detail", args=[self.topic.id]),
        )

    def test_committees_pages_show_only_committees_tabs(self):
        c = client("admin")
        for url in self.pages():
            html = c.get(url).content.decode()
            self.assertIn("قوائم تطبيق اللجان", html, url)
            self.assertIn("الانعقادات", html, url)
            for admin_tab in ("صندوق الإحالات", "أرشيف القرارات", "البحث والتقارير",
                              "سجل المستندات", "المهام التنفيذية"):
                self.assertNotIn(admin_tab, html, url)
            # مبدّل التطبيقات ما زال يعمل
            self.assertIn(reverse("core:apps"), html, url)

    def test_committees_rail_shows_only_committees_links(self):
        html = client("admin").get(reverse("committee_engine:committee_list")).content.decode()
        self.assertIn("قائمة تطبيق اللجان", html)
        self.assertNotIn("جميع الموضوعات", html)
        self.assertNotIn("سجل المستندات", html)

    def test_admin_link_only_for_superuser(self):
        admin_html = client("admin").get(reverse("committee_engine:committee_list")).content.decode()
        self.assertIn(reverse("core:admin_home"), admin_html)

        services.add_member(committee=self.committee, user=self.member, actor=self.admin,
                            role=CommitteeMember.Role.CHAIR)
        User.objects.filter(username="hr_sec").update(allowed_modules="committee_engine")
        member_html = client("hr_sec").get(reverse("committee_engine:committee_list")).content.decode()
        self.assertNotIn(reverse("core:admin_home"), member_html)

    def test_other_apps_keep_their_own_navbars(self):
        html = client("admin").get("/subjects/").content.decode()
        self.assertIn("صندوق الإحالات", html)
        self.assertIn("أرشيف القرارات", html)
        self.assertNotIn("قوائم تطبيق اللجان", html)

    def test_session_and_topic_lists_respect_visibility(self):
        outsider = client("transfers_emp")
        self.assertEqual(outsider.get(reverse("committee_engine:session_list")).status_code, 200)
        self.assertNotIn(self.session.title_with_date,
                         outsider.get(reverse("committee_engine:session_list")).content.decode())
        html = client("admin").get(reverse("committee_engine:session_list")).content.decode()
        self.assertIn(self.session.title_with_date, html)
        html = client("admin").get(reverse("committee_engine:topic_list")).content.decode()
        self.assertIn(self.topic.title, html)
        self.assertIn(self.session.title_with_date, html)
