"""كل موضوع اتصالات بيبقى له صف في السجل من لحظة إنشائه: تصنيف افتراضي + تسجيل الموضوعات القديمة.

القرار (13 ديسمبر 2026): موضوع الاتصالات/المتابعة بيتسجل في السجل الإداري تلقائياً بنفس رقمه
وتاريخه، من غير خطوة تحويل ومن غير علامة فرق في شاشة السجل. التصنيف لما محدش اختاره هو
«غير مصنّف» (ترتيبه آخر قائمة التصنيفات عشان ما يزاحمش التصنيفات الحقيقية)، وأول إجراء
بياخد أول حالة مفعّلة («جديد») وأول نوع إجراء مفعّل («تسجيل»).

الترحيل بيمشي على الموضوعات الموجودة فعلاً اللي لسه ما لوشا صف معالجة، فمافيش موضوع قديم
بيغيب عن السجل بعد النشرة. آمن للتكرار، والرجوع للخلف لا يمسح أي صف.
"""
from django.db import migrations
from django.utils import timezone

UNCLASSIFIED_NAME = "غير مصنّف"
UNCLASSIFIED_SORT = 990
AUTO_NOTE = "تسجيل تلقائي عند إنشاء الموضوع في الاتصالات الإدارية."


def seed(apps, schema_editor):
    SubjectClass = apps.get_model("adminlog", "SubjectClass")
    ActionType = apps.get_model("adminlog", "ActionType")
    State = apps.get_model("adminlog", "State")
    LogRecord = apps.get_model("adminlog", "LogRecord")
    LogAction = apps.get_model("adminlog", "LogAction")
    Subject = apps.get_model("subjects", "Subject")

    cls, _ = SubjectClass.objects.get_or_create(
        name=UNCLASSIFIED_NAME, defaults={"sort": UNCLASSIFIED_SORT, "is_active": True}
    )
    state = (
        State.objects.filter(is_active=True, name="جديد").first()
        or State.objects.filter(is_active=True).order_by("sort", "id").first()
    )
    action_type = (
        ActionType.objects.filter(is_active=True, name="تسجيل").first()
        or ActionType.objects.filter(is_active=True).order_by("sort", "id").first()
    )

    recorded = set(LogRecord.objects.values_list("pk", flat=True))
    pending = Subject.objects.filter(comms_handled=True).exclude(pk__in=recorded)
    for subject in pending.iterator():
        day = timezone.localdate(subject.created_at) if subject.created_at else timezone.localdate()
        LogRecord.objects.create(subject_id=subject.pk, classification=cls, start_date=day)
        if state is None or action_type is None or subject.created_by_id is None:
            continue
        LogAction.objects.create(
            record_id=subject.pk, action_type=action_type, state=state, note=AUTO_NOTE, action_date=day,
            created_by_id=subject.created_by_id, assigned_to_id=subject.current_owner_id,
        )


class Migration(migrations.Migration):
    dependencies = [
        ("adminlog", "0008_seed_shared_subject_defaults"),
        ("subjects", "0019_subject_comms_handled"),
    ]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
