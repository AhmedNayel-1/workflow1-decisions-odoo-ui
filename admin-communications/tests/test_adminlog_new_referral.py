"""الإحالة داخل نموذج «موضوع جديد» في السجل الإداري: قسم اختياري يُنشئ الإحالة مع الموضوع."""
import tempfile
from datetime import timedelta

from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from adminlog.models import LogAction, LogReferral, LogRecord, State, SubjectClass
from adminlog.referrals import referral_targets
from audit.models import AuditLog
from core.models import ConfidentialityLevel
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
class NewSubjectReferralTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.u, cls.units = build()
        ConfidentialityLevel.objects.create(code="NORMAL", name="عادي", rank=1, overrides_hierarchy=False)
        cls.today = timezone.localdate().isoformat()
        cls.due = (timezone.localdate() + timedelta(days=5)).isoformat()
        cls.past = (timezone.localdate() - timedelta(days=1)).isoformat()
        cls.state_id = State.objects.get(name="تحت الإجراء").id
        cls.cls_id = _first_tx_id()

    def cl(self, who):
        c = Client()
        c.login(username=self.u[who].username, password="pw")
        return c

    def payload(self, **over):
        data = {"title": "طلب إحالة مع التسجيل", "tx": self.cls_id,
                "start_date": self.today, "note": "تسجيل الموضوع",
                "refer_user_ids": [str(self.u["colleague"].id)], "refer_required": "مراجعة المستندات وإبداء الرأي",
                "refer_state": str(self.state_id), "refer_due": self.due, "refer_note": "توجيه للمختص"}
        data.update(over)
        return data

    # ---- التسجيل والإحالة في خطوة واحدة ----
    def test_01_saving_creates_subject_and_referral_together(self):
        r = self.cl("admin").post(reverse("adminlog:new"), self.payload())
        self.assertEqual(r.status_code, 302)

        s = LogRecord.objects.get(subject__title="طلب إحالة مع التسجيل")
        ref = LogReferral.objects.get(record=s)
        self.assertEqual(ref.status, LogReferral.Status.PENDING)
        self.assertEqual(ref.target_user, self.u["colleague"])
        self.assertEqual(ref.referred_by, self.u["admin"])
        self.assertEqual(ref.required, "مراجعة المستندات وإبداء الرأي")
        self.assertEqual(ref.action.action_type.name, "إحالة")
        self.assertEqual(ref.action.note, "توجيه للمختص")
        self.assertEqual(ref.action.assigned_to, self.u["colleague"])

        s.refresh_from_db()
        self.assertEqual(s.current_holder, self.u["colleague"])
        self.assertEqual(s.due_date.isoformat(), self.due)
        self.assertEqual(s.current_state.name, "تحت الإجراء")
        self.assertEqual(s.actions.count(), 2)  # التسجيل + الإحالة

        html = self.cl("colleague").get(reverse("adminlog:inbox")).content.decode()
        self.assertIn("طلب إحالة مع التسجيل", html)
        self.assertIn("بانتظار الاستلام", html)
        self.assertIn("مراجعة المستندات وإبداء الرأي", html)

        self.assertTrue(Notification.objects.filter(recipient=self.u["colleague"],
                                                    title="إحالة جديدة في السجل الإداري").exists())
        self.assertTrue(AuditLog.objects.filter(action="ADMINLOG_REFERRAL_CREATED",
                                                actor_user=self.u["admin"]).exists())

    def test_02_saved_message_says_the_record_was_referred(self):
        r = self.cl("admin").post(reverse("adminlog:new"), self.payload(), follow=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("تم حفظ الموضوع وإحالته إلى المحال إليه.", r.content.decode())

    # ---- اختياري: بدون محال إليه يبقى السلوك القديم ----
    def test_03_without_recipient_saves_a_plain_subject(self):
        r = self.cl("employee").post(reverse("adminlog:new"), {
            "title": "موضوع بلا إحالة", "tx": self.cls_id, "start_date": self.today, "note": ""})
        self.assertEqual(r.status_code, 302)
        s = LogRecord.objects.get(subject__title="موضوع بلا إحالة")
        self.assertFalse(LogReferral.objects.filter(record=s).exists())
        self.assertEqual(s.actions.count(), 1)
        self.assertNotEqual(s.actions.first().action_type.name, "إحالة")
        self.assertEqual(s.current_holder, None)
        html = self.cl("employee").get(reverse("adminlog:browse") + "?saved=%d" % s.pk).content.decode()
        self.assertIn("تم حفظ الموضوع.", html)
        self.assertNotIn("تم حفظ الموضوع وإحالته", html)

    # ---- التحقق قبل الحفظ ----
    def test_04_required_text_is_mandatory(self):
        r = self.cl("admin").post(reverse("adminlog:new"), self.payload(refer_required="  "))
        self.assertEqual(r.status_code, 200)
        self.assertIn("اكتب المطلوب من المحال إليه.", r.content.decode())
        self.assertFalse(LogRecord.objects.filter(subject__title="طلب إحالة مع التسجيل").exists())

    def test_05_due_date_before_start_is_rejected(self):
        r = self.cl("admin").post(reverse("adminlog:new"), self.payload(refer_due=self.past))
        self.assertEqual(r.status_code, 200)
        self.assertIn("تاريخ الاستحقاق قبل تاريخ الموضوع.", r.content.decode())
        self.assertFalse(LogRecord.objects.exists())

    def test_06_recipient_outside_the_sender_scope_is_rejected(self):
        # موظف بلا دور قيادي: لا يظهر له أحد في نطاق الإحالة، ولا يُقبل مستلم مُرسل يدوياً
        self.assertEqual(list(referral_targets(self.u["employee"])), [])
        r = self.cl("employee").post(reverse("adminlog:new"), self.payload())
        self.assertEqual(r.status_code, 200)
        self.assertIn("غير متاح لك للإحالة", r.content.decode())
        self.assertFalse(LogRecord.objects.exists())
        self.assertFalse(LogReferral.objects.exists())

    def test_07_errors_keep_the_entered_referral_values(self):
        r = self.cl("admin").post(reverse("adminlog:new"), self.payload(refer_required=""))
        html = r.content.decode()
        self.assertIn("توجيه للمختص", html)  # الملاحظة المكتوبة لا تُفقد
        self.assertIn('value="%s"' % self.due, html)

    # ---- قائمة المحال إليهم تتبع قواعد النطاق ----
    def test_08_picker_lists_only_scope_targets(self):
        html = self.cl("admin").get(reverse("adminlog:new")).content.decode()
        self.assertIn("الإحالة (اختياري)", html)
        self.assertIn('id="al-refer-q"', html)  # مربع البحث في الشجرة
        picker = html.split('id="al-refer-q"', 1)[1].split("المطلوب من المحال إليه", 1)[0]
        self.assertIn('name="refer_user_ids" value="%d"' % self.u["colleague"].id, picker)
        self.assertIn('name="refer_required"', html)
        self.assertNotIn("لا يوجد أشخاص متاحون لك للإحالة", html)

    def test_09_picker_is_empty_when_the_user_has_no_scope(self):
        html = self.cl("employee").get(reverse("adminlog:new")).content.decode()
        self.assertIn("لا يوجد أشخاص متاحون لك للإحالة", html)
        self.assertNotIn('name="refer_user_ids" value=', html)

    def test_10_role_scoped_picker_excludes_other_sectors(self):
        from accounts.models import Role, UserRoleAssignment

        sh = Role.objects.create(code="SECTOR_HEAD", name="رئيس قطاع")
        UserRoleAssignment.objects.create(user=self.u["sector_head"], role=sh, org_unit=self.units["sector_head"])
        gm = Role.objects.create(code="GENERAL_MANAGER", name="مدير عام")
        UserRoleAssignment.objects.create(user=self.u["general_manager"], role=gm, org_unit=self.units["general_manager"])

        targets = list(referral_targets(self.u["sector_head"]))
        self.assertIn(self.u["general_manager"], targets)
        self.assertNotIn(self.u["other_sector"], targets)  # قطاع آخر: خارج نطاق الإحالة
        self.assertNotIn(self.u["employee"], targets)  # بلا دور: لا يستقبل إحالة من رئيس القطاع
        self.assertNotIn(self.u["sector_head"], targets)  # صاحب الشاشة ليس محالاً إليه

        html = self.cl("sector_head").get(reverse("adminlog:new")).content.decode()
        picker = html.split('id="al-refer-q"', 1)[1].split("المطلوب من المحال إليه", 1)[0]
        self.assertIn('name="refer_user_ids" value="%d"' % self.u["general_manager"].id, picker)
        self.assertNotIn('value="%d"' % self.u["other_sector"].id, picker)
