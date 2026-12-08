"""خدمة إحالات السجل الإداري.

تعيد استخدام منطق الإحالات في الاتصالات الإدارية في أبسط صورة تناسب السجل:
- الإحالة تُسجَّل كإجراء من نوع «إحالة» يحمل المستلم وتاريخ الاستحقاق، فيصبح المستلم هو
  المسؤول الحالي وتتغير الحالة بنفس منطق بقية الإجراءات (الحالة الحالية = حالة آخر إجراء).
- سجل الإحالة يظهر في «الوارد» لدى المحال إليه، ومنه يؤكد الاستلام أو يرد أو يُرجعها.
- كل خطوة تُقيَّد في سجل الحركة (إجراء باسم من نفّذها وتاريخه) وفي سجل التدقيق.
"""
from datetime import date

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from audit.services import AuditService
from notifications.models import Notification
from notifications.services import NotificationService

from .models import ActionType, LogAction, LogReferral, State
from .visibility import visible_subjects

REFERRAL_TYPE_NAME = "إحالة"
REPLY_TYPE_NAME = "رد"
FOLLOWUP_TYPE_NAME = "متابعة"


def referral_type():
    """تصنيف الإجراء الخاص بالإحالة (يُضاف في الترحيل 0004)."""
    return ActionType.objects.filter(name=REFERRAL_TYPE_NAME).first()


def _plain_type(name):
    """تصنيف إجراء عادي بالاسم، وأي تصنيف غير الإحالة كبديل إن غيّر مدير النظام الأسماء."""
    found = ActionType.objects.filter(name=name, is_active=True).first()
    if found is not None:
        return found
    return ActionType.objects.filter(is_active=True).exclude(name=REFERRAL_TYPE_NAME).order_by("sort", "id").first()


def _name(user):
    if user is None:
        return "—"
    return user.get_full_name() or user.username


def _audit(actor, action, referral, description):
    AuditService.log_audit(
        actor=actor,
        action=action,
        model_name="adminlog.LogReferral",
        object_id=referral.pk,
        after_state={"status": referral.status, "subject": referral.subject_id,
                     "target_user": referral.target_user_id, "required": referral.required[:200]},
        reason=description,
    )


def _notify(recipient, title, message, link_url, category=Notification.Category.INCOMING_REFERRAL):
    """تنبيه داخلي لا يُفشل الحفظ إن تعطّل، ولا يكشف عنوان الموضوع لمن لا يراه."""
    if recipient is None:
        return
    NotificationService.notify(recipient=recipient, title=title, message=message, category=category, link_url=link_url)


def referral_targets(user, subject=None):
    """المستخدمون الذين يجوز إحالة الموضوع إليهم: من شاشة «موضوع جديد» أو من صفحة الموضوع.

    نفس نطاق الإحالة المستخدم في الاتصالات الإدارية والمتابعة الإدارية (subjects.views._routing_scope):
    الهرمية للأسفل فقط مع عزل القطاعات والوحدات، فلا تُعرض كل حسابات النظام، ولا يُوسَّع نطاق
    رؤية أحد بما يخالف قواعد العزل. تُستخدم نفس الدالة في التحقق عند الحفظ أيضاً.
    """
    from django.contrib.auth import get_user_model

    from core.models import ConfidentialityLevel
    from organization.models import Sector
    from subjects.views import _routing_scope

    users = get_user_model().objects
    unit = getattr(user, "current_unit", None)
    sector = getattr(subject, "sector", None) if subject is not None else None
    if sector is None:
        sector = unit.sector if (unit is not None and unit.sector_id) else Sector.objects.filter(is_active=True).first()
    # أقل درجة سرية: الإحالة من شاشة التسجيل لا ترفع درجة السرية ولا تخفضها. إن لم تُضبط الدرجات
    # بعد يُستخدم مستوى غير محفوظ يخضع للهرمية، فلا تختفي القائمة بصمت.
    conf = ConfidentialityLevel.objects.filter(is_active=True, overrides_hierarchy=False).order_by("rank").first()
    if conf is None:
        conf = ConfidentialityLevel(rank=0, overrides_hierarchy=False)
    if sector is None:
        return users.none()
    user_ids, _unit_ids, _root = _routing_scope(user, sector, conf)
    if not user_ids:
        return users.none()
    return users.filter(id__in=user_ids, is_active=True).exclude(id=user.pk).select_related(
        "employee__current_unit").order_by("first_name", "last_name", "username")


def parse_create_referral(post, *, targets, action_date):
    """قراءة قسم الإحالة في نموذج «موضوع جديد». يرجع None إن لم تُطلب إحالة."""
    raw_target = (post.get("refer_target") or "").strip()
    if not raw_target:
        return None
    target = targets.filter(pk=raw_target).first() if raw_target.isdigit() else None
    if target is None:
        raise ValidationError("المحال إليه المختار غير متاح لك للإحالة.")
    required = (post.get("refer_required") or "").strip()
    if not required:
        raise ValidationError("اكتب المطلوب من المحال إليه.")
    raw_state = (post.get("refer_state") or "").strip()
    state = State.objects.filter(pk=raw_state, is_active=True).first() if raw_state.isdigit() else None
    if state is None:
        raise ValidationError("اختر الحالة بعد الإحالة.")
    due = None
    raw_due = (post.get("refer_due") or "").strip()
    if raw_due:
        try:
            due = date.fromisoformat(raw_due)
        except ValueError:
            raise ValidationError("اكتب تاريخ الاستحقاق بالصيغة الصحيحة (سنة-شهر-يوم).")
    if due is not None and action_date is not None and due < action_date:
        raise ValidationError("تاريخ الاستحقاق قبل تاريخ الموضوع.")
    return {"target_user": target, "required": required, "state": state, "action_date": action_date,
            "due_date": due, "note": (post.get("refer_note") or "").strip()}


def parse_referral_form(post, *, targets):
    """قراءة نموذج الإحالة من صفحة الموضوع. يرفع ValidationError بأول خطأ واضح للمستخدم.

    `targets` هي قائمة المسموح بإحالتهم لنفس المستخدم (referral_targets)، ويُتحقق منها هنا
    حتى لا يُتجاوز النطاق بطلب مُعدّل يدوياً.
    """
    raw_target = (post.get("target_user") or "").strip()
    if not raw_target:
        raise ValidationError("اختر المحال إليه.")
    target = targets.filter(pk=raw_target).first() if raw_target.isdigit() else None
    if target is None:
        raise ValidationError("المحال إليه المختار غير متاح لك للإحالة.")
    required = (post.get("required") or "").strip()
    if not required:
        raise ValidationError("اكتب المطلوب من المحال إليه.")
    raw_state = (post.get("state") or "").strip()
    state = State.objects.filter(pk=raw_state, is_active=True).first() if raw_state.isdigit() else None
    if state is None:
        raise ValidationError("اختر الحالة بعد الإحالة.")
    try:
        action_date = date.fromisoformat((post.get("action_date") or "").strip())
    except ValueError:
        raise ValidationError("اكتب تاريخ الإجراء.")
    due = None
    raw_due = (post.get("due_date") or "").strip()
    if raw_due:
        try:
            due = date.fromisoformat(raw_due)
        except ValueError:
            raise ValidationError("اكتب تاريخ الاستحقاق بالصيغة الصحيحة (سنة-شهر-يوم).")
    return {"target_user": target, "required": required, "state": state, "action_date": action_date,
            "due_date": due, "note": (post.get("note") or "").strip()}


@transaction.atomic
def create_referral(*, subject, referred_by, target_user, required, state, action_date, due_date=None, note=""):
    """تسجيل إحالة: إجراء من نوع «إحالة» + سجل إحالة في وارد المحال إليه."""
    rtype = referral_type()
    if rtype is None:
        raise ValidationError("تصنيف الإجراء «إحالة» غير موجود. أضفه من لوحة الإدارة.")
    if target_user.pk == referred_by.pk:
        raise ValidationError("لا يمكن إحالة الموضوع إلى نفسك.")
    if due_date and due_date < action_date:
        raise ValidationError("تاريخ الاستحقاق قبل تاريخ الإجراء.")
    action = LogAction.objects.create(
        subject=subject, action_type=rtype, state=state, note=note, action_date=action_date,
        created_by=referred_by, assigned_to=target_user, due_date=due_date,
    )
    referral = LogReferral.objects.create(
        subject=subject, action=action, referred_by=referred_by, target_user=target_user, required=required,
    )
    subject.refresh_current()
    _audit(referred_by, "ADMINLOG_REFERRAL_CREATED", referral,
           "إحالة الموضوع «%s» إلى %s: %s" % (subject.title, _name(target_user), required[:200]))
    due_text = due_date.strftime("%Y-%m-%d") if due_date else "غير محدد"
    if visible_subjects(target_user).filter(pk=subject.pk).exists():
        message = "أُحيل إليك الموضوع «%s» في السجل الإداري. المطلوب: %s · تاريخ الاستحقاق: %s." % (
            subject.title, required, due_text)
    else:
        message = "أُحيل إليك موضوع في السجل الإداري. المطلوب: %s · تاريخ الاستحقاق: %s." % (required, due_text)
    _notify(target_user, "إحالة جديدة في السجل الإداري", message, reverse("adminlog:inbox"))
    return referral


def _require_target(referral, user):
    """الاستلام والرد والإرجاع للمحال إليه نفسه فقط."""
    if not (user.is_superuser or referral.target_user_id == user.pk):
        raise PermissionDenied("هذه الإحالة ليست موجهة إليك.")
    if not visible_subjects(user).filter(pk=referral.subject_id).exists():
        raise PermissionDenied("غير مصرح لك بالوصول لهذا الموضوع.")


def _open_state(referral):
    """الحالة التي تُبنى عليها خطوة الرد/الإرجاع: الحالة الحالية للموضوع أو حالة الإحالة."""
    subject = referral.subject
    return subject.current_state or referral.action.state


@transaction.atomic
def acknowledge(referral, user):
    """تأكيد استلام الإحالة: تبقى في الوارد بوصف «تم الاستلام»."""
    _require_target(referral, user)
    if referral.status == LogReferral.Status.RETURNED:
        raise ValidationError("الإحالة مُرجعة إلى المحيل.")
    if referral.received_at is not None:
        return referral
    referral.status = LogReferral.Status.RECEIVED
    referral.received_at = timezone.now()
    referral.received_by = user
    referral.save(update_fields=["status", "received_at", "received_by"])
    _audit(user, "ADMINLOG_REFERRAL_RECEIVED", referral, "تأكيد استلام الإحالة بواسطة %s" % _name(user))
    _notify(referral.referred_by, "تم استلام الإحالة",
            "استلم %s الإحالة الخاصة بالموضوع «%s»." % (_name(user), referral.subject.title),
            reverse("adminlog:detail", args=[referral.subject_id]), Notification.Category.REFERRAL)
    return referral


@transaction.atomic
def respond(referral, user, response_notes):
    """تسجيل الإفادة: تُقيَّد كإجراء «رد» في سجل الحركة وتعود العهدة للمحيل."""
    _require_target(referral, user)
    notes = (response_notes or "").strip()
    if not notes:
        raise ValidationError("اكتب الرد / الإفادة.")
    if referral.status == LogReferral.Status.RETURNED:
        raise ValidationError("الإحالة مُرجعة إلى المحيل؛ لا يمكن تسجيل رد عليها.")
    if referral.status == LogReferral.Status.RESPONDED:
        raise ValidationError("تم تسجيل الرد على هذه الإحالة مسبقاً.")
    now = timezone.now()
    referral.status = LogReferral.Status.RESPONDED
    referral.responded_at = now
    referral.response_notes = notes
    if referral.received_at is None:
        referral.received_at = now
        referral.received_by = user
    referral.save(update_fields=["status", "responded_at", "response_notes", "received_at", "received_by"])

    reply_type = _plain_type(REPLY_TYPE_NAME)
    if reply_type is not None:
        LogAction.objects.create(
            subject=referral.subject, action_type=reply_type, state=_open_state(referral),
            note="إفادة على الإحالة: %s" % notes, action_date=timezone.localdate(),
            created_by=user, assigned_to=referral.referred_by, due_date=None,
        )
        referral.subject.refresh_current()
    _audit(user, "ADMINLOG_REFERRAL_RESPONDED", referral, "إفادة على الإحالة بواسطة %s: %s" % (_name(user), notes[:200]))
    _notify(referral.referred_by, "رد على إحالة",
            "أفاد %s في الموضوع «%s»: %s" % (_name(user), referral.subject.title, notes),
            reverse("adminlog:detail", args=[referral.subject_id]), Notification.Category.REPLY_MEMO)
    return referral


@transaction.atomic
def return_to_sender(referral, user, reason):
    """إرجاع الإحالة إلى المحيل بسبب مكتوب، وتعود العهدة إليه."""
    _require_target(referral, user)
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("اكتب سبب الإرجاع.")
    if referral.status in (LogReferral.Status.RESPONDED, LogReferral.Status.RETURNED):
        raise ValidationError("لا يمكن إرجاع إحالة تم الرد عليها أو أُرجعت مسبقاً.")
    now = timezone.now()
    referral.status = LogReferral.Status.RETURNED
    referral.returned_at = now
    referral.returned_reason = reason
    if referral.received_at is None:
        referral.received_at = now
        referral.received_by = user
    referral.save(update_fields=["status", "returned_at", "returned_reason", "received_at", "received_by"])

    follow_type = _plain_type(FOLLOWUP_TYPE_NAME)
    if follow_type is not None:
        LogAction.objects.create(
            subject=referral.subject, action_type=follow_type, state=_open_state(referral),
            note="أُرجعت الإحالة من %s: %s" % (_name(user), reason), action_date=timezone.localdate(),
            created_by=user, assigned_to=referral.referred_by, due_date=None,
        )
        referral.subject.refresh_current()
    _audit(user, "ADMINLOG_REFERRAL_RETURNED", referral, "إرجاع الإحالة بواسطة %s: %s" % (_name(user), reason[:200]))
    _notify(referral.referred_by, "إحالة مُرجعة",
            "أعاد %s الإحالة الخاصة بالموضوع «%s». السبب: %s" % (_name(user), referral.subject.title, reason),
            reverse("adminlog:detail", args=[referral.subject_id]), Notification.Category.REFERRAL)
    return referral
