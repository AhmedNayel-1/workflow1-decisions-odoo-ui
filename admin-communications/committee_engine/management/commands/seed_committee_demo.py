"""زرع لجان تجريبية ثابتة (أنواع وانعقادات وموضوعات وقرارات ومرفق صغير) — آمن للتكرار.

الهدف: كل بناء يطلع بنفس الشكل ونفس الأسماء، فلا تتغير الشاشات بين نشرة وأخرى.
لا يمسح شيئاً ولا يكرر شيئاً: كل كائن يُبحث عنه بمعرّف ثابت قبل إنشائه.
"""
from datetime import date

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand

from accounts.models import User
from committee_engine import services
from committee_engine.models import (
    Committee,
    CommitteeMember,
    CommitteeSession,
    SessionTopic,
    TopicAttachment,
)
from organization.models import Sector
from subjects.models import Subject

TINY_PDF = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\n"
    b"trailer<</Root 1 0 R>>\n%%EOF\n"
)


class Command(BaseCommand):
    help = "يزرع لجاناً تجريبية ثابتة (أنواع، انعقادات، موضوعات، قرارات، مرفق صغير) بلا تكرار."

    def handle(self, *a, **k):
        admin = User.objects.filter(is_superuser=True).order_by("id").first()
        if admin is None:
            self.stdout.write("لا يوجد مستخدم مسؤول؛ تم تخطي زرع اللجان.")
            return
        sector = (
            Sector.objects.filter(name__icontains="الموارد البشرية").first()
            or Sector.objects.filter(is_active=True).first()
        )
        chair = User.objects.filter(username="hr_head").first() or admin
        secretary = User.objects.filter(username="hr_sec").first()
        vice = User.objects.filter(username="personnel_gm").first()
        member = User.objects.filter(username="transfers_sup").first()

        personnel = self._committee(admin, "DEMO_PERSONNEL", "لجنة شئون العاملين", sector,
                                    "نظر طلبات العلاوات والترقيات والنقل وتقييم الأداء، ورفع توصياتها إلى السلطة المختصة.")
        penalty = self._committee(admin, "DEMO_PENALTY", "لجنة الجزاءات", sector,
                                  "نظر مخالفات العاملين وتوقيع الجزاءات المنصوص عليها في اللائحة.")
        training = self._committee(admin, "DEMO_TRAINING", "لجنة التدريب", sector,
                                   "إقرار خطط التدريب السنوية واعتماد مرشحي الدورات.")

        for committee, seats in (
            (personnel, ((chair, CommitteeMember.Role.CHAIR), (vice, CommitteeMember.Role.VICE),
                         (secretary, CommitteeMember.Role.SECRETARY), (member, CommitteeMember.Role.MEMBER))),
            (penalty, ((chair, CommitteeMember.Role.CHAIR), (secretary, CommitteeMember.Role.SECRETARY))),
            (training, ((chair, CommitteeMember.Role.CHAIR),)),
        ):
            for user, role in seats:
                if user is None:
                    continue
                if not committee.members.filter(user=user).exists():
                    services.add_member(committee=committee, user=user, actor=admin, role=role)

        # 1) انعقاد منعقد رقم 5 لسنة 2026 — موضوعات بقرارات وقرار إداري ومرفق صغير
        held = self._session(admin, personnel, number=5, year=2026, day=date(2026, 12, 1),
                             notes="قاعة الاجتماعات — الدور الرابع.")
        t1 = self._topic(admin, held, "نقل أ. محمود سيد إلى فرع دمنهور", SessionTopic.Kind.TRANSFER,
                         requester="أ. محمود سيد — قسم النقل",
                         summary="طلب الموظف النقل لظروف اجتماعية.")
        t2 = self._topic(admin, held, "ترقية أ. سلمى سكرتارية إلى الدرجة الأولى", SessionTopic.Kind.PROMOTION,
                         requester="أ. سلمى سكرتارية — قطاع الموارد البشرية")
        t3 = self._topic(admin, held, "تقييم أداء العاملين عن عام 2026", SessionTopic.Kind.PERFORMANCE)
        if held.is_open:
            services.hold_session(session=held, actor=admin)
        self._decide(admin, t1, SessionTopic.Outcome.APPROVED,
                     "الموافقة على النقل اعتباراً من 2027-01-01 مع حفظ بدل الانتقال.")
        self._admin_decision(admin, t1, "412/2026", date(2026, 12, 3))
        self._decide(admin, t2, SessionTopic.Outcome.APPROVED,
                     "الموافقة على الترقية إلى الدرجة الأولى اعتباراً من 2026-12-01.")
        self._admin_decision(admin, t2, "413/2026", date(2026, 12, 3))
        self._decide(admin, t3, SessionTopic.Outcome.DEFERRED,
                     "تأجيل البت لحين ورود تقارير الكفاءة النهائية من الوحدات.")
        self._link_subject(admin, t1)
        self._attachment(admin, t1, TopicAttachment.Role.TOPIC, "طلب-النقل.pdf", "طلب النقل المقدم من الموظف")
        self._attachment(admin, t1, TopicAttachment.Role.DECISION, "محضر-قرار-اللجنة.pdf", "محضر قرار اللجنة")

        # 2) انعقاد مقفل رقم 4 لسنة 2026
        closed = self._session(admin, personnel, number=4, year=2026, day=date(2026, 9, 15),
                               notes="اجتماع سبتمبر.")
        c1 = self._topic(admin, closed, "منح علاوة تشجيعية — أخصائي أول", SessionTopic.Kind.REWARD,
                         requester="أ. حسام مشرف قسم النقل")
        if closed.is_open:
            services.hold_session(session=closed, actor=admin)
        self._decide(admin, c1, SessionTopic.Outcome.APPROVED,
                     "الموافقة على منح العلاوة بنسبة 7% اعتباراً من 2026-10-01.")
        self._admin_decision(admin, c1, "318/2026", date(2026, 9, 20))
        if not closed.is_closed:
            services.close_session(session=closed, actor=admin)

        # 3) انعقاد مفتوح بلا رقم — موضوعات بانتظار القرار
        opened = self._session(admin, personnel, day=date(2026, 12, 20),
                               notes="بانتظار الانعقاد — تُجهَّز الموضوعات.")
        self._topic(admin, opened, "إحالة موظف للتحقيق — تأخر متكرر", SessionTopic.Kind.PENALTY,
                    requester="أ. محمود سيد — قسم النقل")
        self._topic(admin, opened, "تجديد تعيين — عامل خدمات معاونة", SessionTopic.Kind.OTHER)

        # 4) انعقاد مفتوح للجنة الجزاءات
        pen_open = self._session(admin, penalty, day=date(2026, 12, 22),
                                 notes="بانتظار استكمال التحقيقات.")
        self._topic(admin, pen_open, "نظر مخالفة إهمال في تسليم وردية", SessionTopic.Kind.PENALTY)

        self.stdout.write(
            "لجان تجريبية: "
            f"{Committee.objects.count()} نوع، {CommitteeSession.objects.count()} انعقاد، "
            f"{SessionTopic.objects.count()} موضوع، {TopicAttachment.objects.count()} مرفق."
        )

    # ------------------------------------------------------------------ أدوات
    def _committee(self, admin, code, name, sector, mandate):
        committee = Committee.objects.filter(code=code).first()
        if committee is None:
            committee = services.create_committee(
                actor=admin, name=name, code=code, sector=sector, mandate=mandate,
                quorum_kind=Committee.QuorumKind.COUNT, quorum_value=5,
            )
        return committee

    def _session(self, admin, committee, *, number=None, year=None, day, notes=""):
        session = committee.sessions.filter(date=day).first()
        if session is None:
            session = services.create_session(
                committee=committee, actor=admin, number=number, year=year, date=day, notes=notes)
        return session

    def _topic(self, admin, session, title, kind, requester="", summary=""):
        topic = session.topics.filter(title=title).first()
        if topic is None and session.is_open:
            topic = services.create_topic(
                session=session, actor=admin, title=title, kind=kind,
                requester_name=requester, summary=summary)
        return topic

    def _decide(self, admin, topic, outcome, decision):
        if topic is None or topic.outcome != SessionTopic.Outcome.PENDING:
            return
        if topic.session.is_closed:
            return
        services.set_decision(topic=topic, actor=admin, outcome=outcome, decision=decision)

    def _admin_decision(self, admin, topic, number, day):
        if topic is None or topic.admin_decision_number or topic.session.is_closed:
            return
        services.set_admin_decision(topic=topic, actor=admin, number=number, date=day)

    def _link_subject(self, admin, topic):
        if topic is None or topic.subject_id:
            return
        subject = Subject.objects.filter(internal_number="INT-2026-00001").first()
        if subject is None or topic.session.is_closed:
            return
        services.link_topic_subject(topic=topic, actor=admin, subject=subject)

    def _attachment(self, admin, topic, role, filename, note):
        if topic is None or topic.session.is_closed or topic.attachments.filter(role=role).exists():
            return
        services.attach_topic_document(
            topic=topic, actor=admin, role=role, note=note,
            uploaded_file=SimpleUploadedFile(filename, TINY_PDF, content_type="application/pdf"),
        )
