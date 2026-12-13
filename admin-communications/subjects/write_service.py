"""طبقة الكتابة الواحدة للموضوعات المشتركة.

التلات تطبيقات (الاتصالات الإدارية، المتابعة الإدارية، السجل الإداري) بيكتبوا الموضوع من هنا
بس، فمفيش تطبيق بيعمل قواعد خاصة بيه على الجدول المشترك. اللي بيختلف بين التطبيقات هو
جدول المعالجة اللي بيمسك الموضوع بطريقته، والصلاحيات والعزل.

- الاتصالات الإدارية والمتابعة الإدارية: نفس الموضوع ونفس القواعد (المتابعة عرض للمدير
  على نفس السجل)، فبيمرّروا نفس الحقول اللي بتجمعها الشاشة.
- السجل الإداري: بياخد من شاشته العنوان والتصنيف وتاريخ البدء بس، وطبقة الكتابة هي اللي
  بتكمل حقول الموضوع المشترك المطلوبة بافتراضات التطبيق (نوع معاملة السجل، أقل سرية،
  أقل أولوية، وحدة المستخدم وقطاعها).
"""
from django.core.exceptions import ValidationError
from django.db import transaction

from core.models import ConfidentialityLevel, PriorityLevel, TransactionType

from .models import Subject
from .services import SubjectService

ADMIN_COMMS = "admin_comms"
FOLLOWUP = "followup"
ADMIN_LOG = "admin_log"

ADMIN_LOG_TX_CODE = "ADMIN_LOG"

APP_LABELS = {
    ADMIN_COMMS: "الاتصالات الإدارية",
    FOLLOWUP: "متابعة إدارية",
    ADMIN_LOG: "السجل الإداري",
}


def admin_log_transaction_type():
    """نوع معاملة السجل الإداري في الجدول المشترك (غير مفعّل، فلا يظهر في قوائم الاتصالات)."""
    return TransactionType.objects.filter(code=ADMIN_LOG_TX_CODE).first()


def lowest_confidentiality():
    """أقل درجة سرية مفعّلة، وبلا منع الاطلاع الهرمي، عشان مايغيّرش نطاق رؤية أحد."""
    return (
        ConfidentialityLevel.objects.filter(is_active=True, overrides_hierarchy=False).order_by("rank").first()
        or ConfidentialityLevel.objects.filter(is_active=True).order_by("rank").first()
        or ConfidentialityLevel.objects.get_or_create(
            code="NORMAL", defaults={"name": "عادي", "rank": 1, "overrides_hierarchy": False}
        )[0]
    )


def lowest_priority():
    """أقل أولوية مفعّلة. السجل الإداري ما كانش بيطلب أولوية، فلو الجدول فاضي بنهيّئ الافتراضي
    بدل ما نمنع التسجيل اللي كان شغال."""
    return (
        PriorityLevel.objects.filter(is_active=True).order_by("rank").first()
        or PriorityLevel.objects.get_or_create(code="NORMAL", defaults={"name": "عادي", "rank": 1, "sla_days": 7})[0]
    )


def _admin_log_defaults(*, actor, sector=None, org_unit=None):
    """حقول الموضوع المشترك اللي شاشة السجل الإداري مش بتجمعها."""
    unit = org_unit if org_unit is not None else getattr(actor, "current_unit", None)
    if sector is None and unit is not None:
        sector = unit.sector
    tx_type = admin_log_transaction_type()
    if tx_type is None:
        raise ValidationError("نوع معاملة السجل الإداري غير مهيأ في قاعدة البيانات.")
    conf = lowest_confidentiality()
    prio = lowest_priority()
    return {
        "transaction_type": tx_type,
        "sector": sector,
        "org_unit": unit,
        "confidentiality": conf,
        "priority": prio,
        "status": Subject.Status.NEW,
        "apply_sla_default": False,
        "direction": "",
        # موضوع السجل الجديد غير معالَج في الاتصالات، فلا يظهر في قوائمها حتى يُحوَّل إليها
        "comms_handled": False,
    }


class SubjectWriteService:
    """البوابة الوحيدة لإنشاء موضوع مشترك من أي تطبيق."""

    @staticmethod
    @transaction.atomic
    def create_subject(*, app: str, actor, title: str, **fields) -> Subject:
        if app not in APP_LABELS:
            raise ValidationError("تطبيق غير معروف لطبقة كتابة الموضوعات.")
        if app == ADMIN_LOG:
            defaults = _admin_log_defaults(
                actor=actor,
                sector=fields.pop("sector", None),
                org_unit=fields.pop("org_unit", None),
            )
            for key, value in defaults.items():
                fields.setdefault(key, value)
        return SubjectService.create_subject(title=title, created_by=actor, **fields)

    # اسم مقروء للاختبارات والتقارير: التطبيقات اللي بتعالج الموضوع فعلاً.
    @staticmethod
    def owning_apps(subject: Subject) -> list:
        apps = []
        if getattr(subject, "comms_handled", True):
            apps.append(ADMIN_COMMS)
            apps.append(FOLLOWUP)
        if hasattr(subject, "adminlog_record"):
            apps.append(ADMIN_LOG)
        return apps
