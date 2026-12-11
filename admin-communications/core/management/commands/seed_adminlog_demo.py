"""بيانات عرض للسجل الإداري: أربعة موضوعات بقصة واقعية وتواريخ متباعدة.

القصة: موظفون في قطاع الموارد البشرية بيسجّلوا موضوعات إدارية ويتابعوها على مدى شهر:
نقل اتنفّذ، تسوية مستحقات لسه بانتظار رد، شكوى متأخرة عن استحقاقها، وإجازة تحت الإجراء.
كل موضوع بيتكتب من نفس طبقة الكتابة الواحدة اللي بتكتب منها الشاشات، والتواريخ متباعدة
عشان الحالة والاستحقاق والتأخير يبانوا طبيعيين مش كلهم النهاردة.

آمن للتكرار: لو فيه صفوف سجل إداري ما بيعملش حاجة إلا بـ --force (بيمسح صفوف السجل فقط).
"""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from adminlog import referrals
from adminlog.models import ActionType, LogAction, LogRecord, State, SubjectClass
from subjects.models import Subject
from subjects.write_service import ADMIN_LOG, SubjectWriteService

TODAY = timezone.localdate()


def _day(offset):
    return TODAY - timedelta(days=offset)


class Command(BaseCommand):
    help = "يزرع بيانات عرض السجل الإداري (أربعة موضوعات بقصة وتواريخ متباعدة)."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="امسح صفوف السجل الإداري وازرع من جديد.")

    def handle(self, *args, **options):
        if LogRecord.objects.exists() and not options["force"]:
            self.stdout.write("بيانات السجل الإداري موجودة.")
            return
        User = get_user_model()
        names = ("transfers_emp", "transfers_sup", "settlements_sup", "penalties_sup", "hr_sec", "hr_head")
        users = {u.username: u for u in User.objects.filter(username__in=names)}
        missing = [n for n in names if n not in users]
        if missing:
            self.stdout.write("متخطى: حسابات العرض غير موجودة (%s)." % "، ".join(missing))
            return

        cls = {c.name: c for c in SubjectClass.objects.all()}
        types = {t.name: t for t in ActionType.objects.all()}
        states = {s.name: s for s in State.objects.all()}
        if not cls or not types or not states:
            self.stdout.write("متخطى: تصنيفات السجل الإداري غير مهيأة.")
            return
        for needed in ("تسجيل", "متابعة"):
            if needed not in types:
                self.stdout.write("متخطى: تصنيف الإجراء «%s» غير موجود." % needed)
                return

        with transaction.atomic():
            if options["force"]:
                from audit.models import ActivityLog

                old_ids = list(Subject.all_objects.filter(adminlog_record__isnull=False).values_list("id", flat=True))
                if old_ids:
                    ActivityLog.objects.filter(subject_id__in=old_ids).delete()
                    Subject.all_objects.filter(id__in=old_ids).delete()

            self._story_finished_transfer(users, cls, types, states)
            self._story_pending_settlement(users, cls, types, states)
            self._story_overdue_complaint(users, cls, types, states)
            self._story_leave_in_progress(users, cls, types, states)
        self.stdout.write("تم زرع بيانات السجل الإداري (٤ موضوعات).")

    # ---- أدوات ----
    def _record(self, *, title, classification, start, actor):
        unit = getattr(actor, "current_unit", None)
        subject = SubjectWriteService.create_subject(
            app=ADMIN_LOG, actor=actor, title=title,
            sector=unit.sector if unit is not None else None, org_unit=unit,
        )
        record = LogRecord.objects.create(subject=subject, classification=classification, start_date=start)
        LogAction.objects.create(record=record, action_type=ActionType.objects.get(name="تسجيل"),
                                 state=State.objects.get(name="جديد"), note="تسجيل الموضوع.",
                                 action_date=start, created_by=actor)
        return record

    def _shift_action(self, record, *, type_name, date, due=None):
        """تاريخ إجراء أنشأته خدمة الإحالة (بتاريخ اليوم) يُزحزح لتاريخ القصة، عشان التواريخ تتباعد."""
        qs = LogAction.objects.filter(record=record, action_type__name=type_name)
        action = qs.order_by("-id").first()
        if action is None:
            return
        action.action_date = date
        if due is not None:
            action.due_date = due
        action.save(update_fields=["action_date", "due_date"])

    def _action(self, record, *, type_name, state_name, note, date, actor, assigned_to=None, due=None):
        return LogAction.objects.create(
            record=record, action_type=ActionType.objects.get(name=type_name), state=State.objects.get(name=state_name),
            note=note, action_date=date, created_by=actor, assigned_to=assigned_to, due_date=due,
        )

    # ---- القصص ----
    def _story_finished_transfer(self, users, cls, types, states):
        """نقل اتعمل واتنفّذ خلال أسبوع: من التسجيل للإحالة للرد للإغلاق."""
        emp, sup = users["transfers_emp"], users["transfers_sup"]
        rec = self._record(title="طلب نقل أ. نادر إلى قسم التسويات", classification=cls.get("نقل") or cls["طلب"],
                           start=_day(34), actor=emp)
        ref = referrals.create_referral(
            subject=rec, referred_by=emp, target_users=[sup], required="دراسة الطلب وإبداء الرأي في النقل",
            state=states["تحت الإجراء"], action_date=_day(33), due_date=_day(30), note="إحالة لدراسة النقل.",
        )
        recipient = ref.recipients.first()
        referrals.acknowledge(recipient, sup)
        recipient.refresh_from_db()
        referrals.respond(recipient, sup, "النقل متاح بعد موافقة رئيس القسم المستقبِل، ولا يوجد مانع إداري.",
                          next_due=_day(28).isoformat())
        self._shift_action(rec, type_name="رد", date=_day(31), due=_day(28))
        self._action(rec, type_name="إغلاق", state_name="تم", date=_day(27), actor=sup,
                     note="تم النقل واستُكملت إجراءاته.")

    def _story_pending_settlement(self, users, cls, types, states):
        """تسوية مستحقات محالة ومنتظرة رد: الاستحقاق لسه جاي."""
        emp, sup = users["transfers_emp"], users["settlements_sup"]
        rec = self._record(title="تسوية مستحقات نهاية خدمة أ. منى", classification=cls.get("تسوية") or cls["طلب"],
                           start=_day(21), actor=emp)
        referrals.create_referral(
            subject=rec, referred_by=emp, target_users=[sup], required="مراجعة حساب المستحقات وإفادة بالمبلغ",
            state=states["تحت الإجراء"], action_date=_day(20), due_date=_day(-2), note="إحالة للمراجعة المالية.",
        )

    def _story_overdue_complaint(self, users, cls, types, states):
        """شكوى اتأخر استحقاقها: الإجراء الأخير فات موعده والموضوع لسه تحت الإجراء."""
        emp, sup = users["transfers_emp"], users["penalties_sup"]
        rec = self._record(title="شكوى أ. شريف من تأخر صرف البدل", classification=cls.get("شكوى") or cls["طلب"],
                           start=_day(12), actor=emp)
        ref = referrals.create_referral(
            subject=rec, referred_by=emp, target_users=[sup], required="فحص سبب التأخر والرد على الشكوى",
            state=states["تحت الإجراء"], action_date=_day(11), due_date=_day(8), note="إحالة للفحص.",
        )
        recipient = ref.recipients.first()
        referrals.acknowledge(recipient, sup)
        recipient.refresh_from_db()
        referrals.respond(recipient, sup, "التأخر بسبب مراجعة بيانات الحساب البنكي، وصُرف البدل بأثر رجعي.",
                          next_due=_day(4).isoformat())
        self._shift_action(rec, type_name="رد", date=_day(9), due=_day(4))
        self._action(rec, type_name="متابعة", state_name="تحت الإجراء", date=_day(3), actor=emp,
                     assigned_to=sup, due=_day(1),
                     note="متابعة إثبات الصرف مع الشئون المالية.")

    def _story_leave_in_progress(self, users, cls, types, states):
        """إجازة اعتيادية اتسجلت النهاردة من السكرتارية، ومتابعتها على مكتب رئيس القطاع."""
        sec, head = users["hr_sec"], users["hr_head"]
        rec = self._record(title="إجازة اعتيادية لسكرتارية قطاع الموارد البشرية", classification=cls.get("إجازة") or cls["طلب"],
                           start=_day(5), actor=sec)
        self._action(rec, type_name="متابعة", state_name="تحت الإجراء", date=_day(4), actor=sec,
                     assigned_to=head, due=_day(-3), note="متابعة اعتماد الإجازة من رئيس القطاع.")
