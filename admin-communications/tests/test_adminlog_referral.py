"""إحالات السجل الإداري: إجراء «إحالة»، الوارد، الاستلام والرد والإرجاع، وسجل الحركة."""
import tempfile
from datetime import timedelta

from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from adminlog.models import ActionType, LogAction, LogReferral, LogRecord, State, SubjectClass
from accounts.models import Role, UserRoleAssignment
from audit.models import AuditLog
from notifications.models import Notification
from tests.docarchive_fixture import build


def _first_tx_id():
    """أول نوع معاملة حقيقي؛ يتعمل لو القاعدة فاضية (الاختبارات اللي ما بتزرعش البيانات)."""
    from core.models import TransactionType

    tx = TransactionType.objects.filter(is_active=True).exclude(code="ADMIN_LOG").first()
    if tx is None:
        tx = TransactionType.objects.create(code="TEST_TX", name="نوع تجريبي", is_active=True)
    return tx.id

_VAULT = tempfile.mkdtemp()


@override_settings(SECURE_STORAGE_ROOT=_VAULT)
class LogReferralTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.u, cls.units = build()
        # سلسلة الإحالة تحتاج أدواراً: المرسل مشرف قسم، والمحال إليهم أخصائيون في نفس القسم
        sup = Role.objects.create(code="SUPERVISOR", name="مشرف قسم")
        spec = Role.objects.create(code="SPECIALIST", name="أخصائي")
        UserRoleAssignment.objects.create(user=cls.u["employee"], role=sup, org_unit=cls.units["employee"])
        for who in ("colleague", "secretary"):
            UserRoleAssignment.objects.create(user=cls.u[who], role=spec, org_unit=cls.units[who])
        cls.today = timezone.localdate().isoformat()
        cls.tomorrow = (timezone.localdate() + timedelta(days=2)).isoformat()
        cls.yesterday = (timezone.localdate() - timedelta(days=2)).isoformat()

    def cl(self, r):
        c = Client()
        c.login(username=self.u[r].username, password="pw")
        return c

    def mk(self, title="موضوع الإحالة"):
        self.cl("employee").post(reverse("adminlog:new"), {
            "title": title, "tx": _first_tx_id(),
            "start_date": "2026-12-01", "note": "تسجيل الموضوع"})
        return LogRecord.objects.get(subject__title=title)

    def refer(self, s, who="employee", to="colleague", required="مراجعة المستندات وإبداء الرأي",
              state="تحت الإجراء", due=None, note="توجيه للمختص", action_date=None, follow=False):
        data = {"target_user_ids": [self.u[to].id], "required": required,
                "state": State.objects.get(name=state).id, "action_date": action_date or self.today, "note": note}
        if due:
            data["due_date"] = due
        return self.cl(who).post(reverse("adminlog:referral_add", args=[s.id]), data, follow=follow)

    # ---- التسجيل ----
    def test_01_referral_creates_action_and_lands_in_recipient_inbox(self):
        s = self.mk()
        r = self.refer(s, due=self.tomorrow)
        self.assertEqual(r.status_code, 302)

        ref = LogReferral.objects.get(record=s)
        self.assertEqual(ref.status, LogReferral.Status.PENDING)
        self.assertEqual(ref.target_user, self.u["colleague"])
        self.assertEqual(ref.referred_by, self.u["employee"])
        self.assertEqual(ref.required, "مراجعة المستندات وإبداء الرأي")

        action = ref.action
        self.assertEqual(action.action_type.name, "إحالة")
        self.assertEqual(action.assigned_to, self.u["colleague"])
        self.assertEqual(action.created_by, self.u["employee"])
        self.assertEqual(action.note, "توجيه للمختص")
        self.assertIsNotNone(action.created_at)  # سجل الحركة: من نفّذها ووقتها

        s.refresh_from_db()
        self.assertEqual(s.current_holder, self.u["colleague"])
        self.assertEqual(s.due_date.isoformat(), self.tomorrow)
        self.assertEqual(s.current_state.name, "تحت الإجراء")

        html = self.cl("colleague").get(reverse("adminlog:inbox")).content.decode()
        self.assertIn(s.title, html)
        self.assertIn("بانتظار الاستلام", html)
        self.assertIn("مراجعة المستندات وإبداء الرأي", html)

        sent = self.cl("employee").get(reverse("adminlog:inbox")).content.decode()
        self.assertIn(s.title, sent)
        self.assertIn("الصادرة (1)", sent)

        n = Notification.objects.filter(recipient=self.u["colleague"]).first()
        self.assertIsNotNone(n)
        self.assertEqual(n.link_url, reverse("adminlog:inbox"))
        self.assertIn("مراجعة المستندات", n.message)

        self.assertTrue(AuditLog.objects.filter(action="ADMINLOG_REFERRAL_CREATED",
                                               actor_user=self.u["employee"]).exists())

    def test_01b_registration_action_is_never_the_referral_type(self):
        s = self.mk()
        self.assertNotEqual(s.actions.first().action_type.name, "إحالة")

    def test_02_required_text_is_mandatory(self):
        s = self.mk()
        r = self.refer(s, required="", follow=True)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(LogReferral.objects.filter(record=s).exists())
        self.assertEqual(s.actions.count(), 1)  # إجراء التسجيل فقط
        self.assertIn("اكتب المطلوب من المحال إليه", r.content.decode())

    def test_03_referral_cannot_be_recorded_as_plain_action(self):
        s = self.mk()
        rtype = ActionType.objects.get(name="إحالة")
        r = self.cl("employee").post(reverse("adminlog:action_add", args=[s.id]), {
            "action_type": rtype.id, "state": State.objects.get(name="تحت الإجراء").id,
            "action_date": self.today, "note": "إجراء بلا مستلم"}, follow=True)
        self.assertEqual(s.actions.count(), 1)
        self.assertIn("زر «إحالة»", r.content.decode())

    def test_04_referral_choices_are_not_offered_in_plain_action_form(self):
        s = self.mk()
        html = self.cl("employee").get(reverse("adminlog:detail", args=[s.id])).content.decode()
        self.assertIn("+ إحالة إلى مستخدم", html)
        self.assertNotIn('>إحالة</option>', html)

    def test_05_overdue_referral_is_marked(self):
        s = self.mk()
        self.refer(s, action_date=self.yesterday, due=self.yesterday)
        s.refresh_from_db()
        self.assertTrue(s.is_overdue)
        html = self.cl("colleague").get(reverse("adminlog:inbox")).content.decode()
        self.assertIn("متأخر", html)

    # ---- الوارد: الاستلام والرد والإرجاع ----
    def test_06_recipient_acknowledges(self):
        s = self.mk()
        self.refer(s)
        ref = LogReferral.objects.get(record=s)
        r = self.cl("colleague").post(reverse("adminlog:referral_receive", args=[ref.id]),
                                      {"next": reverse("adminlog:inbox")})
        self.assertEqual(r.status_code, 302)
        ref.refresh_from_db()
        self.assertEqual(ref.status, LogReferral.Status.RECEIVED)
        self.assertEqual(ref.received_by, self.u["colleague"])
        self.assertIsNotNone(ref.received_at)
        self.assertTrue(AuditLog.objects.filter(action="ADMINLOG_REFERRAL_RECEIVED").exists())
        self.assertTrue(Notification.objects.filter(recipient=self.u["employee"], title="تم استلام الإحالة").exists())
        html = self.cl("colleague").get(reverse("adminlog:inbox")).content.decode()
        self.assertIn("تم الاستلام", html)

    def test_07_recipient_responds_and_custody_returns_to_sender(self):
        s = self.mk()
        self.refer(s)
        ref = LogReferral.objects.get(record=s)
        self.cl("colleague").post(reverse("adminlog:referral_respond", args=[ref.id]),
                                  {"response_notes": "تمت المراجعة ولا ملاحظات"})
        ref.refresh_from_db()
        self.assertEqual(ref.status, LogReferral.Status.RESPONDED)
        self.assertEqual(ref.response_notes, "تمت المراجعة ولا ملاحظات")

        reply = s.actions.filter(action_type__name="رد").first()
        self.assertIsNotNone(reply)
        self.assertEqual(reply.created_by, self.u["colleague"])
        self.assertIn("تمت المراجعة", reply.note)
        self.assertEqual(reply.state.name, "تحت الإجراء")  # الحالة لم تتغير بالرد

        s.refresh_from_db()
        self.assertEqual(s.current_holder, self.u["employee"])
        self.assertTrue(AuditLog.objects.filter(action="ADMINLOG_REFERRAL_RESPONDED").exists())
        html = self.cl("colleague").get(reverse("adminlog:inbox")).content.decode()
        self.assertIn("تم الرد", html)

    def test_08_respond_requires_notes(self):
        s = self.mk()
        self.refer(s)
        ref = LogReferral.objects.get(record=s)
        r = self.cl("colleague").post(reverse("adminlog:referral_respond", args=[ref.id]),
                                      {"response_notes": "  "}, follow=True)
        ref.refresh_from_db()
        self.assertEqual(ref.status, LogReferral.Status.PENDING)
        self.assertFalse(s.actions.filter(action_type__name="رد").exists())
        self.assertIn("اكتب الرد / الإفادة", r.content.decode())

    def test_09_recipient_returns_with_reason(self):
        s = self.mk()
        self.refer(s)
        ref = LogReferral.objects.get(record=s)
        self.cl("colleague").post(reverse("adminlog:referral_return", args=[ref.id]), {"reason": "خارج اختصاصي"})
        ref.refresh_from_db()
        self.assertEqual(ref.status, LogReferral.Status.RETURNED)
        self.assertEqual(ref.returned_reason, "خارج اختصاصي")
        s.refresh_from_db()
        self.assertEqual(s.current_holder, self.u["employee"])
        self.assertTrue(s.actions.filter(action_type__name="متابعة").exists())

    def test_10_only_the_recipient_can_act(self):
        s = self.mk()
        self.refer(s, to="colleague")
        ref = LogReferral.objects.get(record=s)
        r = self.cl("secretary").post(reverse("adminlog:referral_receive", args=[ref.id]))
        self.assertEqual(r.status_code, 403)
        ref.refresh_from_db()
        self.assertEqual(ref.status, LogReferral.Status.PENDING)

    def test_11_recipient_can_open_the_record_after_referral(self):
        s = self.mk()
        self.assertEqual(self.cl("colleague").get(reverse("adminlog:detail", args=[s.id])).status_code, 404)
        self.refer(s)
        detail = self.cl("colleague").get(reverse("adminlog:detail", args=[s.id]))
        self.assertEqual(detail.status_code, 200)
        body = detail.content.decode()
        self.assertIn("إحالة موجهة إليك", body)
        self.assertIn("مراجعة المستندات وإبداء الرأي", body)
        self.assertIn("تأكيد الاستلام", body)

    def test_12_browse_shows_inbox_badge(self):
        s = self.mk()
        self.refer(s)
        html = self.cl("colleague").get(reverse("adminlog:browse")).content.decode()
        self.assertIn("الوارد", html)
        self.assertIn("b-amber", html)

    # ---- نطاق المحال إليهم في صفحة الموضوع (نفس نطاق الاتصالات الإدارية) ----
    def test_13_referral_form_lists_only_scope_targets(self):
        s = self.mk()
        html = self.cl("employee").get(reverse("adminlog:detail", args=[s.id])).content.decode()
        self.assertIn("+ إحالة إلى مستخدم", html)
        picker = html.split('id="al-ref-q"', 1)[1].split("المطلوب من المحال إليه", 1)[0]
        self.assertIn('name="target_user_ids" value="%d"' % self.u["colleague"].id, picker)
        self.assertIn('name="target_user_ids" value="%d"' % self.u["secretary"].id, picker)
        self.assertNotIn('value="%d"' % self.u["general_manager"].id, picker)
        self.assertNotIn('value="%d"' % self.u["other_sector"].id, picker)

    def test_14_out_of_scope_recipient_is_rejected(self):
        s = self.mk()
        r = self.refer(s, to="general_manager", follow=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("غير متاح لك للإحالة", r.content.decode())
        self.assertFalse(LogReferral.objects.filter(record=s).exists())
        self.assertEqual(s.actions.count(), 1)

    def test_15_no_targets_shows_empty_state(self):
        s = self.mk()
        self.refer(s, to="colleague")  # colleague يصبح طرفاً ويرى الموضوع
        html = self.cl("colleague").get(reverse("adminlog:detail", args=[s.id])).content.decode()
        self.assertIn("لا يوجد أشخاص متاحون لك للإحالة", html)
        self.assertNotIn('name="target_user_ids"', html)
        r = self.refer(s, who="colleague", to="employee", follow=True)
        self.assertIn("غير متاح لك للإحالة", r.content.decode())
