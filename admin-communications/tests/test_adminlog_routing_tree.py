"""شجرة التوجيه في السجل الإداري: اختيار وحدة كاملة أو أكثر من محال إليه، ومن ينفّذ الخطوة.

القواعد المختبرة هي نفس قواعد الاتصالات الإدارية: الشجرة من نطاق `_routing_scope` نفسه،
ومستلم الوحدة يستلم ويرد نيابة عنها أي موظف حالي فيها، والمستلم الشخصي لصاحبه وحده.
"""
import tempfile
from datetime import timedelta

from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from adminlog.models import LogAction, LogReferral, LogReferralRecipient, LogRecord, State, SubjectClass
from adminlog.referrals import referral_tree, referral_units
from accounts.models import Role, UserRoleAssignment
from audit.models import AuditLog
from core.models import ConfidentialityLevel
from notifications.models import Notification
from organization.models import OrgUnit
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
class RoutingTreeReferralTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.u, cls.units = build()
        ConfidentialityLevel.objects.create(code="NORMAL", name="عادي", rank=1, overrides_hierarchy=False)
        gm = Role.objects.create(code="GENERAL_MANAGER", name="مدير عام")
        sup = Role.objects.create(code="SUPERVISOR", name="مشرف قسم")
        spec = Role.objects.create(code="SPECIALIST", name="أخصائي")
        UserRoleAssignment.objects.create(user=cls.u["general_manager"], role=gm, org_unit=cls.units["general_manager"])
        UserRoleAssignment.objects.create(user=cls.u["dept_head"], role=sup, org_unit=cls.units["dept_head"])
        UserRoleAssignment.objects.create(user=cls.u["section_head"], role=sup, org_unit=cls.units["section_head"])
        for who in ("colleague", "secretary"):
            UserRoleAssignment.objects.create(user=cls.u[who], role=spec, org_unit=cls.units[who])
        cls.today = timezone.localdate().isoformat()
        cls.due = (timezone.localdate() + timedelta(days=3)).isoformat()
        cls.state_id = State.objects.get(name="تحت الإجراء").id
        cls.cls_id = _first_tx_id()

    def cl(self, who):
        c = Client()
        c.login(username=self.u[who].username, password="pw")
        return c

    def mk(self, who="general_manager", title="موضوع شجرة التوجيه"):
        self.cl(who).post(reverse("adminlog:new"), {
            "title": title, "tx": self.cls_id, "start_date": self.today, "note": "تسجيل"})
        return LogRecord.objects.get(subject__title=title)

    def refer(self, s, *, who="general_manager", users=(), units=(), required="مراجعة وإبداء الرأي", follow=False):
        data = {"required": required, "state": self.state_id, "action_date": self.today, "due_date": self.due}
        if users:
            data["target_user_ids"] = [self.u[x].id for x in users]
        if units:
            data["target_unit_ids"] = [self.units[x].id for x in units]
        return self.cl(who).post(reverse("adminlog:referral_add", args=[s.id]), data, follow=follow)

    # ---- الشجرة نفسها ----
    def test_01_tree_shows_unit_rows_with_all_unit_and_people_under_them(self):
        html = self.cl("general_manager").get(reverse("adminlog:new")).content.decode()
        self.assertIn("الإحالة (اختياري)", html)
        self.assertIn('id="al-refer-q"', html)
        self.assertIn("ابحث عن شخص أو وحدة للإحالة", html)
        tree = html.split('id="al-refer-q"', 1)[1].split("المطلوب من المحال إليه", 1)[0]
        self.assertIn('name="refer_unit_ids" value="%d"' % self.units["dept_head"].id, tree)
        self.assertIn('name="refer_unit_ids" value="%d"' % self.units["employee"].id, tree)
        self.assertIn("(الوحدة كلها)", tree)
        self.assertIn('name="refer_user_ids" value="%d"' % self.u["colleague"].id, tree)
        self.assertIn("> colleague</label>", tree)  # الشخص تحت وحدته
        # وحدات قطاع آخر لا تظهر في الشجرة
        self.assertNotIn("وحدة القطاع ب", tree)

    def test_02_referral_tree_matches_the_routing_scope(self):
        tree = referral_tree(self.u["general_manager"])
        self.assertTrue(tree)
        self.assertIn(self.units["dept_head"], referral_units(self.u["general_manager"]))
        self.assertFalse(list(referral_tree(self.u["employee"])))  # موظف بلا دور: لا شجرة

    # ---- الإحالة إلى وحدة كاملة ----
    def test_03_referral_to_a_unit_reaches_every_member_of_that_unit(self):
        s = self.mk()
        r = self.refer(s, units=["employee"])
        self.assertEqual(r.status_code, 302)

        ref = LogReferral.objects.get(record=s)
        rec = ref.recipients.get()
        self.assertEqual(rec.target_unit, self.units["employee"])
        self.assertIsNone(rec.target_user_id)
        self.assertTrue(rec.is_unit)
        self.assertEqual(rec.status, LogReferralRecipient.Status.PENDING)
        self.assertEqual(ref.status, LogReferral.Status.PENDING)
        self.assertEqual(ref.target_label, "القسم")

        # العهدة تنتقل لمسؤول الوحدة عند الإحالة إليها كوحدة
        s.refresh_from_db()
        self.assertEqual(s.current_holder, self.u["section_head"])

        for who in ("colleague", "secretary"):
            html = self.cl(who).get(reverse("adminlog:inbox")).content.decode()
            self.assertIn(s.title, html)
            self.assertIn("الوحدة كلها", html)
        # عضو وحدة أخرى لا يرى الإحالة في وارده
        html = self.cl("dept_head").get(reverse("adminlog:inbox")).content.decode()
        self.assertNotIn(s.title, html)
        self.assertTrue(Notification.objects.filter(recipient=self.u["colleague"], title__icontains="وحدتك").exists())
        self.assertTrue(AuditLog.objects.filter(action="ADMINLOG_REFERRAL_CREATED").exists())

    def test_04_unit_member_receives_and_responds_on_behalf_of_the_unit(self):
        s = self.mk()
        self.refer(s, units=["employee"])
        ref = LogReferral.objects.get(record=s)
        rec = ref.recipients.get()

        r = self.cl("colleague").post(reverse("adminlog:referral_receive", args=[ref.id]),
                                      {"recipient": rec.id, "next": reverse("adminlog:inbox")})
        self.assertEqual(r.status_code, 302)
        rec.refresh_from_db()
        self.assertEqual(rec.status, LogReferralRecipient.Status.RECEIVED)
        self.assertEqual(rec.received_by, self.u["colleague"])
        s.refresh_from_db()
        self.assertEqual(s.current_holder, self.u["colleague"])

        self.cl("colleague").post(reverse("adminlog:referral_respond", args=[ref.id]),
                                  {"recipient": rec.id, "response_notes": "تمت المراجعة نيابة عن القسم"})
        rec.refresh_from_db()
        self.assertEqual(rec.status, LogReferralRecipient.Status.RESPONDED)
        ref.refresh_from_db()
        self.assertEqual(ref.status, LogReferral.Status.RESPONDED)
        reply = s.actions.filter(action_type__name="رد").first()
        self.assertIsNotNone(reply)
        self.assertEqual(reply.created_by, self.u["colleague"])
        s.refresh_from_db()
        self.assertEqual(s.current_holder, self.u["general_manager"])

    def test_05_member_of_another_unit_cannot_act_for_the_unit(self):
        s = self.mk()
        self.refer(s, units=["employee"])
        ref = LogReferral.objects.get(record=s)
        rec = ref.recipients.get()
        r = self.cl("dept_head").post(reverse("adminlog:referral_receive", args=[ref.id]), {"recipient": rec.id})
        self.assertEqual(r.status_code, 403)
        rec.refresh_from_db()
        self.assertEqual(rec.status, LogReferralRecipient.Status.PENDING)

    def test_06_named_recipient_step_is_his_alone_not_his_unit_colleagues(self):
        s = self.mk()
        self.refer(s, users=["colleague"])
        ref = LogReferral.objects.get(record=s)
        rec = ref.recipients.get()
        r = self.cl("secretary").post(reverse("adminlog:referral_receive", args=[ref.id]), {"recipient": rec.id})
        self.assertEqual(r.status_code, 403)

    def test_07_out_of_scope_unit_is_rejected(self):
        s = self.mk()
        r = self.refer(s, units=["other_sector"], follow=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("غير متاح لك للإحالة", r.content.decode())
        self.assertFalse(LogReferral.objects.filter(record=s).exists())
        self.assertEqual(s.actions.count(), 1)

    # ---- أكثر من محال إليه ----
    def test_08_multiple_recipients_each_get_a_row_and_their_own_step(self):
        s = self.mk()
        r = self.refer(s, users=["colleague", "secretary"], units=["dept_head"])
        self.assertEqual(r.status_code, 302)
        ref = LogReferral.objects.get(record=s)
        self.assertEqual(ref.recipients.count(), 3)
        self.assertEqual(ref.status, LogReferral.Status.PENDING)
        self.assertEqual(ref.target_user, self.u["colleague"])  # المحال إليه الأول في السجل
        self.assertEqual(sorted(r.target_label for r in ref.recipients.all()), sorted(
            ["colleague", "secretary", "الإدارة"]))

        for who in ("colleague", "secretary", "dept_head"):
            self.assertIn(s.title, self.cl(who).get(reverse("adminlog:inbox")).content.decode())

        # رد أحدهم لا يغلق الإحالة، والبقية تظل في الوارد
        first = ref.recipients.get(target_user=self.u["colleague"])
        self.cl("colleague").post(reverse("adminlog:referral_respond", args=[ref.id]),
                                  {"recipient": first.id, "response_notes": "أفدت"})
        ref.refresh_from_db()
        self.assertTrue(ref.is_open)
        self.assertEqual(ref.status, LogReferral.Status.RECEIVED)
        html = self.cl("secretary").get(reverse("adminlog:inbox")).content.decode()
        self.assertIn("بانتظار الاستلام", html)

        # بعد رد الجميع تُغلق الإحالة وتعود العهدة للمحيل
        for rec in ref.recipients.exclude(pk=first.pk):
            owner = "dept_head" if rec.is_unit else "secretary"
            self.cl(owner).post(reverse("adminlog:referral_respond", args=[ref.id]),
                                {"recipient": rec.id, "response_notes": "تم"})
        ref.refresh_from_db()
        self.assertEqual(ref.status, LogReferral.Status.RESPONDED)
        s.refresh_from_db()
        self.assertEqual(s.current_holder, self.u["general_manager"])

    def test_09_one_return_keeps_the_other_recipients_open(self):
        s = self.mk()
        self.refer(s, users=["colleague", "secretary"])
        ref = LogReferral.objects.get(record=s)
        first = ref.recipients.get(target_user=self.u["colleague"])
        self.cl("colleague").post(reverse("adminlog:referral_return", args=[ref.id]),
                                  {"recipient": first.id, "reason": "خارج اختصاصي"})
        ref.refresh_from_db()
        self.assertTrue(ref.is_open)
        self.assertNotEqual(ref.status, LogReferral.Status.RETURNED)
        self.assertIn(s.title, self.cl("secretary").get(reverse("adminlog:inbox")).content.decode())

        second = ref.recipients.get(target_user=self.u["secretary"])
        self.cl("secretary").post(reverse("adminlog:referral_return", args=[ref.id]),
                                  {"recipient": second.id, "reason": "خارج اختصاصي أيضاً"})
        ref.refresh_from_db()
        self.assertEqual(ref.status, LogReferral.Status.RETURNED)
        s.refresh_from_db()
        self.assertEqual(s.current_holder, self.u["general_manager"])

    # ---- الموظف العادي لا يحوّل ----
    def test_10_plain_employee_cannot_refer_at_all(self):
        s = self.mk(who="employee", title="موضوع الموظف")
        self.assertIn("لا يوجد أشخاص متاحون لك للإحالة",
                      self.cl("employee").get(reverse("adminlog:new")).content.decode())
        r = self.refer(s, who="employee", users=["colleague"], follow=True)
        self.assertIn("غير متاح لك للإحالة", r.content.decode())
        self.assertFalse(LogReferral.objects.filter(record=s).exists())
        self.assertEqual(s.actions.count(), 1)
        detail = self.cl("employee").get(reverse("adminlog:detail", args=[s.id])).content.decode()
        self.assertIn("لا يوجد أشخاص متاحون لك للإحالة", detail)

    # ---- الإحالة مع التسجيل إلى وحدة ----
    def test_11_create_form_accepts_a_unit_target(self):
        r = self.cl("general_manager").post(reverse("adminlog:new"), {
            "title": "طلب إلى القسم كوحدة", "tx": self.cls_id, "start_date": self.today, "note": "",
            "refer_unit_ids": [str(self.units["employee"].id)], "refer_required": "حصر المرفقات",
            "refer_state": str(self.state_id), "refer_due": self.due})
        self.assertEqual(r.status_code, 302)
        s = LogRecord.objects.get(subject__title="طلب إلى القسم كوحدة")
        ref = LogReferral.objects.get(record=s)
        self.assertEqual(ref.recipients.get().target_unit, self.units["employee"])
        self.assertIn(s.title, self.cl("colleague").get(reverse("adminlog:inbox")).content.decode())

    def test_12_create_form_rejects_a_unit_outside_the_scope(self):
        r = self.cl("general_manager").post(reverse("adminlog:new"), {
            "title": "محاولة خارج النطاق", "tx": self.cls_id, "start_date": self.today, "note": "",
            "refer_unit_ids": [str(self.units["other_sector"].id)], "refer_required": "حصر",
            "refer_state": str(self.state_id)})
        self.assertEqual(r.status_code, 200)
        self.assertIn("غير متاح لك للإحالة", r.content.decode())
        self.assertFalse(LogRecord.objects.filter(subject__title="محاولة خارج النطاق").exists())

    def test_13_unit_recipient_sees_the_record_after_referral(self):
        s = self.mk()
        self.assertEqual(self.cl("colleague").get(reverse("adminlog:detail", args=[s.id])).status_code, 404)
        self.refer(s, units=["employee"])
        body = self.cl("colleague").get(reverse("adminlog:detail", args=[s.id])).content.decode()
        self.assertIn("إحالة موجهة إليك", body)
        self.assertIn("إلى وحدتك", body)
        self.assertIn("تأكيد الاستلام", body)
