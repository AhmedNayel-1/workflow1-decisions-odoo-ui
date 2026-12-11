"""توزيع أوقات مراحل المواضيع التجريبية على مدة حياتها الحقيقية.

بيانات العرض تُهيَّأ دفعة واحدة، فتُكتب كل انتقالات الحالة في نفس اللحظة وتظهر مدة
كل مرحلة «أقل من دقيقة». هذه الدالة تُعيد توزيع أوقات الانتقالات بالتساوي بين وقت
إنشاء الموضوع والآن، وتُطابق سجل النشاط معها. لا تُغيّر أي محتوى أو أشخاص أو حالات.
"""
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

MIN_SPAN = timedelta(hours=1)

# أرقام مواضيع العرض الخمسة التي ينشئها seed_demo_data عند قاعدة بيانات فارغة.
DEMO_SUBJECT_NUMBER_RE = r"^INT-\d{4}-0000[1-5]$"


def demo_subjects():
    """المواضيع التجريبية فقط، وفي قاعدة بيانات العرض فقط.

    الترحيلات التي تستدعي هذه الدوال تُطبَّق على أي قاعدة بيانات، فوجب حصرها ميكانيكيًا:
    لا تعمل إلا إذا كان مبدّل حسابات العرض مفعّلًا (لا يكون كذلك خارج المعاينة)،
    ثم على أرقام مواضيع العرض الخمسة وحدها. أي موضوع آخر لا يُمسّ.
    """
    from subjects.models import Subject

    if not getattr(settings, "DEMO_ACCOUNT_SWITCHER", False):
        return Subject.objects.none()
    return Subject.objects.filter(internal_number__regex=DEMO_SUBJECT_NUMBER_RE)


# أيام الاستحقاق بعد تاريخ التسجيل لكل سيناريو عرض (1 = INT-2026-00001 ...).
# الاستحقاق يُحسب من تاريخ التسجيل دائمًا، فلا يسبقه أبدًا.
DEMO_DUE_OFFSET_DAYS = {1: 2, 2: 1, 3: 3, 4: 4, 5: 1}


def demo_due_date(registered_on, number: int):
    """تاريخ الاستحقاق لموضوع عرض: تاريخ التسجيل + أيام السيناريو (يوم واحد على الأقل)."""
    offset = max(1, DEMO_DUE_OFFSET_DAYS.get(number, 1))
    return registered_on + timedelta(days=offset)


def fix_demo_due_dates(dry_run: bool = False):
    """يجعل استحقاق مواضيع العرض لاحقًا لتاريخ تسجيلها، محسوبًا منه."""
    from subjects.models import Subject

    changed = []
    with transaction.atomic():
        for subject in demo_subjects().order_by("id"):
            number = int(subject.internal_number.rsplit("-", 1)[-1])
            target = demo_due_date(timezone.localtime(subject.created_at).date(), number)
            if subject.due_date == target:
                continue
            changed.append({"subject": subject.internal_number, "was": subject.due_date, "now": target})
            if not dry_run:
                Subject.objects.filter(pk=subject.pk).update(due_date=target)
        if dry_run:
            transaction.set_rollback(True)
    return changed


def spread_demo_stage_times(dry_run: bool = False):
    from audit.models import ActivityLog
    from subjects.models import Subject, SubjectStatusHistory

    now = timezone.now()
    report = []
    with transaction.atomic():
        for subject in demo_subjects().order_by("id"):
            rows = list(SubjectStatusHistory.objects.filter(subject_id=subject.id).order_by("changed_at", "id"))
            if len(rows) < 2:
                continue
            t0 = subject.created_at
            span = now - t0
            if span < MIN_SPAN:
                continue
            transitions = rows[1:]
            if (transitions[-1].changed_at - t0) > max(MIN_SPAN, span * 0.05):
                continue  # موزّعة بالفعل
            m = len(transitions)
            new_times = [t0 + span * (k + 1) / (m + 1) for k in range(m)]
            changes = list(
                ActivityLog.objects.filter(subject_id=subject.id, action_type="SUBJECT_STATUS_CHANGED").order_by("created_at", "id")
            )
            if not dry_run:
                SubjectStatusHistory.objects.filter(pk=rows[0].pk).update(changed_at=t0)
                for row, when in zip(transitions, new_times):
                    SubjectStatusHistory.objects.filter(pk=row.pk).update(changed_at=when)
                for entry, when in zip(changes, new_times):
                    ActivityLog.objects.filter(pk=entry.pk).update(created_at=when)
                # سجل التعليق يتبع آخر انتقال إلى «معلق» حتى لا يتناقض السرد
                suspended_at = None
                for row, when in zip(transitions, new_times):
                    if row.to_status == "SUSPENDED":
                        suspended_at = when
                if suspended_at is not None:
                    ActivityLog.objects.filter(
                        subject_id=subject.id, action_type__in=("SUBJECT_SUSPENDED",)
                    ).update(created_at=suspended_at)
                    from subjects.models import SubjectSuspension
                    SubjectSuspension.objects.filter(subject_id=subject.id).update(created_at=suspended_at)
            report.append(
                {
                    "subject": subject.internal_number,
                    "status": subject.status,
                    "created": t0,
                    "transitions": [(row.to_status, when) for row, when in zip(transitions, new_times)],
                    "activity_rows_moved": len(changes),
                }
            )
        if dry_run:
            transaction.set_rollback(True)
    return report


def align_suspension_times():
    """يضبط وقت سجل التعليق على وقت انتقال الحالة إلى «معلق» حتى يتفق السرد."""
    from audit.models import ActivityLog
    from subjects.models import SubjectStatusHistory, SubjectSuspension

    moved = 0
    with transaction.atomic():
        for row in SubjectStatusHistory.objects.filter(
            to_status="SUSPENDED", subject__in=demo_subjects()
        ).select_related("subject"):
            moved += ActivityLog.objects.filter(
                subject_id=row.subject_id, action_type="SUBJECT_SUSPENDED"
            ).update(created_at=row.changed_at)
            moved += SubjectSuspension.objects.filter(subject_id=row.subject_id).update(suspended_at=row.changed_at)
    return moved
