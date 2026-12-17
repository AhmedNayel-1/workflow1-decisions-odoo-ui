"""شاشات تطبيق اللجان: الماستر (نوع اللجنة) وانعقاداته وموضوعاته وقراراتها وطباعة الانعقاد."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date

from accounts.models import User
from accounts.services import PermissionService
from core.models import ConfidentialityLevel
from organization.models import Employee, Sector
from subjects.models import Memo, Subject

from documents.services import DocumentService

from . import services
from .models import Committee, CommitteeMember, CommitteeSession, SessionTopic, TopicAttachment

MAX_IMAGE_BYTES = 8 * 1024 * 1024


def _store_decision_image(request, topic):
    """رفع صورة قرار اللجنة من أي نموذج: يتحقق من النوع والحجم ثم يحفظ، ويعيد رسالة النتيجة."""
    upload = request.FILES.get("decision_image") or request.FILES.get("admin_decision_image")
    if upload is None:
        return None
    if not (upload.content_type or "").startswith("image/"):
        return "الملف يجب أن يكون صورة."
    if upload.size > MAX_IMAGE_BYTES:
        return "حجم الصورة يتجاوز 8 ميجابايت."
    services.save_decision_image(topic=topic, actor=request.user, image=upload)
    return ""


def _store_admin_decision_file(request, topic):
    """مرفق القرار الإداري (مستقل عن قرار اللجنة وصورته)."""
    upload = request.FILES.get("admin_decision_file")
    if upload is None:
        return None
    if upload.size > MAX_IMAGE_BYTES * 3:
        return "حجم ملف القرار الإداري يتجاوز 24 ميجابايت."
    services.save_admin_decision_file(topic=topic, actor=request.user, uploaded_file=upload)
    return ""



def _active_users():
    return User.objects.filter(is_active=True).order_by("first_name", "username")[:500]


def _sectors():
    return Sector.objects.filter(is_active=True).order_by("name")


def _confidentiality_levels():
    return ConfidentialityLevel.objects.filter(is_active=True).order_by("rank")


def _require_manager(user, committee):
    if not services.can_manage_committee(user, committee):
        raise PermissionDenied("ليس لديك صلاحية إدارة هذه اللجنة.")


def _safe_next(value, fallback):
    """رجوع آمن إلى مسار داخلي فقط."""
    value = (value or "").strip()
    if value.startswith("/") and not value.startswith("//"):
        return value
    return fallback


def _int_or_none(value):
    value = (value or "").strip()
    return int(value) if value.isdigit() else None


def _partial_date(text):
    """يفكّك تاريخاً كاملاً أو جزئياً كما يكتبه المستخدم (2026-12-01، 2026/12، 2026) إلى (سنة، شهر، يوم)."""
    raw = (text or "").strip()
    for separator in ("/", ".", " "):
        raw = raw.replace(separator, "-")
    parts = [part for part in raw.split("-") if part]
    if not parts or len(parts) > 3 or not all(part.isdigit() for part in parts):
        return None
    if len(parts) == 1:
        return (int(parts[0]), None, None) if len(parts[0]) == 4 else None
    if len(parts[0]) != 4:
        return None
    year, month = int(parts[0]), int(parts[1])
    day = int(parts[2]) if len(parts) == 3 else None
    if not 1 <= month <= 12 or (day is not None and not 1 <= day <= 31):
        return None
    return (year, month, day)


def _date_q(prefix, parts):
    """شرط تاريخ على حقل (أو مسار) معين، يقبل السنة وحدها أو السنة والشهر أو التاريخ الكامل."""
    year, month, day = parts
    condition = Q(**{f"{prefix}__year": year})
    if month:
        condition &= Q(**{f"{prefix}__month": month})
    if day:
        condition &= Q(**{f"{prefix}__day": day})
    return condition


def _lookup_q(query, *, text_fields=(), number_fields=(), date_prefix=None):
    """بحث واحد يقبل اسماً أو كوداً أو رقماً أو سنة أو تاريخاً، على أي مستوى (انعقاد أو موضوع)."""
    match = Q()
    for field in text_fields:
        match |= Q(**{f"{field}__icontains": query})
    if query.isdigit() and len(query) <= 4:
        number = int(query)
        for field in number_fields:
            match |= Q(**{field: number})
    if date_prefix:
        parts = _partial_date(query)
        if parts:
            match |= _date_q(date_prefix, parts)
    return match


@login_required
def committee_list(request):
    """قائمة الماسترات: أنواع اللجان، وإنشاء نوع جديد."""
    can_create = services.can_create_committee(request.user)

    if request.method == "POST":
        if not can_create:
            raise PermissionDenied("ليس لديك صلاحية إنشاء لجنة.")
        name = (request.POST.get("name") or "").strip()
        if not name:
            messages.error(request, "اسم اللجنة مطلوب.")
            return redirect("committee_engine:committee_list")
        code = (request.POST.get("code") or "").strip() or None
        if code and Committee.objects.filter(code=code).exists():
            messages.error(request, "هذا الكود مستخدم للجنة أخرى.")
            return redirect("committee_engine:committee_list")
        committee = services.create_committee(
            actor=request.user,
            name=name,
            code=code,
            sector_id=request.POST.get("sector_id") or None,
            confidentiality_id=request.POST.get("confidentiality_id") or None,
            mandate=(request.POST.get("mandate") or "").strip(),
            quorum_kind=request.POST.get("quorum_kind") or Committee.QuorumKind.COUNT,
            quorum_value=_int_or_none(request.POST.get("quorum_value")),
            visibility=request.POST.get("visibility") or Committee.Visibility.MEMBERS,
        )
        messages.success(request, f"تم إنشاء اللجنة «{committee.name}». أضف تشكيلها ونصابها ثم سجّل انعقاداتها.")
        return redirect("committee_engine:committee_detail", committee_id=committee.id)

    query = (request.GET.get("q") or "").strip()
    sector_filter = (request.GET.get("sector") or "").strip()
    status_filter = (request.GET.get("status") or "").strip()

    committees = services.visible_committees(request.user).annotate(
        sessions_count=Count("sessions", distinct=True),
        members_count=Count("members", distinct=True),
    )
    if query:
        committees = committees.filter(
            _lookup_q(query, text_fields=("name", "code"))
        )
    if sector_filter.isdigit():
        committees = committees.filter(sector_id=int(sector_filter))
    if status_filter == "active":
        committees = committees.filter(is_active=True)
    elif status_filter == "inactive":
        committees = committees.filter(is_active=False)

    return render(request, "committee_engine/committee_list.html", {
        "committees": list(committees),
        "sectors": _sectors(),
        "levels": _confidentiality_levels(),
        "can_create": can_create,
        "quorum_kinds": Committee.QuorumKind.choices,
        "query": query,
        "sector_filter": sector_filter,
        "status_filter": status_filter,
        "has_filters": bool(query or sector_filter or status_filter),
    })


@login_required
def session_list(request):
    """انعقادات اللجان، و«لجنة جديدة»: اختيار نوع اللجنة ثم رقم الانعقاد وسنته وتاريخه."""
    committees = services.visible_committees(request.user)
    manageable = [c for c in committees if services.can_manage_committee(request.user, c)]

    if request.method == "POST":
        committee = get_object_or_404(
            Committee, id=_int_or_none(request.POST.get("committee_id")) or 0)
        if not services.can_manage_committee(request.user, committee):
            raise PermissionDenied("ليس لديك صلاحية فتح انعقاد لهذه اللجنة.")
        try:
            session = services.create_session(
                committee=committee, actor=request.user,
                number=_int_or_none(request.POST.get("number")),
                year=_int_or_none(request.POST.get("year")),
                date=parse_date(request.POST.get("date") or "") or None,
                notes=request.POST.get("notes") or "",
            )
        except ValueError as exc:
            messages.error(request, str(exc))
            return redirect("committee_engine:session_list")
        messages.success(
            request, f"تم فتح {committee.name} — {session.title_with_date}. أضف موضوعات الانعقاد.")
        return redirect("committee_engine:session_detail", session_id=session.id)

    sessions = CommitteeSession.objects.filter(committee__in=committees).select_related(
        "committee").annotate(topics_count=Count("topics")).order_by(
            "committee__name", "-year", "-number", "-id")
    status = (request.GET.get("status") or "").strip()
    if status in dict(CommitteeSession.Status.choices):
        sessions = sessions.filter(status=status)
    query = (request.GET.get("q") or "").strip()
    if query:
        sessions = sessions.filter(_lookup_q(
            query,
            text_fields=("committee__name", "committee__code"),
            number_fields=("number", "year"),
            date_prefix="date",
        ))
    return render(request, "committee_engine/session_list.html", {
        "sessions": sessions,
        "status": status,
        "statuses": CommitteeSession.Status.choices,
        "query": query,
        "has_filters": bool(query or status),
        "committees": manageable,
        "can_create": bool(manageable),
        "current_year": timezone.localdate().year,
    })


@login_required
def topic_list(request):
    """كل موضوعات اللجان التي يملك المستخدم مشاهدتها، بمحدد انعقادها وحالته."""
    committees = services.visible_committees(request.user)
    rows = SessionTopic.objects.filter(session__committee__in=committees).select_related(
        "session__committee", "subject").order_by(
            "session__committee__name", "-session__year", "-session__number", "created_at")
    query = (request.GET.get("q") or "").strip()
    committee_filter = (request.GET.get("committee") or "").strip()
    session_status = (request.GET.get("session_status") or "").strip()
    outcome_filter = (request.GET.get("outcome") or "").strip()
    if query:
        rows = rows.filter(_lookup_q(
            query,
            text_fields=("title", "requester_name", "number", "session__committee__name",
                          "session__committee__code"),
            number_fields=("session__number", "session__year"),
            date_prefix="session__date",
        ))
    if committee_filter.isdigit():
        rows = rows.filter(session__committee_id=int(committee_filter))
    if session_status in dict(CommitteeSession.Status.choices):
        rows = rows.filter(session__status=session_status)
    if outcome_filter in dict(SessionTopic.Outcome.choices):
        rows = rows.filter(outcome=outcome_filter)
    topics = [t for t in rows if services.can_view_topic(request.user, t)]
    return render(request, "committee_engine/topic_list.html", {
        "topics": topics,
        "committees": committees,
        "statuses": CommitteeSession.Status.choices,
        "outcomes": SessionTopic.Outcome.choices,
        "query": query,
        "committee_filter": committee_filter,
        "session_status": session_status,
        "outcome_filter": outcome_filter,
        "has_filters": bool(query or committee_filter or session_status or outcome_filter),
    })


@login_required
def committee_detail(request, committee_id: int):
    """صفحة الماستر: البيانات والاختصاصات والتشكيل والنصاب وانعقادات اللجنة."""
    committee = get_object_or_404(
        Committee.objects.select_related("sector", "confidentiality"), id=committee_id
    )
    if not services.can_view_committee(request.user, committee):
        raise PermissionDenied("غير مصرح لك بالاطلاع على هذه اللجنة.")
    can_manage = services.can_manage_committee(request.user, committee)
    can_edit_master = services.can_edit_master(request.user, committee)

    if request.method == "POST":
        _require_manager(request.user, committee)
        action = request.POST.get("action")
        if action in {"update_master", "add_member", "remove_member"} and not can_edit_master:
            raise PermissionDenied("تعديل بيانات نوع اللجنة والتشكيل يحتاج منح «تعديل».")
        try:
            if action == "update_master":
                services.update_committee(
                    committee=committee, actor=request.user,
                    name=(request.POST.get("name") or committee.name).strip(),
                    code=(request.POST.get("code") or "").strip() or None,
                    sector_id=request.POST.get("sector_id") or None,
                    confidentiality_id=request.POST.get("confidentiality_id") or None,
                    mandate=(request.POST.get("mandate") or "").strip(),
                    quorum_kind=request.POST.get("quorum_kind") or Committee.QuorumKind.COUNT,
                    quorum_value=_int_or_none(request.POST.get("quorum_value")),
                    is_active=request.POST.get("is_active") == "on",
                    visibility=(request.POST.get("visibility") or committee.visibility),
                )
                messages.success(request, "تم تحديث بيانات اللجنة. التعديل يسري على كل انعقاداتها.")
            elif action == "add_member":
                user = get_object_or_404(User, id=request.POST.get("user_id"), is_active=True)
                services.add_member(
                    committee=committee, user=user, actor=request.user,
                    role=request.POST.get("role") or CommitteeMember.Role.MEMBER,
                    note=request.POST.get("note") or "",
                )
                messages.success(request, f"تمت إضافة {user} إلى تشكيل اللجنة.")
            elif action == "remove_member":
                seat = get_object_or_404(CommitteeMember, id=request.POST.get("member_id"), committee=committee)
                services.remove_member(seat=seat, actor=request.user)
                messages.success(request, "تم حذف العضو من التشكيل.")
            elif action == "create_session":
                target = committee
                chosen_id = _int_or_none(request.POST.get("committee_id"))
                if chosen_id and chosen_id != committee.id:
                    target = get_object_or_404(Committee, id=chosen_id)
                    if not services.can_manage_committee(request.user, target):
                        raise PermissionDenied("ليس لديك صلاحية فتح انعقاد لهذه اللجنة.")
                session = services.create_session(
                    committee=target, actor=request.user,
                    number=_int_or_none(request.POST.get("number")),
                    year=_int_or_none(request.POST.get("year")),
                    date=parse_date(request.POST.get("date") or "") or None,
                    notes=request.POST.get("notes") or "",
                )
                messages.success(request, f"تم تسجيل {session.title}. أضف موضوعاتها.")
                return redirect("committee_engine:session_detail", session_id=session.id)
        except ValueError as exc:
            messages.error(request, str(exc))
        return redirect("committee_engine:committee_detail", committee_id=committee.id)

    sessions = committee.sessions.annotate(topics_count=Count("topics")).select_related("committee")
    return render(request, "committee_engine/committee_detail.html", {
        "committee": committee,
        "seats": committee.members.select_related("user").order_by("role", "created_at"),
        "sessions": sessions,
        "users": _active_users(),
        "roles": CommitteeMember.Role.choices,
        "levels": _confidentiality_levels(),
        "sectors": _sectors(),
        "quorum_kinds": Committee.QuorumKind.choices,
        "can_manage": can_manage,
        "can_edit_master": can_edit_master,
        "current_year": timezone.localdate().year,
        "type_choices": [c for c in services.visible_committees(request.user)
                         if services.can_manage_committee(request.user, c)],
    })


@login_required
def session_detail(request, session_id: int):
    """صفحة الانعقاد: بياناته، التشكيل والنصاب من الماستر، الموضوعات وقراراتها والقرار الإداري."""
    session = get_object_or_404(
        CommitteeSession.objects.select_related("committee__sector", "committee__confidentiality"),
        id=session_id,
    )
    committee = session.committee
    if not services.can_view_session(request.user, session):
        raise PermissionDenied("غير مصرح لك بالاطلاع على هذا الانعقاد.")
    can_manage = services.can_manage_committee(request.user, committee)

    if request.method == "POST":
        _require_manager(request.user, committee)
        action = request.POST.get("action")
        try:
            if action == "assign_number":
                services.assign_session_number(
                    session=session, actor=request.user,
                    number=request.POST.get("number"),
                    year=request.POST.get("year"),
                    date=parse_date(request.POST.get("date") or "") or None,
                )
                messages.success(
                    request, f"تم إعطاء رقم الانعقاد: {session.title_with_date}.")
            elif action == "update_session":
                services.update_session(
                    session=session, actor=request.user,
                    date=parse_date(request.POST.get("date") or "") or None,
                    notes=request.POST.get("notes") or "",
                )
                messages.success(request, "تم تحديث بيانات الانعقاد.")
            elif action == "create_topic":
                topic = services.create_topic(
                    session=session, actor=request.user,
                    title=request.POST.get("title") or "",
                    kind=request.POST.get("kind") or SessionTopic.Kind.OTHER,
                    requester_name=(request.POST.get("requester_name") or "").strip()[:180],
                    summary=(request.POST.get("summary") or "").strip(),
                )
                messages.success(request, f"تم تسجيل موضوع الانعقاد رقم {topic.number}.")
            elif action == "set_decision":
                topic = get_object_or_404(SessionTopic, id=request.POST.get("topic_id"), session=session)
                services.set_decision(
                    topic=topic, actor=request.user,
                    outcome=request.POST.get("outcome") or SessionTopic.Outcome.PENDING,
                    decision=request.POST.get("decision") or "",
                )
                messages.success(request, f"تم تسجيل قرار الموضوع {topic.number}.")
            elif action == "save_admin_decision":
                # القرار الإداري تسجيل مستقل واختياري، لا علاقة له بنموذج قرار اللجنة
                topic = get_object_or_404(SessionTopic, id=request.POST.get("topic_id"), session=session)
                services.set_admin_decision(
                    topic=topic, actor=request.user,
                    number=request.POST.get("admin_decision_number") or "",
                    date=parse_date(request.POST.get("admin_decision_date") or "") or None,
                    note=request.POST.get("admin_decision_note") or "",
                )
                error = _store_admin_decision_file(request, topic)
                if error:
                    messages.error(request, error)
                messages.success(request, f"تم تسجيل القرار الإداري للموضوع {topic.number}.")
                return redirect(f"{reverse('committee_engine:session_detail', args=[session.id])}"
                                f"?open_admin={topic.id}")
            elif action == "clear_admin_decision":
                topic = get_object_or_404(SessionTopic, id=request.POST.get("topic_id"), session=session)
                services.clear_admin_decision(topic=topic, actor=request.user)
                messages.success(request, f"أصبح القرار الإداري للموضوع {topic.number}: لم يصدر.")
                return redirect(f"{reverse('committee_engine:session_detail', args=[session.id])}"
                                f"?open_admin={topic.id}")
            elif action == "upload_decision_image":
                topic = get_object_or_404(SessionTopic, id=request.POST.get("topic_id"), session=session)
                if request.FILES.get("decision_image") is None and request.FILES.get("admin_decision_image") is None:
                    messages.error(request, "اختر صورة القرار أولاً.")
                else:
                    error = _store_decision_image(request, topic)
                    if error:
                        messages.error(request, error)
                    else:
                        messages.success(request, "تم رفع صورة قرار اللجنة.")
            elif action == "save_topic":
                # نموذج الموضوع داخل قائمة الانعقاد: القرار والقرار الإداري وصورته والمرفق والربط
                topic = get_object_or_404(SessionTopic, id=request.POST.get("topic_id"), session=session)
                services.set_decision(
                    topic=topic, actor=request.user,
                    outcome=request.POST.get("outcome") or SessionTopic.Outcome.PENDING,
                    decision=request.POST.get("decision") or "",
                )
                topic.refresh_from_db()
                if request.FILES.get("decision_image") is not None:
                    error = _store_decision_image(request, topic)
                    if error:
                        messages.error(request, error)
                subject_id = (request.POST.get("subject_id") or "").strip()
                memo_id = (request.POST.get("memo_id") or "").strip()
                if subject_id or memo_id:
                    subject = Subject.objects.filter(id=subject_id).first() if subject_id else None
                    memo = Memo.objects.filter(id=memo_id).first() if memo_id else None
                    if subject is not None and not PermissionService.can_view_subject(request.user, subject):
                        raise PermissionDenied("غير مصرح لك بربط هذا الموضوع.")
                    if memo is not None and not PermissionService.can_view_subject(request.user, memo.subject):
                        raise PermissionDenied("غير مصرح لك بربط هذه المذكرة.")
                    if subject is not None or memo is not None:
                        services.link_topic_subject(
                            topic=topic, actor=request.user, subject=subject, memo=memo)
                upload = request.FILES.get("doc_file") or request.FILES.get("doc_scan")
                if upload is not None:
                    try:
                        services.attach_topic_document(
                            topic=topic, actor=request.user, uploaded_file=upload,
                            role=TopicAttachment.Role.TOPIC,
                            note=request.POST.get("doc_note") or "",
                        )
                    except ValidationError as exc:
                        messages.error(request, " ".join(exc.messages))
                    except ValueError as exc:
                        messages.error(request, str(exc))
                messages.success(request, f"تم حفظ موضوع {topic.number}.")
                return redirect(f"{reverse('committee_engine:session_detail', args=[session.id])}"
                                f"?open={topic.id}")
            elif action == "remove_decision_image":
                topic = get_object_or_404(SessionTopic, id=request.POST.get("topic_id"), session=session)
                services.clear_decision_image(topic=topic, actor=request.user)
                messages.success(request, "تم حذف صورة قرار اللجنة.")
            elif action == "hold":
                services.hold_session(session=session, actor=request.user)
                messages.success(request, "تم تسجيل انعقاد اللجنة. سجّل القرارات ثم أقفل الانعقاد.")
            elif action == "close":
                if session.is_open:
                    services.hold_session(session=session, actor=request.user)
                services.close_session(session=session, actor=request.user)
                messages.success(request, "تم إقفال الانعقاد. لا يُعدَّل موضوع أو قرار بعده.")
        except ValueError as exc:
            messages.error(request, str(exc))
        return redirect("committee_engine:session_detail", session_id=session.id)

    topics = [t for t in session.topics.select_related("subject", "memo").prefetch_related(
        "attachments__document__versions__attachments")
        if services.can_view_topic(request.user, t)]
    subject_query = (request.GET.get("q") or "").strip()
    import_results = []
    if subject_query and can_manage and session.is_open:
        import_results = list(
            PermissionService.filter_visible_subjects(
                Subject.objects.filter(
                    Q(title__icontains=subject_query) | Q(internal_number__icontains=subject_query)
                ).select_related("confidentiality"), request.user
            ).order_by("-id")[:20]
        )
    return render(request, "committee_engine/session_detail.html", {
        "subject_query": subject_query,
        "import_results": import_results,
        "session": session,
        "committee": committee,
        "seats": committee.members.select_related("user").order_by("role", "created_at"),
        "topics": topics,
        "users": _active_users(),
        "employees": Employee.objects.filter(is_active=True).order_by("full_name")[:800],
        "kinds": SessionTopic.Kind.choices,
        "outcomes": SessionTopic.Outcome.choices,
        "can_manage": can_manage,
        "editable": can_manage and not session.is_closed,
        "topics_editable": can_manage and session.is_open,
        "decided_count": sum(1 for t in topics if t.outcome != SessionTopic.Outcome.PENDING),
        "open_topic_id": _int_or_none(request.GET.get("open")),
        "open_admin_id": _int_or_none(request.GET.get("open_admin")),
        "visible_subjects": PermissionService.filter_visible_subjects(
            Subject.objects.select_related("confidentiality"), request.user
        ).order_by("-id")[:100],
        "visible_memos": Memo.objects.select_related("subject").order_by("-id")[:100],
        "checklist": services.close_checklist(session),
        "missing_checklist": [item for item in services.close_checklist(session) if not item["ok"]],
    })


@login_required
def topic_import(request):
    """إحالة موضوع من الاتصالات إلى انعقاد، أو استيراده من داخل الانعقاد — نفس الربط ونفس البيانات."""
    if request.method != "POST":
        return redirect("committee_engine:committee_list")
    session = get_object_or_404(
        CommitteeSession.objects.select_related("committee"), id=request.POST.get("session_id"))
    if not services.can_manage_committee(request.user, session.committee):
        raise PermissionDenied("ليس لديك صلاحية إضافة موضوعات إلى هذه اللجنة.")
    subject = get_object_or_404(Subject, id=request.POST.get("subject_id"))
    if not PermissionService.can_view_subject(request.user, subject):
        raise PermissionDenied("غير مصرح لك بإحالة هذا الموضوع.")
    back = _safe_next(request.POST.get("next"),
                      reverse("committee_engine:session_detail", args=[session.id]))
    try:
        topic = services.import_subject(session=session, actor=request.user, subject=subject)
        messages.success(
            request,
            f"تمت إحالة الموضوع إلى {session.committee.name} — {session.title} "
            f"برقم {topic.number}.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect(back)


@login_required
def session_print(request, session_id: int):
    """طباعة الانعقاد: بياناته وتشكيل اللجنة ونصابها وموضوعاته وقراراتها والقرارات الإدارية."""
    session = get_object_or_404(
        CommitteeSession.objects.select_related("committee__sector", "committee__confidentiality"),
        id=session_id,
    )
    if not services.can_view_session(request.user, session):
        raise PermissionDenied("غير مصرح لك بطباعة هذا الانعقاد.")
    topics = [t for t in session.topics.select_related("subject").prefetch_related(
        "attachments__document__versions__attachments")
        if services.can_view_topic(request.user, t)]
    return render(request, "committee_engine/session_print.html", {
        "session": session,
        "committee": session.committee,
        "topics": topics,
        "seats": session.committee.members.select_related("user").order_by("role", "created_at"),
    })


@login_required
def topic_detail(request, topic_id: int):
    """موضوع الانعقاد: قرار اللجنة، والقرار الإداري وصورته، وربطه الاختياري بموضوع الاتصالات."""
    topic = get_object_or_404(
        SessionTopic.objects.select_related("session__committee", "subject", "memo"),
        id=topic_id,
    )
    if not services.can_view_topic(request.user, topic):
        raise PermissionDenied("غير مصرح لك بالاطلاع على هذا الموضوع.")
    committee = topic.session.committee
    can_manage = services.can_manage_committee(request.user, committee)
    editable = can_manage and not topic.session.is_closed

    if request.method == "POST":
        if not can_manage:
            raise PermissionDenied("ليس لديك صلاحية تعديل موضوعات هذه اللجنة.")
        action = request.POST.get("action")
        try:
            if action == "link_subject":
                subject_id = request.POST.get("subject_id") or None
                memo_id = request.POST.get("memo_id") or None
                subject = Subject.objects.filter(id=subject_id).first() if subject_id else None
                memo = Memo.objects.filter(id=memo_id).first() if memo_id else None
                if subject is not None and not PermissionService.can_view_subject(request.user, subject):
                    raise PermissionDenied("غير مصرح لك بربط هذا الموضوع.")
                if memo is not None and not PermissionService.can_view_subject(request.user, memo.subject):
                    raise PermissionDenied("غير مصرح لك بربط هذه المذكرة.")
                if subject is None and memo is None:
                    messages.error(request, "اختر موضوعاً أو مذكرة للربط.")
                else:
                    services.link_topic_subject(topic=topic, actor=request.user, subject=subject, memo=memo)
                    messages.success(request, "تم ربط موضوع اللجنة، وسُجّل سطر في سجل الموضوع.")
            elif action == "unlink":
                services.link_topic_subject(topic=topic, actor=request.user, subject=None, memo=None)
                messages.success(request, "تم فصل الربط.")
            elif action == "set_decision":
                services.set_decision(
                    topic=topic, actor=request.user,
                    outcome=request.POST.get("outcome") or SessionTopic.Outcome.PENDING,
                    decision=request.POST.get("decision") or "",
                )
                messages.success(request, "تم تسجيل قرار اللجنة.")
            elif action == "save_admin_decision":
                services.set_admin_decision(
                    topic=topic, actor=request.user,
                    number=request.POST.get("admin_decision_number") or "",
                    date=parse_date(request.POST.get("admin_decision_date") or "") or None,
                    note=request.POST.get("admin_decision_note") or "",
                )
                error = _store_admin_decision_file(request, topic)
                if error:
                    messages.error(request, error)
                messages.success(request, "تم تسجيل القرار الإداري الصادر.")
            elif action == "clear_admin_decision":
                services.clear_admin_decision(topic=topic, actor=request.user)
                messages.success(request, "أصبح القرار الإداري: لم يصدر.")
            elif action == "upload_decision_image":
                error = _store_decision_image(request, topic)
                if error:
                    messages.error(request, error)
                elif error is None:
                    messages.error(request, "اختر صورة القرار أولاً.")
                else:
                    messages.success(request, "تم رفع صورة قرار اللجنة.")
            elif action == "remove_decision_image":
                services.clear_decision_image(topic=topic, actor=request.user)
                messages.success(request, "تم حذف صورة قرار اللجنة.")
        except ValueError as exc:
            messages.error(request, str(exc))
        return redirect("committee_engine:topic_detail", topic_id=topic.id)

    visible_subjects = PermissionService.filter_visible_subjects(
        Subject.objects.select_related("confidentiality"), request.user
    ).order_by("-id")[:200]
    visible_memos = Memo.objects.filter(subject__in=visible_subjects).select_related("subject").order_by("-id")[:200]
    attachments = list(
        topic.attachments.select_related("document").prefetch_related("document__versions__attachments")
    )
    attachment_groups = [
        {"role": TopicAttachment.Role.TOPIC, "label": "مستندات الموضوع",
         "links": [a for a in attachments if a.role == TopicAttachment.Role.TOPIC]},
        {"role": TopicAttachment.Role.DECISION, "label": "مستندات قرار اللجنة",
         "links": [a for a in attachments if a.role == TopicAttachment.Role.DECISION]},
    ]
    return render(request, "committee_engine/topic_detail.html", {
        "topic": topic,
        "attachment_groups": attachment_groups,
        "session": topic.session,
        "committee": committee,
        "subjects": visible_subjects,
        "memos": visible_memos,
        "outcomes": SessionTopic.Outcome.choices,
        "can_manage": editable,
    })


@login_required
def decision_image(request, topic_id: int):
    """صورة قرار اللجنة: تُقدَّم بعد التحقق من مشاهدة اللجنة، لا عبر مسار عام."""
    topic = get_object_or_404(SessionTopic.objects.select_related("session__committee"), id=topic_id)
    if not services.can_view_topic(request.user, topic):
        raise PermissionDenied("غير مصرح لك بالاطلاع على صورة قرار هذا الموضوع.")
    if not topic.decision_image:
        raise Http404("لا توجد صورة قرار لهذا الموضوع.")
    return FileResponse(topic.decision_image.open("rb"), as_attachment=False)


@login_required
def admin_decision_file(request, topic_id: int):
    """مرفق القرار الإداري: بعد التحقق من مشاهدة اللجنة، لا عبر مسار عام."""
    topic = get_object_or_404(SessionTopic.objects.select_related("session__committee"), id=topic_id)
    if not services.can_view_topic(request.user, topic):
        raise PermissionDenied("غير مصرح لك بالاطلاع على القرار الإداري لهذا الموضوع.")
    if not topic.admin_decision_file:
        raise Http404("لا يوجد مرفق قرار إداري لهذا الموضوع.")
    return FileResponse(topic.admin_decision_file.open("rb"), as_attachment=False)


@login_required
def topic_attachment_upload(request, topic_id: int):
    """إرفاق مستند بالموضوع أو بقرار اللجنة — ملف من الجهاز أو صورة من السكانر."""
    if request.method != "POST":
        return redirect("committee_engine:topic_list")
    topic = get_object_or_404(
        SessionTopic.objects.select_related("session__committee"), id=topic_id)
    if not services.can_manage_committee(request.user, topic.session.committee):
        raise PermissionDenied("ليس لديك صلاحية إرفاق مستندات بهذا الموضوع.")
    role = request.POST.get("role") or TopicAttachment.Role.TOPIC
    try:
        link = services.attach_topic_document(
            topic=topic, actor=request.user,
            uploaded_file=request.FILES.get("file") or request.FILES.get("scan"), role=role,
            note=request.POST.get("note") or "",
        )
        messages.success(request, f"تم إرفاق المستند «{link.filename}».")
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("committee_engine:topic_detail", topic_id=topic.id)


@login_required
def topic_attachment_remove(request, link_id: int):
    """فصل مرفق عن الموضوع — للمدير، والانعقاد غير مقفل."""
    if request.method != "POST":
        return redirect("committee_engine:topic_list")
    link = get_object_or_404(
        TopicAttachment.objects.select_related("topic__session__committee", "document"), id=link_id)
    if not services.can_manage_committee(request.user, link.topic.session.committee):
        raise PermissionDenied("ليس لديك صلاحية حذف مرفقات هذا الموضوع.")
    try:
        topic = services.detach_topic_document(link=link, actor=request.user)
        messages.success(request, "تم حذف المرفق من الموضوع.")
    except ValueError as exc:
        topic = link.topic
        messages.error(request, str(exc))
    return redirect("committee_engine:topic_detail", topic_id=topic.id)


@login_required
def topic_attachment_download(request, link_id: int):
    """تنزيل أو عرض مرفق الموضوع بعد التحقق من مشاهدة اللجنة ومن سلامة الملف في الخزينة."""
    link = get_object_or_404(
        TopicAttachment.objects.select_related("topic__session__committee", "document"), id=link_id)
    if not services.can_view_topic(request.user, link.topic):
        raise PermissionDenied("غير مصرح لك بالاطلاع على مرفقات هذا الموضوع.")
    attachment = link.attachment
    if attachment is None:
        raise Http404("لا يوجد ملف مرفق بهذا المستند.")
    integrity = DocumentService.verify_attachment_integrity(attachment)
    if not integrity.get("ok") or not integrity.get("vault_path"):
        raise Http404(integrity.get("label") or "ملف المرفق غير متاح.")
    return FileResponse(
        open(integrity["vault_path"], "rb"), as_attachment=False,
        filename=attachment.original_filename,
    )
