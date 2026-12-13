"""تسجيل موضوع الاتصالات في السجل الإداري تلقائياً عند إنشائه.

القرار (13 ديسمبر 2026، بكلامه: «لا يبان اتوماتيك. مش نفس الجدول اللى بيتسجل فيه فى قاعده
البيانات» ثم «على طول»): أي موضوع بيتسجل في الاتصالات الإدارية أو المتابعة الإدارية بيبقى
له صف معالجة حقيقي في جدول السجل (adminlog.LogRecord) من لحظة إنشائه، بنفس رقم الموضوع
وتاريخه، من غير خطوة زيادة ومن غير علامة فرق بين «مسجل» و«غير مسجل» في شاشة السجل.

التصنيف والحالة لما محدش اختارهم:
- التصنيف: «غير مصنّف» (صف في جدول تصنيفات السجل، ترتيبه آخر القائمة عشان ما يزاحمش
  التصنيفات الحقيقية في القوائم). يتغيّر بعد كده من شاشة تحويل الموضوع للسجل.
- الحالة: «جديد» لو موجودة ومفعّلة، وإلا أول حالة مفعّلة بترتيبها.
- نوع الإجراء الأول: «تسجيل» لو موجود ومفعّل، وإلا أول نوع إجراء مفعّل.

الكتابة idempotent: لو للموضوع صف معالجة بالفعل ما بيتعملش صف تاني.
"""
from django.db import transaction
from django.utils import timezone

from .models import ActionType, LogAction, LogRecord, State, SubjectClass

UNCLASSIFIED_NAME = "غير مصنّف"
UNCLASSIFIED_SORT = 990
AUTO_NOTE = "تسجيل تلقائي عند إنشاء الموضوع في الاتصالات الإدارية."
DEFAULT_STATE_NAME = "جديد"
DEFAULT_ACTION_TYPE_NAME = "تسجيل"


def unclassified_class():
    """تصنيف «غير مصنّف»: موجود من الترحيل، وبيُنشأ هنا لو اتمسح أو اتعملت قاعدة جديدة."""
    cls, _ = SubjectClass.objects.get_or_create(
        name=UNCLASSIFIED_NAME, defaults={"sort": UNCLASSIFIED_SORT, "is_active": True}
    )
    return cls


def class_for_transaction(transaction_type):
    """تصنيف السجل بقى هو نوع المعاملة نفسه: صف تصنيف بنفس الاسم لصفوف السجل القديمة والقوائم."""
    if transaction_type is None:
        return unclassified_class()
    cls, _ = SubjectClass.objects.get_or_create(
        name=transaction_type.name, defaults={"sort": 500, "is_active": True}
    )
    return cls


def is_unclassified(record) -> bool:
    return record is not None and record.classification_id is not None and record.classification.name == UNCLASSIFIED_NAME


def default_state():
    return (
        State.objects.filter(is_active=True, name=DEFAULT_STATE_NAME).first()
        or State.objects.filter(is_active=True).order_by("sort", "id").first()
    )


def default_action_type():
    return (
        ActionType.objects.filter(is_active=True, name=DEFAULT_ACTION_TYPE_NAME).first()
        or ActionType.objects.filter(is_active=True).order_by("sort", "id").first()
    )


@transaction.atomic
def auto_register(subject, actor=None):
    """يفتح لموضوع الاتصالات صف معالجة في السجل، بنفس الرقم والتاريخ. يرجع الصف أو None."""
    if subject is None:
        return None
    existing = LogRecord.objects.filter(pk=subject.pk).first()
    if existing is not None:
        return existing
    day = timezone.localdate(subject.created_at) if getattr(subject, "created_at", None) else timezone.localdate()
    record = LogRecord.objects.create(
        subject=subject, classification=class_for_transaction(getattr(subject, "transaction_type", None)), start_date=day
    )
    state = default_state()
    action_type = default_action_type()
    created_by = actor or getattr(subject, "created_by", None)
    if state is not None and action_type is not None and created_by is not None:
        LogAction.objects.create(
            record=record, action_type=action_type, state=state, note=AUTO_NOTE, action_date=day,
            created_by=created_by, assigned_to=getattr(subject, "current_owner", None) or created_by,
        )
    return record
