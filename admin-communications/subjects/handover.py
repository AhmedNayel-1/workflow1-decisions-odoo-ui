"""الجسر بين طرق التعامل: الموضوع الواحد ينتقل بين الاتصالات الإدارية/المتابعة من ناحية
والسجل الإداري من الناحية التانية، من غير ما يتسجّل تاني ومن غير ما تاريخه يضيع.

الموضوع صف واحد في subjects.Subject. اللي بيتغيّر عند التحويل هو صف المعالجة:

- تحويل من الاتصالات/المتابعة إلى السجل: صف معالجة سجل (adminlog.LogRecord) وأول إجراء عليه،
  والموضوع يفضل في مكانه في الاتصالات بنفس الرقم والتاريخ والإجراءات (مفيش اختفاء ولا فقدان).
- تحويل من السجل إلى الاتصالات: الموضوع ياخد بيانات المعاملة اللي شاشة الاتصالات بتطلبها
  (نوع المعاملة والاتجاه والسرية والأولوية والمسؤول)، ويبقى «مُعالَجاً في الاتصالات»،
  وصف السجل وإجراءاته وإحالاته تفضل مكانها.

الصلاحيات: كل اتجاه بيتحقق من صلاحية المستخدم بنفس قواعد التطبيق اللي بيبدأ منه التحويل،
وبعد التحويل كل تطبيق بيفضل يحكم رؤيته بقواعده هو (سرية الاتصالات، ونطاق السجل).
"""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from accounts.services import PermissionService
from audit.services import AuditService

from .models import Subject, SubjectAction, SubjectStatusHistory
from .write_service import ADMIN_LOG_TX_CODE

LBL_TO_LOG = "تحويل إلى السجل الإداري"
LBL_TO_COMMS = "تحويل إلى الاتصالات الإدارية"
FIRST_ACTION_NOTE = "استلام الموضوع من الاتصالات الإدارية."


# ---------------------------------------------------------------- الصلاحيات


def can_hand_to_log(user, subject) -> bool:
    """من يقدر يحوّل موضوع اتصالات إلى السجل: من له إجراء على الموضوع نفسه، أو من سجّله.

    نفس شرط شاشة الموضوع (لا صلاحية جديدة)، والموضوع المغلق أو الملغي ما بيتحوّلش.
    """
    if not user or not user.is_authenticated or subject is None:
        return False
    from adminlog.auto import is_unclassified

    # كل موضوع اتصالات بقى له صف في السجل من لحظة إنشائه بتصنيف «غير مصنّف». التحويل في الحالة
    # دي معناه تحديد التصنيف الحقيقي، مش فتح صف جديد.
    record = getattr(subject, "adminlog_record", None)
    if record is not None and not is_unclassified(record):
        return False
    if subject.status in (Subject.Status.CLOSED, Subject.Status.CANCELLED, Subject.Status.REJECTED):
        return False
    if not PermissionService.can_view_subject(user, subject):
        return False
    return bool(subject.created_by_id == user.id or PermissionService.can_act_on_subject(user, subject))


def can_hand_to_comms(user, subject) -> bool:
    """من يقدر يحوّل موضوع سجل إلى الاتصالات: من يراه في السجل وهو صاحبه أو المسؤول عنه الآن،
    أو من هو في مستوى قيادي (نفس مستويات السجل)."""
    if not user or not user.is_authenticated or subject is None:
        return False
    record = getattr(subject, "adminlog_record", None)
    if record is None or subject.comms_handled:
        return False
    from adminlog.visibility import visible_records

    if not visible_records(user).filter(pk=record.pk).exists():
        return False
    latest = record.latest_action()
    if subject.created_by_id == user.id or (latest is not None and latest.assigned_to_id == user.id):
        return True
    from .action_access import head_level

    return head_level(user)


# ---------------------------------------------------------------- التحويل


@transaction.atomic
def hand_to_log(*, subject, actor, classification, start_date=None, assignee=None, note=""):
    """يفتح للسجل الإداري صف معالجة على نفس الموضوع، بأول إجراء يحمل الحالة الأولى.

    لا يُنشأ موضوع جديد ولا يُنسخ عنوان: صف المعالجة مفتاحه رقم الموضوع نفسه.
    """
    from adminlog.models import ActionType, LogAction, LogRecord, State

    if not can_hand_to_log(actor, subject):
        raise PermissionDenied("لا تملك صلاحية تحويل هذا الموضوع إلى السجل الإداري.")
    from adminlog.auto import is_unclassified

    record = getattr(subject, "adminlog_record", None)
    if record is not None and not is_unclassified(record):
        raise ValidationError("الموضوع موجود في السجل الإداري بالفعل.")
    if classification is None:
        raise ValidationError("اختر تصنيف الموضوع في السجل الإداري.")
    action_type = ActionType.objects.filter(is_active=True).first()
    state = State.objects.filter(is_active=True).first()
    if action_type is None or state is None:
        raise ValidationError("لا توجد تصنيفات إجراء أو حالات مفعّلة في السجل الإداري.")
    day = start_date or timezone.localdate()
    if record is None:
        record = LogRecord.objects.create(subject=subject, classification=classification, start_date=day)
        action = LogAction.objects.create(
            record=record, action_type=action_type, state=state, note=note or FIRST_ACTION_NOTE,
            action_date=day, created_by=actor, assigned_to=assignee or actor,
        )
    else:
        # صف التسجيل التلقائي: يتحدّث تصنيفه وإجراءه الأول بدل ما يتفتح صف أو إجراء تاني
        record.classification = classification
        record.start_date = day
        record.save(update_fields=["classification", "start_date"])
        action = record.actions.order_by("id").first()
        if action is None:
            action = LogAction.objects.create(
                record=record, action_type=action_type, state=state, note=note or FIRST_ACTION_NOTE,
                action_date=day, created_by=actor, assigned_to=assignee or actor,
            )
        else:
            action.action_type = action_type
            action.state = state
            action.note = note or FIRST_ACTION_NOTE
            action.action_date = day
            action.assigned_to = assignee or actor
            action.save()
    SubjectAction.objects.create(
        subject=subject, user=actor, label=LBL_TO_LOG,
        notes="تحويل من الاتصالات الإدارية إلى السجل الإداري (تصنيف: %s)." % classification.name,
    )
    AuditService.record_activity(
        subject=subject, action_type="SUBJECT_HANDOVER_TO_LOG", actor_user=actor,
        description="تم تحويل الموضوع إلى السجل الإداري بنفس رقمه وتاريخه (تصنيف: %s)." % classification.name,
        metadata={"app": "adminlog", "classification": classification.name},
    )
    # تنبيه المسؤول عن الإجراء الأول، بنفس قاعدة تنبيهات السجل (لا يُكشف العنوان خارج نطاقه)
    try:
        from adminlog.views import _notify_assignment

        _notify_assignment(record, action, None)
    except Exception:
        pass
    return record


@transaction.atomic
def hand_to_comms(*, subject, actor, transaction_type, direction, confidentiality, priority, owner,
                  sector=None, org_unit=None, due_date=None, applicant_name="", external_source="", note=""):
    """يجعل موضوع السجل موضوعاً معالَجاً في الاتصالات الإدارية والمتابعة.

    البيانات اللي شاشة الاتصالات بتطلبها بتتكتب على نفس صف الموضوع، وصف السجل يفضل مكانه.
    """
    if not can_hand_to_comms(actor, subject):
        raise PermissionDenied("لا تملك صلاحية تحويل هذا الموضوع إلى الاتصالات الإدارية.")
    if subject.comms_handled:
        raise ValidationError("الموضوع مُعالَج في الاتصالات الإدارية بالفعل.")
    if transaction_type is None or transaction_type.code == ADMIN_LOG_TX_CODE:
        raise ValidationError("اختر نوع معاملة من الاتصالات الإدارية.")
    if direction not in ("IN", "OUT"):
        raise ValidationError("اختر اتجاه المعاملة: وارد أو صادر.")
    if confidentiality is None or priority is None or owner is None:
        raise ValidationError("درجة السرية والأولوية والمسؤول مطلوبة.")

    from workflow.models import WorkflowTemplateVersion

    previous_status = subject.status
    if due_date is None and getattr(priority, "sla_days", None):
        due_date = timezone.localdate() + timezone.timedelta(days=priority.sla_days)
    active_template = (
        WorkflowTemplateVersion.objects.filter(template__transaction_type=transaction_type, is_active=True)
        .order_by("-version_number").first()
    )
    subject.transaction_type = transaction_type
    subject.direction = direction
    subject.confidentiality = confidentiality
    subject.priority = priority
    subject.current_owner = owner
    subject.sector = sector if sector is not None else subject.sector
    subject.org_unit = org_unit if org_unit is not None else subject.org_unit
    subject.due_date = due_date
    subject.applicant_name = applicant_name or subject.applicant_name
    subject.external_source = external_source or subject.external_source
    subject.workflow_template_version = active_template
    subject.status = Subject.Status.INCOMING if direction == "IN" else Subject.Status.NEW
    subject.comms_handled = True
    subject.save()
    SubjectStatusHistory.objects.create(
        subject=subject, from_status=previous_status, to_status=subject.status,
        changed_by=actor, reason="تحويل من السجل الإداري إلى الاتصالات الإدارية",
    )
    SubjectAction.objects.create(
        subject=subject, user=actor, label=LBL_TO_COMMS,
        notes=note or "تحويل من السجل الإداري إلى الاتصالات الإدارية (نوع المعاملة: %s)." % transaction_type.name,
    )
    AuditService.record_activity(
        subject=subject, action_type="SUBJECT_HANDOVER_TO_COMMS", actor_user=actor,
        description="تم تحويل الموضوع إلى الاتصالات الإدارية بنفس رقمه وتاريخه (نوع المعاملة: %s)." % transaction_type.name,
        metadata={"app": "admin_comms", "transaction_type": transaction_type.name},
    )
    return subject


# ---------------------------------------------------------------- عرض الجسر في الشاشات


def bridge_comms(user, subject):
    """ما يُعرض في شاشة موضوع الاتصالات/المتابعة: إمكانية التحويل، ورابط السجل إن وُجد."""
    from adminlog.auto import is_unclassified

    record = getattr(subject, "adminlog_record", None)
    # موضوع ليه صف تسجيل تلقائي بتصنيف «غير مصنّف»: الخطوة المتبقية هي تحديد التصنيف نفسه
    label = "تحديد تصنيف السجل" if (record is not None and is_unclassified(record)) else "تحويل إلى السجل الإداري"
    bridge = {"can_hand_to_log": can_hand_to_log(user, subject), "to_other": None, "hand_to_log_label": label}
    if record is not None:
        from adminlog.visibility import visible_records

        if visible_records(user).filter(pk=record.pk).exists():
            bridge["to_other"] = {"label": "مُعالَج في السجل الإداري",
                                  "url": reverse("adminlog:detail", args=[record.pk])}
    return bridge


def bridge_log(user, record):
    """ما يُعرض في شاشة موضوع السجل: إمكانية التحويل، ورابط الاتصالات إن كان معالَجاً فيها."""
    subject = record.subject
    bridge = {"can_hand_to_comms": can_hand_to_comms(user, subject), "to_other": None}
    if subject.comms_handled and PermissionService.can_view_subject(user, subject):
        bridge["to_other"] = {"label": "مُعالَج في الاتصالات الإدارية",
                              "url": reverse("subjects:subject_detail", args=[subject.id])}
    return bridge
