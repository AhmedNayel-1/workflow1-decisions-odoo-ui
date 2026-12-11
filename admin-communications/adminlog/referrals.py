"""خدمة إحالات السجل الإداري.

تعيد استخدام منطق الإحالات في الاتصالات الإدارية في أبسط صورة تناسب السجل:
- الإحالة تُسجَّل كإجراء من نوع «إحالة» يحمل تاريخ الاستحقاق، ويُسجَّل مستلموها (شخص أو وحدة أو
  أكثر) بنفس نموذج Referral/ReferralRecipient، فتظهر في «وارد» كل منهم.
- مستلم الوحدة يستلم ويرد نيابة عن وحدته أيُّ موظف حالي فيها، بنفس قاعدة الاتصالات الإدارية
  (`target_unit == user.current_unit` و`target_user` فارغ)، والمستلم الشخصي هو صاحب الخطوة وحده.
- كل خطوة تُقيَّد في سجل الحركة (إجراء باسم من نفّذها وتاريخه) وفي سجل التدقيق.
"""
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from audit.services import AuditService
from notifications.models import Notification
from notifications.services import NotificationService

from .models import ActionType, LogAction, LogReferral, LogReferralRecipient, State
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
                     "targets": [r.target_label for r in referral.recipients.all()],
                     "required": referral.required[:200]},
        reason=description,
    )


def _notify(recipient, title, message, link_url, category=Notification.Category.INCOMING_REFERRAL):
    """تنبيه داخلي لا يُفشل الحفظ إن تعطّل، ولا يكشف عنوان الموضوع لمن لا يراه."""
    if recipient is None:
        return
    NotificationService.notify(recipient=recipient, title=title, message=message, category=category, link_url=link_url)


def _scope_sector_conf(user, subject=None):
    """القطاع ودرجة السرية اللازمان لحساب نطاق الإحالة، بنفس ما تفعله شاشات الاتصالات الإدارية."""
    from core.models import ConfidentialityLevel
    from organization.models import Sector

    unit = getattr(user, "current_unit", None)
    sector = getattr(subject, "sector", None) if subject is not None else None
    if sector is None:
        sector = unit.sector if (unit is not None and unit.sector_id) else Sector.objects.filter(is_active=True).first()
    # أقل درجة سرية: الإحالة من شاشة التسجيل لا ترفع درجة السرية ولا تخفضها. إن لم تُضبط الدرجات
    # بعد يُستخدم مستوى غير محفوظ يخضع للهرمية، فلا تختفي القائمة بصمت.
    conf = ConfidentialityLevel.objects.filter(is_active=True, overrides_hierarchy=False).order_by("rank").first()
    if conf is None:
        conf = ConfidentialityLevel(rank=0, overrides_hierarchy=False)
    return sector, conf


def referral_scope(user, subject=None):
    """نطاق الإحالة: (معرفات الأشخاص، معرفات الوحدات) المسموح إحالة الموضوع إليهم.

    نفس نطاق الاتصالات الإدارية والمتابعة الإدارية (subjects.views._routing_scope):
    الهرمية للأسفل فقط مع عزل القطاعات والوحدات، فلا تُعرض كل حسابات النظام.
    """
    from subjects.views import _routing_scope

    sector, conf = _scope_sector_conf(user, subject)
    if sector is None:
        return set(), set()
    user_ids, unit_ids, _root = _routing_scope(user, sector, conf)
    return set(user_ids or ()), set(unit_ids or ())


def referral_tree(user, subject=None):
    """شجرة التوجيه كما تظهر في الاتصالات الإدارية: وحدات قابلة للاختيار وأشخاص تحتها بمسمياتهم."""
    from subjects.views import _routing_tree

    sector, conf = _scope_sector_conf(user, subject)
    if sector is None:
        return []
    return _routing_tree(user, sector, conf)


def referral_targets(user, subject=None):
    """المستخدمون الذين يجوز إحالة الموضوع إليهم: من شاشة «موضوع جديد» أو من صفحة الموضوع.

    تُستخدم نفس الدالة في التحقق عند الحفظ أيضاً، فلا يُتجاوز النطاق بطلب مُعدّل يدوياً.
    """
    user_ids, _unit_ids = referral_scope(user, subject)
    if not user_ids:
        return get_user_model().objects.none()
    return get_user_model().objects.filter(id__in=user_ids, is_active=True).exclude(id=user.pk).select_related(
        "employee__current_unit").order_by("first_name", "last_name", "username")


def referral_units(user, subject=None):
    """الوحدات التي يجوز إحالة الموضوع إليها كوحدة كاملة (نفس نطاق الشجرة)."""
    from organization.models import OrgUnit

    _user_ids, unit_ids = referral_scope(user, subject)
    if not unit_ids:
        return OrgUnit.objects.none()
    return OrgUnit.objects.filter(id__in=unit_ids, is_active=True).order_by("name")


def _read_targets(post, *, targets, units, prefix=""):
    """قراءة المستلمين المختارين من الشجرة (أشخاصاً ووحدات) والتحقق من نطاقهم.

    أسماء الحقول: <prefix>user_ids و<prefix>unit_ids. يرفع ValidationError بأول خطأ واضح.
    """
    raw_users = [x for x in post.getlist("%suser_ids" % prefix) if str(x).isdigit()]
    raw_units = [x for x in post.getlist("%sunit_ids" % prefix) if str(x).isdigit()]
    if not raw_users and not raw_units:
        raise ValidationError("اختر المحال إليه أو الوحدة المحال إليها.")
    user_ids = [int(x) for x in raw_users]
    unit_ids = [int(x) for x in raw_units]
    allowed_users = set(targets.filter(pk__in=user_ids).values_list("id", flat=True))
    allowed_units = set(units.filter(pk__in=unit_ids).values_list("id", flat=True))
    if set(user_ids) - allowed_users or set(unit_ids) - allowed_units:
        raise ValidationError("المحال إليه المختار غير متاح لك للإحالة.")
    return (list(targets.model.objects.filter(id__in=user_ids, is_active=True).order_by("first_name", "last_name", "username")),
            list(units.model.objects.filter(id__in=unit_ids, is_active=True).order_by("name")))


def _read_common(post, *, state_prefix="", due_prefix="", required_field="required"):
    required = (post.get(required_field) or "").strip()
    if not required:
        raise ValidationError("اكتب المطلوب من المحال إليه.")
    raw_state = (post.get("%sstate" % state_prefix) or "").strip()
    state = State.objects.filter(pk=raw_state, is_active=True).first() if raw_state.isdigit() else None
    if state is None:
        raise ValidationError("اختر الحالة بعد الإحالة.")
    return required, state


def _read_due(post, field="due_date"):
    raw_due = (post.get(field) or "").strip()
    if not raw_due:
        return None
    try:
        return date.fromisoformat(raw_due)
    except ValueError:
        raise ValidationError("اكتب تاريخ الاستحقاق بالصيغة الصحيحة (سنة-شهر-يوم).")


def parse_create_referral(post, *, targets, units, action_date):
    """قراءة قسم الإحالة في نموذج «موضوع جديد». يرجع None إن لم تُطلب إحالة."""
    if not (post.getlist("refer_user_ids") or post.getlist("refer_unit_ids")):
        return None
    target_users, target_units = _read_targets(post, targets=targets, units=units, prefix="refer_")
    required, state = _read_common(post, state_prefix="refer_", due_prefix="refer_", required_field="refer_required")
    due = _read_due(post, "refer_due")
    if due is not None and action_date is not None and due < action_date:
        raise ValidationError("تاريخ الاستحقاق قبل تاريخ الموضوع.")
    return {"target_users": target_users, "target_units": target_units, "required": required, "state": state,
            "action_date": action_date, "due_date": due, "note": (post.get("refer_note") or "").strip()}


def parse_referral_form(post, *, targets, units):
    """قراءة نموذج الإحالة من صفحة الموضوع. يرفع ValidationError بأول خطأ واضح للمستخدم.

    `targets`/`units` هما نطاق المحيل نفسه (referral_targets / referral_units)، ويُتحقق منهما هنا
    حتى لا يُتجاوز النطاق بطلب مُعدّل يدوياً.
    """
    target_users, target_units = _read_targets(post, targets=targets, units=units, prefix="target_")
    required, state = _read_common(post)
    try:
        action_date = date.fromisoformat((post.get("action_date") or "").strip())
    except ValueError:
        raise ValidationError("اكتب تاريخ الإجراء.")
    due = _read_due(post)
    return {"target_users": target_users, "target_units": target_units, "required": required, "state": state,
            "action_date": action_date, "due_date": due, "note": (post.get("note") or "").strip()}


def _unit_members(unit):
    """موظفو الوحدة الحاليون الذين يستطيعون استلام إحالة موجهة إلى الوحدة (نفس قاعدة الوارد)."""
    return get_user_model().objects.filter(is_active=True, employee__current_unit=unit)


def _holder_for(target_users, target_units, fallback):
    """من تُسند إليه عهدة الموضوع عند الإحالة: أول شخص بالاسم، وإلا مسؤول الوحدة، وإلا المحيل."""
    if target_users:
        return target_users[0]
    for unit in target_units:
        manager = getattr(unit, "manager_employee", None)
        if manager is not None and getattr(manager, "user_account", None) is not None and manager.user_account.is_active:
            return manager.user_account
    return fallback


def next_holder(referral, fallback):
    """من تنتقل إليه العهدة بعد خطوة: أول مستلم لم ينتهِ بعد، وإلا المحيل."""
    for rec in referral.recipients.all():
        if not rec.is_open:
            continue
        if rec.target_user_id:
            return rec.target_user
        manager = getattr(rec.target_unit, "manager_employee", None) if rec.target_unit_id else None
        if manager is not None and getattr(manager, "user_account", None) is not None and manager.user_account.is_active:
            return manager.user_account
    return fallback


@transaction.atomic
def create_referral(*, subject, referred_by, target_users=(), target_units=(), required, state, action_date,
                    due_date=None, note=""):
    """تسجيل إحالة: إجراء من نوع «إحالة» + مستلمون في «وارد» كل منهم."""
    rtype = referral_type()
    if rtype is None:
        raise ValidationError("تصنيف الإجراء «إحالة» غير موجود. أضفه من لوحة الإدارة.")
    target_users = [u for u in target_users if u is not None]
    target_units = [u for u in target_units if u is not None]
    if not target_users and not target_units:
        raise ValidationError("اختر المحال إليه أو الوحدة المحال إليها.")
    if any(u.pk == referred_by.pk for u in target_users):
        raise ValidationError("لا يمكن إحالة الموضوع إلى نفسك.")
    if due_date and due_date < action_date:
        raise ValidationError("تاريخ الاستحقاق قبل تاريخ الإجراء.")
    if due_date and subject.start_date and due_date < subject.start_date:
        raise ValidationError("تاريخ الاستحقاق قبل تاريخ بدء الموضوع.")
    holder = _holder_for(target_users, target_units, referred_by)
    action = LogAction.objects.create(
        subject=subject, action_type=rtype, state=state, note=note, action_date=action_date,
        created_by=referred_by, assigned_to=holder, due_date=due_date,
    )
    referral = LogReferral.objects.create(
        subject=subject, action=action, referred_by=referred_by,
        target_user=(target_users[0] if target_users else None), required=required,
    )
    order = 1
    for user in target_users:
        LogReferralRecipient.objects.create(referral=referral, sequence_order=order, target_user=user)
        order += 1
    for unit in target_units:
        LogReferralRecipient.objects.create(referral=referral, sequence_order=order, target_unit=unit)
        order += 1
    referral.refresh_status()
    subject.refresh_current()
    targets_text = "، ".join([_name(u) for u in target_users] + [u.name for u in target_units])
    _audit(referred_by, "ADMINLOG_REFERRAL_CREATED", referral,
           "إحالة الموضوع «%s» إلى %s: %s" % (subject.title, targets_text, required[:200]))
    due_text = due_date.strftime("%Y-%m-%d") if due_date else "غير محدد"
    notified = set()
    for user in target_users:
        if visible_subjects(user).filter(pk=subject.pk).exists():
            message = "أُحيل إليك الموضوع «%s» في السجل الإداري. المطلوب: %s · تاريخ الاستحقاق: %s." % (
                subject.title, required, due_text)
        else:
            message = "أُحيل إليك موضوع في السجل الإداري. المطلوب: %s · تاريخ الاستحقاق: %s." % (required, due_text)
        _notify(user, "إحالة جديدة في السجل الإداري", message, reverse("adminlog:inbox"))
        notified.add(user.pk)
    for unit in target_units:
        for member in _unit_members(unit).exclude(pk__in=notified):
            if not visible_subjects(member).filter(pk=subject.pk).exists():
                continue
            _notify(member, "إحالة جديدة في السجل الإداري إلى وحدتك",
                    "أُحيل إلى وحدتك (%s) الموضوع «%s» في السجل الإداري. المطلوب: %s · تاريخ الاستحقاق: %s." % (
                        unit.name, subject.title, required, due_text),
                    reverse("adminlog:inbox"))
            notified.add(member.pk)
    return referral


def can_act_for(recipient, user):
    """من ينفّذ استلام/رد/إرجاع: المحال إليه بالاسم، أو أي موظف حالي في الوحدة المحال إليها.

    نفس قاعدة الاتصالات الإدارية في تحديد خطوة المستخدم على الموضوع (_my_active_recipient):
    الخطوة الشخصية لصاحبها فقط، وخطوة الوحدة لمن وحدته الحالية هي الوحدة المحال إليها.
    """
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "is_superuser", False) or getattr(user, "is_system_admin", False):
        return True
    if recipient.target_user_id:
        return recipient.target_user_id == user.pk
    unit = getattr(user, "current_unit", None)
    return recipient.target_unit_id is not None and unit is not None and unit.pk == recipient.target_unit_id


def recipient_for(referral, user):
    """الخطوة المفتوحة للمستخدم على الإحالة: باسمه أولاً ثم لوحدته (كما في الوارد)."""
    if not getattr(user, "is_authenticated", False):
        return None
    unit = getattr(user, "current_unit", None)
    candidates = []
    for rec in referral.recipients.all():
        if not rec.is_open:
            continue
        if rec.target_user_id == user.pk:
            return rec
        if unit is not None and rec.is_unit and rec.target_unit_id == unit.pk:
            candidates.append(rec)
    return candidates[0] if candidates else None


def _require_recipient(recipient, user):
    if not can_act_for(recipient, user):
        raise PermissionDenied("هذه الإحالة ليست موجهة إليك.")
    if not visible_subjects(user).filter(pk=recipient.referral.subject_id).exists():
        raise PermissionDenied("غير مصرح لك بالوصول لهذا الموضوع.")


def _open_state(referral):
    """الحالة التي تُبنى عليها خطوة الرد/الإرجاع: الحالة الحالية للموضوع أو حالة الإحالة."""
    subject = referral.subject
    return subject.current_state or referral.action.state


def _followup_due(referral):
    """استحقاق الإجراء التالي بعد الرد أو الإرجاع: لاحق دائمًا لتاريخ الخطوة.

    يُحتفظ باستحقاق الإحالة ما دام في المستقبل، وإلا صار الاستحقاق غدًا، فلا يخرج
    الإجراء التالي بلا تاريخ استحقاق ولا بتاريخ سابق لتاريخ تسجيله.
    """
    today = timezone.localdate()
    due = referral.action.due_date
    if due and due > today:
        return due
    return today + timedelta(days=1)


def _parse_next_due(raw):
    """استحقاق الخطوة التالية كما يختاره المستلم: فارغ يعني الإبقاء على الاستحقاق الحالي.

    لا قيد على التاريخ المختار: أي تاريخ يقبله المستلم يُحفظ كما هو. التحقق هنا على الصيغة فقط.
    """
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise ValidationError("اكتب استحقاق الخطوة التالية بالصيغة الصحيحة (سنة-شهر-يوم).")


def _record_step_action(referral, *, user, action_type_name, note, assigned_to, due_date=None):
    """تسجيل خطوة الرد/الإرجاع كإجراء في سجل الحركة ورد العهدة إلى من عليه الدور."""
    step_type = _plain_type(action_type_name)
    if step_type is None:
        return None
    action = LogAction.objects.create(
        subject=referral.subject, action_type=step_type, state=_open_state(referral),
        note=note, action_date=timezone.localdate(), created_by=user, assigned_to=assigned_to,
        due_date=due_date or _followup_due(referral),
    )
    referral.subject.refresh_current()
    return action


@transaction.atomic
def acknowledge(recipient, user):
    """تأكيد استلام الإحالة: تبقى في الوارد بوصف «تم الاستلام»، وتنتقل العهدة لمن استلم فعلياً."""
    _require_recipient(recipient, user)
    referral = recipient.referral
    if recipient.status == LogReferralRecipient.Status.RETURNED:
        raise ValidationError("الإحالة مُرجعة إلى المحيل.")
    if recipient.received_at is not None:
        return referral
    recipient.status = LogReferralRecipient.Status.RECEIVED
    recipient.received_at = timezone.now()
    recipient.received_by = user
    recipient.save(update_fields=["status", "received_at", "received_by"])
    referral.refresh_status()
    # العهدة تنتقل لمن استلم فعلياً ما دامت الإحالة هي آخر إجراء على الموضوع
    latest = referral.subject.latest_action()
    if latest is not None and latest.pk == referral.action_id:
        referral.action.assigned_to = user
        referral.action.save(update_fields=["assigned_to"])
        referral.subject.refresh_current()
    _audit(user, "ADMINLOG_REFERRAL_RECEIVED", referral,
           "تأكيد استلام الإحالة (%s) بواسطة %s" % (recipient.target_label, _name(user)))
    _notify(referral.referred_by, "تم استلام الإحالة",
            "استلم %s الإحالة الخاصة بالموضوع «%s»%s." % (
                _name(user), referral.subject.title,
                "" if recipient.target_user_id else " نيابة عن %s" % recipient.target_label),
            reverse("adminlog:detail", args=[referral.subject_id]), Notification.Category.REFERRAL)
    return referral


@transaction.atomic
def respond(recipient, user, response_notes, next_due=None):
    """تسجيل الإفادة: تُقيَّد كإجراء «رد» في سجل الحركة وتعود العهدة للمحيل أو لمن عليه الدور.

    next_due اختياري: تاريخ استحقاق الخطوة التالية كما يختاره المستلم، بلا قيد على التاريخ.
    """
    _require_recipient(recipient, user)
    referral = recipient.referral
    chosen_due = _parse_next_due(next_due)
    notes = (response_notes or "").strip()
    if not notes:
        raise ValidationError("اكتب الرد / الإفادة.")
    if recipient.status == LogReferralRecipient.Status.RETURNED:
        raise ValidationError("الإحالة مُرجعة إلى المحيل؛ لا يمكن تسجيل رد عليها.")
    if recipient.status == LogReferralRecipient.Status.RESPONDED:
        raise ValidationError("تم تسجيل الرد على هذه الإحالة مسبقاً.")
    now = timezone.now()
    recipient.status = LogReferralRecipient.Status.RESPONDED
    recipient.responded_at = now
    recipient.response_notes = notes
    if recipient.received_at is None:
        recipient.received_at = now
        recipient.received_by = user
    recipient.save(update_fields=["status", "responded_at", "response_notes", "received_at", "received_by"])
    referral.refresh_status()
    _record_step_action(referral, user=user, action_type_name=REPLY_TYPE_NAME,
                        note="إفادة على الإحالة%s: %s" % (
                            "" if recipient.target_user_id else " (نيابة عن %s)" % recipient.target_label, notes),
                        assigned_to=next_holder(referral, referral.referred_by), due_date=chosen_due)
    _audit(user, "ADMINLOG_REFERRAL_RESPONDED", referral,
           "إفادة على الإحالة (%s) بواسطة %s: %s" % (recipient.target_label, _name(user), notes[:200]))
    _notify(referral.referred_by, "رد على إحالة",
            "أفاد %s في الموضوع «%s»: %s" % (_name(user), referral.subject.title, notes),
            reverse("adminlog:detail", args=[referral.subject_id]), Notification.Category.REPLY_MEMO)
    return referral


@transaction.atomic
def return_to_sender(recipient, user, reason):
    """إرجاع الإحالة إلى المحيل بسبب مكتوب، وتعود العهدة إليه أو إلى من عليه الدور."""
    _require_recipient(recipient, user)
    referral = recipient.referral
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("اكتب سبب الإرجاع.")
    if recipient.status in (LogReferralRecipient.Status.RESPONDED, LogReferralRecipient.Status.RETURNED):
        raise ValidationError("لا يمكن إرجاع إحالة تم الرد عليها أو أُرجعت مسبقاً.")
    now = timezone.now()
    recipient.status = LogReferralRecipient.Status.RETURNED
    recipient.returned_at = now
    recipient.returned_reason = reason
    if recipient.received_at is None:
        recipient.received_at = now
        recipient.received_by = user
    recipient.save(update_fields=["status", "returned_at", "returned_reason", "received_at", "received_by"])
    referral.refresh_status()
    _record_step_action(referral, user=user, action_type_name=FOLLOWUP_TYPE_NAME,
                        note="أُرجعت الإحالة من %s: %s" % (_name(user), reason),
                        assigned_to=next_holder(referral, referral.referred_by))
    _audit(user, "ADMINLOG_REFERRAL_RETURNED", referral,
           "إرجاع الإحالة (%s) بواسطة %s: %s" % (recipient.target_label, _name(user), reason[:200]))
    _notify(referral.referred_by, "إحالة مُرجعة",
            "أعاد %s الإحالة الخاصة بالموضوع «%s». السبب: %s" % (_name(user), referral.subject.title, reason),
            reverse("adminlog:detail", args=[referral.subject_id]), Notification.Category.REFERRAL)
    return referral
