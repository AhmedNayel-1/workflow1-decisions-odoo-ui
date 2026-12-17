"""
خدمات تطبيق اللجان: الماستر (نوع اللجنة) ← الانعقاد ← الموضوعات والقرارات.

قواعد حاكمة:
1. الماستر (بياناته واختصاصاته وتشكيله ونصابه) قابل للتعديل دائماً، وبلا تاريخ نسخ.
2. التشكيل والنصاب يُقرآن من الماستر وقت العرض؛ لا تُخزَّن نسخة على الانعقاد.
3. الموضوعات تُضاف والانعقاد مفتوح، والقرارات تُسجَّل والانعقاد مفتوح أو منعقد،
   والإقفال يقفل التعديل على الموضوعات والقرارات.
4. القرار الإداري يُسجَّل بعد موافقة اللجنة على الموضوع (رقمه وتاريخه، وصورة اختيارية).
5. لا تصويت ولا حضور ولا محاضر بإصدارات.
6. لا تُقرأ لجنة أو تُطبع إلا عبر `can_view_committee`، وما ارتبط بموضوع اتصالات يخضع لسريته.
"""
from django.db import transaction
from django.db.models import Max, Q
from django.utils import timezone

from accounts.services import PermissionService
from audit.services import AuditService
from core.models import SystemSequence

from .models import (
    Committee,
    CommitteeAccess,
    CommitteeMember,
    CommitteeSession,
    SessionTopic,
    TopicAttachment,
)

MANAGER_ROLES = (CommitteeMember.Role.CHAIR, CommitteeMember.Role.VICE, CommitteeMember.Role.SECRETARY)


class ClosedSessionError(ValueError):
    """محاولة تعديل موضوع أو قرار في انعقاد مقفل."""


class InvalidTransitionError(ValueError):
    """انتقال حالة غير مسموح للانعقاد."""


class DuplicateTopicError(ValueError):
    """الموضوع مكرر داخل نفس الانعقاد."""


# ------------------------------------------------------------------ السياسة
def _is_admin(user) -> bool:
    return bool(
        getattr(user, "is_authenticated", False)
        and (getattr(user, "is_superuser", False) or getattr(user, "is_system_admin", False))
    )


def can_create_committee(user) -> bool:
    if not getattr(user, "is_authenticated", False):
        return False
    if _is_admin(user) or PermissionService.is_org_wide_manager(user):
        return True
    return PermissionService.user_has_permission(user, "COMMITTEE_MANAGE")


def can_view_committee(user, committee) -> bool:
    if not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", False):
        return False
    if _is_admin(user) or PermissionService.is_org_wide_manager(user):
        return True
    if committee.members.filter(user_id=user.id).exists():
        return True
    if committee.visibility == Committee.Visibility.SECTOR:
        sector_ids = PermissionService.get_user_scope_boundaries(user)["allowed_sector_ids"]
        if committee.sector_id in sector_ids:
            return True
    if committee.visibility == Committee.Visibility.NAMED:
        roles = PermissionService.get_effective_role_codes(user)
        if committee.access_grants.filter(Q(user=user) | Q(role__code__in=roles)).exists():
            return True
    return False


def can_manage_committee(user, committee) -> bool:
    if not getattr(user, "is_authenticated", False):
        return False
    if _is_admin(user) or PermissionService.is_org_wide_manager(user):
        return True
    if committee.members.filter(user_id=user.id, role__in=MANAGER_ROLES).exists():
        return True
    if committee.access_grants.filter(
        user=user, level__in=(CommitteeAccess.Level.EDIT, CommitteeAccess.Level.MANAGE)
    ).exists():
        return True
    return PermissionService.user_has_permission(user, "COMMITTEE_MANAGE", sector=committee.sector)


def can_edit_master(user, committee) -> bool:
    """بيانات نوع اللجنة والتشكيل والنصاب: منح «تعديل» أو إدارة اللجنة، لا منح «تحرير»."""
    if not getattr(user, "is_authenticated", False):
        return False
    if _is_admin(user) or PermissionService.is_org_wide_manager(user):
        return True
    if committee.members.filter(user_id=user.id, role__in=MANAGER_ROLES).exists():
        return True
    if committee.access_grants.filter(user=user, level=CommitteeAccess.Level.MANAGE).exists():
        return True
    return PermissionService.user_has_permission(user, "COMMITTEE_MANAGE", sector=committee.sector)


def can_view_session(user, session) -> bool:
    return can_view_committee(user, session.committee)


def can_view_topic(user, topic) -> bool:
    """موضوع الانعقاد يُرى بمشاهدة اللجنة، وما ارتبط بموضوع الاتصالات يخضع لسريته."""
    if not can_view_committee(user, topic.session.committee):
        return False
    if topic.subject_id and not PermissionService.can_view_subject(user, topic.subject):
        return False
    return True


def visible_committees(user):
    qs = Committee.objects.select_related("sector", "confidentiality")
    if not getattr(user, "is_authenticated", False):
        return qs.none()
    if _is_admin(user) or PermissionService.is_org_wide_manager(user):
        return qs
    sector_ids = PermissionService.get_user_scope_boundaries(user)["allowed_sector_ids"]
    roles = PermissionService.get_effective_role_codes(user)
    seat = Q(members__user=user)
    named = Q(visibility=Committee.Visibility.NAMED) & (
        Q(access_grants__user=user) | Q(access_grants__role__code__in=roles)
    )
    return qs.filter(
        seat | named | Q(visibility=Committee.Visibility.SECTOR, sector_id__in=sector_ids)
    ).distinct()


# ------------------------------------------------------------------ الماستر
def assert_master_editable(committee):
    """الماستر قابل للتعديل دائماً — لا تاريخ نسخ ولا لقطات."""
    return committee


def assert_session_content_editable(session):
    if session.status == CommitteeSession.Status.CLOSED:
        raise ClosedSessionError("الانعقاد مقفل: لا يُعدَّل موضوع أو قرار بعد الإقفال.")


@transaction.atomic
def create_committee(*, actor, name: str, **fields) -> Committee:
    committee = Committee.objects.create(name=name, created_by=actor, **fields)
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_CREATED", model_name="committee_engine.Committee",
        object_id=committee.id, after_state={"name": committee.name, "code": committee.code or ""},
    )
    return committee


@transaction.atomic
def update_committee(*, committee: Committee, actor, **fields) -> Committee:
    """تعديل الماستر: متاح دائماً، ويسري فوراً على كل انعقادات اللجنة."""
    before = {field: getattr(committee, field) for field in fields}
    for field, value in fields.items():
        setattr(committee, field, value)
    committee.save(update_fields=list(fields.keys()))
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_UPDATED", model_name="committee_engine.Committee",
        object_id=committee.id,
        before_state={k: str(v) for k, v in before.items()},
        after_state={k: str(getattr(committee, k)) for k in fields},
    )
    return committee


@transaction.atomic
def add_member(*, committee: Committee, user, actor, role=CommitteeMember.Role.MEMBER, note="") -> CommitteeMember:
    if committee.members.filter(user_id=user.id).exists():
        raise ValueError(f"{user} عضو في هذه اللجنة بالفعل.")
    seat = CommitteeMember.objects.create(
        committee=committee, user=user, role=role, note=(note or "")[:255], created_by=actor,
    )
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_MEMBER_ADDED", model_name="committee_engine.CommitteeMember",
        object_id=seat.id, after_state={"committee": committee.name, "user": str(user), "role": seat.role},
    )
    return seat


@transaction.atomic
def remove_member(*, seat: CommitteeMember, actor) -> None:
    committee = seat.committee
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_MEMBER_REMOVED", model_name="committee_engine.CommitteeMember",
        object_id=seat.id,
        before_state={"committee": committee.name, "user": str(seat.user), "role": seat.role},
    )
    seat.delete()


# --------------------------------------------------------------- الانعقادات
def next_session_number(committee: Committee, year: int) -> int:
    last = committee.sessions.filter(year=year).aggregate(Max("number"))["number__max"] or 0
    return last + 1


def _clean_session_number(number, year):
    """رقم وسنة الانعقاد: اختياريان، ويُعطيان معاً بعد الانعقاد."""
    number = int(number) if number not in (None, "", 0) else None
    year = int(year) if year not in (None, "", 0) else None
    if number is not None and number <= 0:
        raise ValueError("رقم الانعقاد يجب أن يكون رقماً موجباً.")
    if year is not None and not (1900 <= year <= 2200):
        raise ValueError("سنة الانعقاد غير صحيحة.")
    return number, year


@transaction.atomic
def create_session(*, committee: Committee, actor, number=None, year=None, date=None, notes="") -> CommitteeSession:
    """انعقاد جديد مفتوح: يُفتح بلا رقم افتراضاً، وتُجهَّز موضوعاته، ثم يُعطى رقمه بعد الانعقاد."""
    number, year = _clean_session_number(number, year)
    if number is not None and year is None:
        year = timezone.localdate().year
    if number is not None and committee.sessions.filter(year=year, number=number).exists():
        raise ValueError(f"الانعقاد رقم {number} لسنة {year} مسجَّل بالفعل لهذه اللجنة.")
    session = CommitteeSession.objects.create(
        committee=committee, number=number, year=year, date=date, notes=(notes or "").strip(),
        created_by=actor,
    )
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_SESSION_CREATED", model_name="committee_engine.CommitteeSession",
        object_id=session.id,
        after_state={"committee": committee.name, "number": number, "year": year,
                     "date": str(date or "")},
    )
    return session


@transaction.atomic
def assign_session_number(*, session: CommitteeSession, actor, number, year, date=None) -> CommitteeSession:
    """«إعطاء الرقم»: رقم الانعقاد وسنته وتاريخه — بيان تسجيل يُعطى قبل الإقفال أو بعده."""
    number, year = _clean_session_number(number, year)
    if number is None or year is None:
        raise ValueError("رقم الانعقاد وسنته مطلوبان معاً.")
    if CommitteeSession.objects.filter(
        committee=session.committee, year=year, number=number
    ).exclude(id=session.id).exists():
        raise ValueError(f"الانعقاد رقم {number} لسنة {year} مسجَّل بالفعل لهذه اللجنة.")
    before = {"number": session.number, "year": session.year, "date": str(session.date or "")}
    session.number = number
    session.year = year
    if date is not None:
        session.date = date
    session.save(update_fields=["number", "year", "date"])
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_SESSION_NUMBERED", model_name="committee_engine.CommitteeSession",
        object_id=session.id, before_state=before,
        after_state={"number": session.number, "year": session.year, "date": str(session.date or "")},
    )
    return session


@transaction.atomic
def update_session(*, session: CommitteeSession, actor, number=None, year=None, date=None,
                   notes=None) -> CommitteeSession:
    """بيانات الانعقاد تُعدَّل ما دام غير مقفل؛ والإقفال يقفل الموضوعات والقرارات."""
    assert_session_content_editable(session)
    before = {"number": session.number, "year": session.year, "date": str(session.date or "")}
    fields = []
    if date is not None:
        session.date = date
        fields.append("date")
    if notes is not None:
        session.notes = notes.strip()
        fields.append("notes")
    if fields:
        session.save(update_fields=fields)
        AuditService.log_audit(
            actor=actor, action="COMMITTEE_SESSION_UPDATED", model_name="committee_engine.CommitteeSession",
            object_id=session.id, before_state=before,
            after_state={"number": session.number, "year": session.year, "date": str(session.date or "")},
        )
    return session


@transaction.atomic
def hold_session(*, session: CommitteeSession, actor) -> CommitteeSession:
    if session.status == CommitteeSession.Status.CLOSED:
        raise InvalidTransitionError("الانعقاد مقفل؛ لا يُسجَّل انعقاده.")
    if session.status == CommitteeSession.Status.HELD:
        raise InvalidTransitionError("الانعقاد مسجَّل كمنعقد بالفعل.")
    session.status = CommitteeSession.Status.HELD
    session.held_at = timezone.now()
    session.held_by = actor
    session.save(update_fields=["status", "held_at", "held_by"])
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_SESSION_HELD", model_name="committee_engine.CommitteeSession",
        object_id=session.id, after_state={"status": session.status},
    )
    return session


@transaction.atomic
def close_session(*, session: CommitteeSession, actor) -> CommitteeSession:
    """إقفال الانعقاد: يقفل التعديل على الموضوعات والقرارات، والماستر يبقى قابلاً للتعديل."""
    if session.status == CommitteeSession.Status.CLOSED:
        raise InvalidTransitionError("الانعقاد مقفل بالفعل.")
    if session.status == CommitteeSession.Status.OPEN:
        raise InvalidTransitionError("لا يُقفل الانعقاد قبل تسجيل انعقاده.")
    session.status = CommitteeSession.Status.CLOSED
    session.closed_at = timezone.now()
    session.closed_by = actor
    session.save(update_fields=["status", "closed_at", "closed_by"])
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_SESSION_CLOSED", model_name="committee_engine.CommitteeSession",
        object_id=session.id,
        after_state={"status": session.status, "topics": session.topics.count()},
    )
    return session


def close_checklist(session: CommitteeSession) -> list:
    """ما ينقص الانعقاد قبل الإقفال: للعرض في شاشة الإقفال، ولا يمنع الإقفال."""
    items = []

    def add(ok, label, hint=""):
        items.append({"ok": ok, "label": label, "hint": hint})

    add(session.committee.members.exists(), "تشكيل اللجنة موجود",
        "التشكيل يُقرأ من الماستر، وأعضاؤه اختياريون.")
    add(bool(session.committee.quorum_value), "نصاب اللجنة محدد", "يُضبط في الماستر.")
    add(session.has_number, "رقم الانعقاد وسنته محددان",
        "يمكن إعطاؤهما قبل الإقفال أو بعده؛ لا يمنعان تجهيز الموضوعات.")
    add(bool(session.date), "تاريخ الانعقاد محدد", "يمكن تحديده بعد الإقفال أيضاً.")
    add(session.topics.exists(), "موضوعات الانعقاد مسجلة", "لا توجد موضوعات في الانعقاد.")
    add(session.pending_topics_count == 0, "قرار لكل موضوع",
        f"{session.pending_topics_count} موضوعاً بلا قرار." if session.pending_topics_count else "")
    # القرار الإداري مستقل واختياري: لا يُحسب نقصاً قبل الإقفال ولا يمنع الإقفال.
    return items


# ---------------------------------------------------------------- الموضوعات
@transaction.atomic
def create_topic(*, session: CommitteeSession, actor, title: str, **fields) -> SessionTopic:
    """الموضوعات تُضاف والانعقاد مفتوح، أي حتى تاريخ الانعقاد."""
    if session.status != CommitteeSession.Status.OPEN:
        raise ClosedSessionError("لا تُضاف موضوعات بعد تسجيل انعقاد اللجنة أو إقفالها.")
    title = (title or "").strip()
    if not title:
        raise ValueError("عنوان الموضوع مطلوب.")
    if session.topics.filter(title__iexact=title).exists():
        raise DuplicateTopicError("هذا الموضوع مسجَّل في الانعقاد بالفعل؛ لا يتكرر الموضوع في نفس الانعقاد.")
    topic = SessionTopic.objects.create(
        number=SystemSequence.next_number("COMMITTEE_TOPIC", "CTP"),
        session=session, title=title, created_by=actor, **fields,
    )
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_TOPIC_CREATED", model_name="committee_engine.SessionTopic",
        object_id=topic.id,
        after_state={"number": topic.number, "session": f"{session.committee.name}/{session.title}",
                     "title": title, "kind": topic.kind},
    )
    return topic


@transaction.atomic
def import_subject(*, session: CommitteeSession, actor, subject, memo=None) -> SessionTopic:
    """إحالة موضوع من الاتصالات إلى انعقاد (أو استيراده من داخل الانعقاد): نفس الربط ونفس البيانات."""
    if session.status != CommitteeSession.Status.OPEN:
        raise ClosedSessionError("لا تُضاف موضوعات بعد تسجيل انعقاد اللجنة أو إقفالها.")
    if session.topics.filter(subject=subject).exists():
        raise DuplicateTopicError("هذا الموضوع مُحال إلى هذا الانعقاد بالفعل.")
    topic = create_topic(
        session=session, actor=actor, title=subject.title, subject=subject, memo=memo,
        kind=SessionTopic.Kind.OTHER,
        requester_name=(getattr(subject, "applicant_name", "") or "").strip()[:180],
    )
    AuditService.record_activity(
        subject=subject, action_type="COMMITTEE_TOPIC_LINKED", actor_user=actor,
        description=(f"عُرض الموضوع على {session.committee.name} — {session.title} — "
                     f"موضوع اللجنة رقم {topic.number}: {topic.title}"),
        metadata={"committee": session.committee.name, "session": session.title,
                  "topic": topic.number},
    )
    return topic


@transaction.atomic
def update_topic(*, topic: SessionTopic, actor, title=None, **fields) -> SessionTopic:
    if topic.session.status != CommitteeSession.Status.OPEN:
        raise ClosedSessionError("لا يُعدَّل موضوع بعد تسجيل انعقاد اللجنة أو إقفالها.")
    if title is not None:
        title = title.strip()
        if not title:
            raise ValueError("عنوان الموضوع مطلوب.")
        if topic.session.topics.filter(title__iexact=title).exclude(id=topic.id).exists():
            raise DuplicateTopicError("هذا الموضوع مسجَّل في الانعقاد بالفعل؛ لا يتكرر الموضوع في نفس الانعقاد.")
        topic.title = title
    for field, value in fields.items():
        setattr(topic, field, value)
    topic.save()
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_TOPIC_UPDATED", model_name="committee_engine.SessionTopic",
        object_id=topic.id, after_state={"title": topic.title, "kind": topic.kind},
    )
    return topic


@transaction.atomic
def delete_topic(*, topic: SessionTopic, actor) -> None:
    if topic.session.status != CommitteeSession.Status.OPEN:
        raise ClosedSessionError("لا يُحذف موضوع بعد تسجيل انعقاد اللجنة أو إقفالها.")
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_TOPIC_DELETED", model_name="committee_engine.SessionTopic",
        object_id=topic.id, before_state={"number": topic.number, "title": topic.title},
    )
    topic.delete()


@transaction.atomic
def set_decision(*, topic: SessionTopic, actor, outcome: str, decision: str = "") -> SessionTopic:
    """قرار لجنة واحد لكل موضوع. يُسجَّل والانعقاد مفتوح أو منعقد، ويُقفل بعد الإقفال."""
    assert_session_content_editable(topic.session)
    valid = {choice for choice, _label in SessionTopic.Outcome.choices}
    if outcome not in valid:
        raise ValueError("نتيجة غير معروفة للموضوع.")
    before = {"outcome": topic.outcome, "decision": topic.decision}
    topic.outcome = outcome
    topic.decision = (decision or "").strip()
    if outcome == SessionTopic.Outcome.PENDING and not topic.decision:
        topic.decided_at = None
        topic.decided_by = None
    else:
        topic.decided_at = timezone.now()
        topic.decided_by = actor
    fields = ["outcome", "decision", "decided_at", "decided_by"]
    if outcome != SessionTopic.Outcome.APPROVED:
        # القرار الإداري لا معنى له بغير موافقة اللجنة
        if topic.admin_decision_file:
            topic.admin_decision_file.delete(save=False)
        topic.admin_decision_number = ""
        topic.admin_decision_date = None
        topic.admin_decision_file = None
        topic.admin_decision_note = ""
        fields += ["admin_decision_number", "admin_decision_date",
                   "admin_decision_file", "admin_decision_note"]
    topic.save(update_fields=fields)
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_TOPIC_DECIDED", model_name="committee_engine.SessionTopic",
        object_id=topic.id, before_state=before,
        after_state={"outcome": topic.outcome, "decision": topic.decision},
    )
    if topic.subject_id:
        AuditService.record_activity(
            subject=topic.subject, action_type="COMMITTEE_TOPIC_OUTCOME", actor_user=actor,
            description=(f"نتيجة العرض على {topic.session.committee.name} — {topic.session.title}: "
                         f"{topic.get_outcome_display()}"),
            metadata={"committee": topic.session.committee.name, "session": topic.session.title,
                      "topic": topic.number, "outcome": topic.outcome},
        )
    return topic


@transaction.atomic
def set_admin_decision(*, topic: SessionTopic, actor, number: str = "", date=None,
                       note: str = "") -> SessionTopic:
    """القرار الإداري الصادر بناءً على قرار اللجنة — تسجيل مستقل واختياري.

    لا يُشترط أن يصدر: الموضوع يُسجَّل بقرار اللجنة وحده ويبقى القرار الإداري «لم يصدر»
    حتى يُسجَّل هنا. ولا يُسجَّل إلا للموضوعات التي وافقت عليها اللجنة.
    """
    assert_session_content_editable(topic.session)
    if topic.outcome != SessionTopic.Outcome.APPROVED:
        raise ValueError("القرار الإداري يُسجَّل للموضوعات التي وافقت عليها اللجنة فقط.")
    before = {"number": topic.admin_decision_number, "date": str(topic.admin_decision_date or ""),
              "note": topic.admin_decision_note}
    topic.admin_decision_number = (number or "").strip()[:80]
    topic.admin_decision_date = date
    topic.admin_decision_note = (note or "").strip()[:255]
    topic.save(update_fields=["admin_decision_number", "admin_decision_date", "admin_decision_note"])
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_ADMIN_DECISION_SAVED", model_name="committee_engine.SessionTopic",
        object_id=topic.id, before_state=before,
        after_state={"number": topic.admin_decision_number,
                     "date": str(topic.admin_decision_date or ""),
                     "note": topic.admin_decision_note},
    )
    return topic


@transaction.atomic
def save_decision_image(*, topic: SessionTopic, actor, image) -> SessionTopic:
    """صورة قرار اللجنة (لا القرار الإداري)."""
    assert_session_content_editable(topic.session)
    topic.decision_image = image
    topic.save(update_fields=["decision_image"])
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_DECISION_IMAGE_SAVED",
        model_name="committee_engine.SessionTopic", object_id=topic.id,
        after_state={"file": topic.decision_image.name},
    )
    return topic


@transaction.atomic
def clear_decision_image(*, topic: SessionTopic, actor) -> SessionTopic:
    assert_session_content_editable(topic.session)
    name = topic.decision_image.name
    topic.decision_image.delete(save=False)
    topic.decision_image = None
    topic.save(update_fields=["decision_image"])
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_DECISION_IMAGE_REMOVED",
        model_name="committee_engine.SessionTopic", object_id=topic.id, before_state={"file": name},
    )
    return topic


@transaction.atomic
def save_admin_decision_file(*, topic: SessionTopic, actor, uploaded_file) -> SessionTopic:
    """مرفق القرار الإداري (صادر بشكل منفصل عن قرار اللجنة)."""
    assert_session_content_editable(topic.session)
    if topic.outcome != SessionTopic.Outcome.APPROVED:
        raise ValueError("مرفق القرار الإداري يُرفع للموضوعات التي وافقت عليها اللجنة فقط.")
    if uploaded_file is None or not getattr(uploaded_file, "name", ""):
        raise ValueError("اختر ملف القرار الإداري.")
    if topic.admin_decision_file:
        topic.admin_decision_file.delete(save=False)
    topic.admin_decision_file = uploaded_file
    topic.save(update_fields=["admin_decision_file"])
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_ADMIN_DECISION_FILE_SAVED",
        model_name="committee_engine.SessionTopic", object_id=topic.id,
        after_state={"file": topic.admin_decision_file.name},
    )
    return topic


@transaction.atomic
def clear_admin_decision(*, topic: SessionTopic, actor) -> SessionTopic:
    """إرجاع القرار الإداري إلى «لم يصدر» — مستقل تماماً عن قرار اللجنة."""
    assert_session_content_editable(topic.session)
    before = {"number": topic.admin_decision_number,
              "date": str(topic.admin_decision_date or ""),
              "note": topic.admin_decision_note,
              "file": topic.admin_decision_file.name if topic.admin_decision_file else ""}
    if topic.admin_decision_file:
        topic.admin_decision_file.delete(save=False)
    topic.admin_decision_number = ""
    topic.admin_decision_date = None
    topic.admin_decision_file = None
    topic.admin_decision_note = ""
    topic.save(update_fields=["admin_decision_number", "admin_decision_date",
                              "admin_decision_file", "admin_decision_note"])
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_ADMIN_DECISION_CLEARED",
        model_name="committee_engine.SessionTopic", object_id=topic.id, before_state=before,
        after_state={"state": "لم يصدر"},
    )
    return topic


@transaction.atomic
def link_topic_subject(*, topic: SessionTopic, actor, subject=None, memo=None) -> SessionTopic:
    """ربط اختياري بموضوع الاتصالات ومذكرته، مع سطر واحد في سجل الموضوع، بلا تغيير حالته."""
    assert_session_content_editable(topic.session)
    if memo is not None and memo.subject_id and subject is None:
        subject = memo.subject
    before = {"subject": topic.subject_id, "memo": topic.memo_id}
    topic.subject = subject
    topic.memo = memo
    topic.save(update_fields=["subject", "memo"])
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_TOPIC_LINKED", model_name="committee_engine.SessionTopic",
        object_id=topic.id, before_state=before,
        after_state={"subject": topic.subject_id, "memo": topic.memo_id},
    )
    if subject is not None:
        AuditService.record_activity(
            subject=subject, action_type="COMMITTEE_TOPIC_LINKED", actor_user=actor,
            description=(f"عُرض الموضوع على {topic.session.committee.name} — "
                         f"{topic.session.title} — موضوع اللجنة رقم {topic.number}: {topic.title}"),
            metadata={"committee": topic.session.committee.name, "session": topic.session.title,
                      "topic": topic.number},
        )
    return topic


# ------------------------------------------------------------- مرفقات الموضوعات
COMMITTEE_DOC_TYPE_CODE = "COMMITTEE_DOC"


def _committee_document_type():
    """نوع مستند مرجعي لتطبيق اللجان، يُنشأ عند أول استخدام إن لم يكن معرَّفاً."""
    from core.models import DocumentType

    doc_type, _ = DocumentType.objects.get_or_create(
        code=COMMITTEE_DOC_TYPE_CODE, defaults={"name": "مستند لجنة"},
    )
    return doc_type


def _attachment_confidentiality(topic):
    """سرية المرفق تتبع سرية اللجنة، وإلا أدنى درجة سرية مفعَّلة."""
    from core.models import ConfidentialityLevel

    if topic.session.committee.confidentiality_id:
        return topic.session.committee.confidentiality
    level = ConfidentialityLevel.objects.filter(is_active=True).order_by("rank").first()
    if level is None:
        raise ValueError("لا توجد درجة سرية معرَّفة في النظام لربط المستند بها.")
    return level


@transaction.atomic
def attach_topic_document(*, topic: SessionTopic, actor, uploaded_file,
                          role: str = TopicAttachment.Role.TOPIC, note: str = "") -> TopicAttachment:
    """إرفاق مستند بالموضوع أو بقرار اللجنة: يُسجَّل في تطبيق المستندات ثم يُربط بالموضوع."""
    from documents.models import Document, SubjectDocumentLink
    from documents.services import DocumentService

    assert_session_content_editable(topic.session)
    if uploaded_file is None or not getattr(uploaded_file, "name", ""):
        raise ValueError("اختر ملفاً لرفعه.")
    if role not in dict(TopicAttachment.Role.choices):
        role = TopicAttachment.Role.TOPIC
    label = "مستند الموضوع" if role == TopicAttachment.Role.TOPIC else "مستند قرار اللجنة"
    document = DocumentService.register_document(
        title=f"{label}: {topic.title}"[:255],
        doc_type=_committee_document_type(),
        confidentiality=_attachment_confidentiality(topic),
        created_by=actor,
        source_type=Document.SourceType.INTERNAL,
        summary=(f"{label} لموضوع اللجنة {topic.number} — {topic.session.committee.name} / "
                 f"{topic.session.title_with_date}")[:400],
        subject=None,  # الربط يُنشأ هنا صراحةً: سطر النشاط التلقائي في صفحة الموضوع يذكر عنوان المستند لكل من يرى الموضوع
        uploaded_file=uploaded_file,
        attachment_description=(note or "")[:255],
    )
    if topic.subject_id:
        SubjectDocumentLink.objects.create(
            subject=topic.subject, document=document, is_primary_subject=False,
            relation_type=SubjectDocumentLink.RelationType.SUPPORTING, linked_by=actor,
        )
    link = TopicAttachment.objects.create(
        topic=topic, document=document, role=role, note=(note or "").strip()[:255], linked_by=actor,
    )
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_ATTACHMENT_ADDED",
        model_name="committee_engine.TopicAttachment", object_id=link.id,
        after_state={"topic": topic.number, "document": document.internal_number, "role": role,
                     "file": link.filename},
    )
    # لا سطر نشاط في صفحة موضوع الاتصالات: المرفق تابع للجنة، وسطر النشاط يظهر لكل من يرى الموضوع.
    # الأثر يبقى في سجل التدقيق (log_audit أعلاه).
    return link


@transaction.atomic
def detach_topic_document(*, link: TopicAttachment, actor) -> SessionTopic:
    """فصل المرفق عن الموضوع؛ ويُحذف المستند نفسه إن لم يبق له أي ارتباط آخر."""
    from django.conf import settings as dj_settings

    topic = link.topic
    assert_session_content_editable(topic.session)
    document = link.document
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_ATTACHMENT_REMOVED",
        model_name="committee_engine.TopicAttachment", object_id=link.id,
        before_state={"topic": topic.number, "document": document.internal_number, "file": link.filename},
    )
    link.delete()
    if not document.committee_attachments.exists() and not document.subjectdocumentlink_set.exists():
        for version in document.versions.all():
            for attachment in version.attachments.all():
                path = dj_settings.SECURE_STORAGE_ROOT / attachment.stored_relative_path
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass
        document.delete()
    return topic


# ------------------------------------------------- منح مشاهدة اللجان (إعدادات المستخدم)
def grant_committee_access(*, committee: Committee, user, actor, level: str = CommitteeAccess.Level.VIEW,
                           reason: str = "") -> CommitteeAccess:
    """منح مستخدم رؤية لجنة (سياسة NAMED) بمستوى اطلاع أو تحرير، من شاشة إعدادات المستخدم."""
    if level not in dict(CommitteeAccess.Level.choices):
        raise ValueError("مستوى المنح غير معروف.")
    if user is None:
        raise ValueError("اختر المستخدم.")
    grant, created = CommitteeAccess.objects.get_or_create(
        committee=committee, user=user,
        defaults={"level": level, "reason": (reason or "").strip()[:255], "granted_by": actor},
    )
    if not created and grant.level != level:
        grant.level = level
        grant.granted_by = actor
        grant.save(update_fields=["level", "granted_by"])
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_ACCESS_GRANTED" if created else "COMMITTEE_ACCESS_UPDATED",
        model_name="committee_engine.CommitteeAccess", object_id=grant.id,
        after_state={"committee": committee.name, "user": str(user), "level": grant.level},
    )
    return grant


@transaction.atomic
def revoke_committee_access(*, grant: CommitteeAccess, actor) -> None:
    """سحب منح مشاهدة لجنة."""
    AuditService.log_audit(
        actor=actor, action="COMMITTEE_ACCESS_REVOKED",
        model_name="committee_engine.CommitteeAccess", object_id=grant.id,
        before_state={"committee": grant.committee.name, "user": str(grant.user), "level": grant.level},
    )
    grant.delete()
