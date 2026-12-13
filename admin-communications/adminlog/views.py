import mimetypes
import urllib.parse
from datetime import date
from pathlib import Path

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Case, F, IntegerField, OuterRef, Q, Subquery, When
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from . import referrals
from .forms_util import active_users, read_action_form, save_files
from .models import ActionType, LogAction, LogFile, LogReferral, LogReferralRecipient, LogRecord, State, SubjectClass
from .auto import class_for_transaction
from .visibility import visible_records
from core.models import ConfidentialityLevel, PriorityLevel, TransactionType
from organization.models import OrgUnit, Sector
from subjects.models import Subject
from subjects.write_service import ADMIN_LOG, ADMIN_LOG_TX_CODE, SubjectWriteService
from documents.services import DocumentService
from notifications.models import Notification
from notifications.services import NotificationService


def _lookups(include_referral=False, *, user=None, subject=None):
    types = ActionType.objects.filter(is_active=True)
    rtype = referrals.referral_type()
    if rtype is not None and not include_referral:
        # الإحالة لا تُسجّل كإجراء عادي: لها نموذجها الذي يحدد المستلم والمطلوب منه
        types = types.exclude(pk=rtype.pk)
    # المحال إليهم: نفس شجرة التوجيه ونفس نطاق الاتصالات الإدارية، لا كل حسابات النظام
    targets = referrals.referral_targets(user, subject) if user is not None else []
    tree = referrals.referral_tree(user, subject) if user is not None else []
    units = referrals.referral_units(user, subject) if user is not None else []
    return {"classes": SubjectClass.objects.filter(is_active=True), "types": types,
            "states": State.objects.filter(is_active=True), "users": active_users(), "referral_type": rtype,
            "referral_targets": targets, "referral_tree": tree, "referral_units": units,
            "has_referral_scope": bool(tree)}


def _parse_date(raw, errors, label):
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        errors.append("%s غير صالح." % label)
        return None


def _subject(request, pk):
    return get_object_or_404(
        visible_records(request.user).select_related(
            "classification", "subject", "subject__current_owner", "subject__org_unit", "subject__sector",
        ),
        pk=pk,
    )


def _with_latest(qs):
    """آخر إجراء لكل صف في استعلام واحد، وتُشتق منه الحالة والمسؤول والاستحقاق بلا تخزين مكرر."""
    latest = LogAction.objects.filter(record=OuterRef("pk")).order_by("-action_date", "-id")
    return qs.annotate(
        _last_action_date=Subquery(latest.values("action_date")[:1]),
        _current_state_id=Subquery(latest.values("state_id")[:1]),
        _current_holder_id=Subquery(latest.values("assigned_to_id")[:1]),
        _due_date=Subquery(latest.values("due_date")[:1]),
    )


@login_required
def browse(request):
    q, cls, st = request.GET.get("q", "").strip(), request.GET.get("cls", ""), request.GET.get("state", "")
    qs = _with_latest(visible_records(request.user).select_related(
        "classification", "subject", "subject__current_owner", "subject__org_unit", "subject__sector",
    ))
    if q:
        qs = qs.filter(Q(subject__title__icontains=q) | Q(subject__current_owner__first_name__icontains=q)
                       | Q(subject__current_owner__last_name__icontains=q) | Q(subject__current_owner__username__icontains=q))
    if cls.isdigit():
        qs = qs.filter(subject__transaction_type_id=int(cls))
    if st.isdigit():
        qs = qs.filter(_current_state_id=int(st))
    for key, lookup in (("from", "_last_action_date__gte"), ("to", "_last_action_date__lte")):
        try:
            qs = qs.filter(**{lookup: date.fromisoformat(request.GET.get(key, ""))})
        except ValueError:
            pass
    subjects = list(qs.order_by(F("_last_action_date").desc(nulls_last=True), "-subject_id")[:300])
    latest = {}
    for a in LogAction.objects.filter(record__in=subjects).select_related("action_type", "state").prefetch_related("files").order_by("action_date", "id"):
        latest[a.record_id] = a
    for s in subjects:
        s.latest = latest.get(s.id)
    inbox_count = _inbox_count(request.user)
    ctx = {"subjects": subjects, "q": q, "cls": cls, "st": st, "dfrom": request.GET.get("from", ""), "dto": request.GET.get("to", ""),
           "saved": request.GET.get("saved", ""), "referred": request.GET.get("ref", ""), "inbox_count": inbox_count,
           "tx_types": TransactionType.objects.filter(is_active=True).exclude(code=ADMIN_LOG_TX_CODE),
           **_lookups(user=request.user)}
    return render(request, "adminlog/browse.html", ctx)


@login_required
def new(request):
    """تسجيل موضوع في السجل الإداري بنفس خانات التسجيل في الاتصالات الإدارية والمتابعة.

    «التصنيف» بقى هو نوع المعاملة نفسه، وتاريخ البدء بقى تاريخ تسجيل الموضوع. اللي بيفضل خاصاً
    بالسجل هو طريقة العمل بس: المسؤول عن الإجراء الأول، وملاحظة الإجراء الأول، والإحالة.
    """
    errors = []
    first_state = State.objects.filter(is_active=True).first()
    unit0 = getattr(request.user, "current_unit", None)
    pf = {"title": "", "tx": "", "direction": "IN", "sector": str(getattr(unit0, "sector_id", "") or ""),
          "org_unit": str(getattr(unit0, "id", "") or ""), "confidentiality": "", "priority": "",
          "owner": str(request.user.id), "applicant": "", "external_source": "", "description": "",
          "incoming_number": "", "received_date": timezone.localdate().isoformat(), "due_date": "",
          "start": date.today().isoformat(), "note": "",
          "refer_users": [], "refer_units": [], "refer_required": "", "refer_state": "", "refer_due": "", "refer_note": ""}
    targets = referrals.referral_targets(request.user)
    units = referrals.referral_units(request.user)
    if request.method == "POST":
        for key in ("title", "tx", "direction", "sector", "org_unit", "confidentiality", "priority", "owner",
                    "applicant", "external_source", "description", "incoming_number", "received_date",
                    "due_date", "note", "refer_required", "refer_state", "refer_due", "refer_note"):
            if key in request.POST:
                pf[key] = (request.POST.get(key) or "").strip()
        # تاريخ تسجيل الموضوع (اسم الحقل في الشاشة start_date)
        if (request.POST.get("start_date") or "").strip():
            pf["start"] = (request.POST.get("start_date") or "").strip()
        pf["refer_users"] = [x for x in request.POST.getlist("refer_user_ids") if x.isdigit()]
        pf["refer_units"] = [x for x in request.POST.getlist("refer_unit_ids") if x.isdigit()]
        # الافتراضيات قبل التحقق: الشاشات القديمة والاختبارات ما بتبعتش السرية والأولوية
        if not pf["confidentiality"]:
            c0 = ConfidentialityLevel.objects.filter(is_active=True).order_by("rank").first()
            pf["confidentiality"] = str(c0.pk) if c0 is not None else ""
        if not pf["priority"]:
            p0 = PriorityLevel.objects.filter(is_active=True).order_by("rank").first()
            pf["priority"] = str(p0.pk) if p0 is not None else ""

        tx = (TransactionType.objects.filter(pk=pf["tx"] or 0, is_active=True)
              .exclude(code=ADMIN_LOG_TX_CODE).first())
        conf = ConfidentialityLevel.objects.filter(pk=pf["confidentiality"] or 0, is_active=True).first()
        prio = PriorityLevel.objects.filter(pk=pf["priority"] or 0, is_active=True).first()
        owner = active_users().filter(pk=pf["owner"] or 0).first()
        sector = Sector.objects.filter(pk=pf["sector"] or 0).first()
        unit = OrgUnit.objects.filter(pk=pf["org_unit"] or 0).first()
        if not pf["title"]:
            errors.append("اكتب عنوان الموضوع.")
        if tx is None:
            errors.append("اختر نوع المعاملة.")
        if pf["direction"] not in ("IN", "OUT"):
            errors.append("اختر اتجاه المعاملة: وارد أو صادر.")
        if owner is None:
            errors.append("اختر المسؤول عن الموضوع.")
        received = _parse_date(pf["received_date"], errors, "تاريخ الاستلام / الإرسال")
        due = _parse_date(pf["due_date"], errors, "تاريخ الاستحقاق") if pf["due_date"] else None
        try:
            d = date.fromisoformat(pf["start"])
        except ValueError:
            d = received or timezone.localdate()
        upl = request.FILES.getlist("docfile")
        for f in upl:
            try:
                DocumentService.validate_uploaded_file(f)
            except ValidationError as e:
                errors.append("%s: %s" % (f.name, "; ".join(e.messages)))
        first_types = ActionType.objects.filter(is_active=True)
        rtype = referrals.referral_type()
        if rtype is not None:
            first_types = first_types.exclude(pk=rtype.pk)
        first_type = first_types.first()
        if not errors and (first_state is None or first_type is None):
            errors.append("لا توجد حالات أو تصنيفات إجراء مفعّلة. أضفها من لوحة الإدارة.")
        ref_values = None
        if not errors:
            try:
                ref_values = referrals.parse_create_referral(request.POST, targets=targets, units=units, action_date=d)
            except ValidationError as exc:
                errors.extend(exc.messages)
        if not errors:
            try:
                with transaction.atomic():
                    extra = {"sector": sector, "org_unit": unit, "current_owner": owner,
                             "applicant_name": pf["applicant"], "external_source": pf["external_source"],
                             "description": pf["description"], "incoming_number": pf["incoming_number"],
                             "received_date": received, "due_date": due,
                             "status": Subject.Status.INCOMING if pf["direction"] == "IN" else Subject.Status.NEW,
                             "apply_sla_default": False}
                    # السرية والأولوية: لو مفيش صف مفعّل في القاعدة، طبقة الكتابة بتهيّئ الافتراضي
                    if conf is not None:
                        extra["confidentiality"] = conf
                    if prio is not None:
                        extra["priority"] = prio
                    subject = SubjectWriteService.create_subject(
                        app=ADMIN_LOG, actor=request.user, title=pf["title"],
                        transaction_type=tx, direction=pf["direction"], **extra
                    )
                    s = LogRecord.objects.create(subject=subject, classification=class_for_transaction(tx), start_date=d)
                    a = LogAction.objects.create(record=s, action_type=first_type, state=first_state, note=pf["note"] or "تسجيل الموضوع.",
                                                 action_date=d, created_by=request.user)
                    save_files(a, upl)
                    if ref_values is not None:
                        referrals.create_referral(subject=s, referred_by=request.user, **ref_values)
            except ValidationError as exc:
                errors.extend(exc.messages)
            else:
                return redirect("%s?saved=%d%s" % (reverse("adminlog:browse"), s.pk,
                                                  "&ref=1" if ref_values is not None else ""))
    if not pf["refer_state"]:
        default_state = State.objects.filter(name="تحت الإجراء", is_active=True).first() or first_state
        pf["refer_state"] = str(default_state.pk) if default_state is not None else ""
    return render(request, "adminlog/new.html", {
        "pf": pf, "errors": errors,
        "tx_types": TransactionType.objects.filter(is_active=True).exclude(code=ADMIN_LOG_TX_CODE),
        "sectors": Sector.objects.filter(is_active=True),
        "org_units": OrgUnit.objects.filter(is_active=True).order_by("name"),
        "confidentialities": ConfidentialityLevel.objects.filter(is_active=True).order_by("rank"),
        "priorities": PriorityLevel.objects.filter(is_active=True).order_by("rank"),
        **_lookups(user=request.user)})


@login_required
def detail(request, pk):
    s = _subject(request, pk)
    actions = list(s.actions.select_related("action_type", "state", "created_by", "edited_by", "assigned_to").prefetch_related("files"))
    latest = s.latest_action()
    refs = {r.action_id: r for r in LogReferral.objects.filter(action__in=actions).select_related(
        "target_user", "referred_by", "received_by").prefetch_related("recipients__target_user", "recipients__target_unit")}
    for a in actions:
        a.referral_record = refs.get(a.id)
    # خطواتي المفتوحة على الموضوع: باسمي أو باسم وحدتي (نفس قاعدة الوارد)
    mine = []
    for r in refs.values():
        for rec in r.recipients.all():
            if rec.is_open and referrals.can_act_for(rec, request.user):
                mine.append(rec)
    _tone_map = {"amber": "warn", "blue": "info", "green": "ok", "red": "bad", "gray": ""}
    if mine:
        _note = {"eyebrow": "بانتظار إجرائك", "title": "وصلتك إحالة على هذا الموضوع",
                 "text": "أكّد الاستلام ثم سجّل الإفادة أو أرجع الإحالة إلى المحيل."}
    else:
        _note = {"eyebrow": "الخطوة التالية", "title": "أضف إجراءً أو أحِل الموضوع",
                 "text": "كل إجراء تضيفه يغيّر حالة الموضوع. الإحالة تحوّله إلى الموظف أو الوحدة المختصة."}
    sp_ctx = {
        "sp_app": "السجل الإداري",
        "sp_number": s.subject.internal_number,
        "sp_title": s.subject.title,
        "sp_status": s.current_state.name if s.current_state else "بدون حالة",
        "sp_tone": _tone_map.get(getattr(s.current_state, "tone", ""), ""),
        "sp_overdue": bool(getattr(s, "is_overdue", False)),
        "sp_conf": s.classification.name,
        "sp_prio": "",
        "sp_facts": [
            {"label": "المسؤول", "value": s.owner.get_full_name() or s.owner.username},
            {"label": "المسؤول الحالي", "value": (s.current_holder.get_full_name() or s.current_holder.username) if s.current_holder else "بدون إسناد"},
            {"label": "الاستحقاق", "value": s.due_date.strftime("%Y-%m-%d") if s.due_date else "—", "num": True},
            {"label": "بدأ في", "value": s.start_date.strftime("%Y-%m-%d") if s.start_date else "—", "num": True},
            {"label": "عدد الإجراءات", "value": str(len(actions)), "num": True},
        ],
        "sp_role": __import__("subjects.roles", fromlist=["x"]).role_card(request.user, {"can_act": True}),
        "sp_note": _note,
        "sp_actions": "adminlog/_sp_actions.html",
        # الجسر: هل الموضوع معالَج في الاتصالات أيضاً، وهل يحق لهذا المستخدم تحويله
        "bridge": __import__("subjects.handover", fromlist=["x"]).bridge_log(request.user, s),
    }
    from subjects import record_view as rv

    _holder = (s.current_holder.get_full_name() or s.current_holder.username) if s.current_holder else "بدون إسناد"
    _vals = rv.subject_values(s.subject, _holder)
    # الاستحقاق في السجل مشتق من آخر إجراء، مش من حقل الموضوع المشترك
    _vals["الاستحقاق"] = s.due_date.strftime("%Y-%m-%d") if s.due_date else ""
    _vals["تصنيف السجل"] = s.subject.transaction_type.name if getattr(s.subject, "transaction_type_id", None) else ""
    _vals["حالة السجل"] = s.current_state.name if s.current_state else ""
    record = {
        "title": s.subject.title,
        "number": s.subject.internal_number,
        "tags": rv.tags(s.subject),
        "meta": rv.meta(s.subject),
        "description": s.subject.description,
        "rows": rv.rows(**_vals),
        "status": [{"label": st.name, "current": st.id == s.current_state_id, "visited": True}
                   for st in State.objects.filter(is_active=True).order_by("sort", "id")],
        "tabs": rv.tabs({"documents": sum(a.files.count() for a in actions), "memos": 0,
                         "referrals": s.referrals.count(), "tasks": 0, "closure": len(actions), "stages": 0}),
        "guidance": "الخطوة التالية — أضف إجراءً أو أجل الموضوع، أو أحله إلى الموظف أو الوحدة المختصة.",
        "bridge": sp_ctx["bridge"].get("to_other"),
    }
    return render(request, "adminlog/detail.html", {**sp_ctx, "record": record, "s": s, "actions": actions, "latest": latest, "today": date.today().isoformat(),
                                                    "errors": request.GET.getlist("e"), "saved": request.GET.get("saved", ""),
                                                    "my_referrals": mine, **_lookups(user=request.user, subject=s)})


def _notify_assignment(s, action, previous_assignee_id):
    """تنبيه داخلي للمسؤول عن الإجراء التالي. يُرسل فقط عند تغير المسؤول على آخر إجراء للموضوع."""
    if action.assigned_to_id is None or action.assigned_to_id == previous_assignee_id:
        return
    latest = s.latest_action()
    if latest is None or latest.pk != action.pk:
        return
    due = action.due_date.strftime("%Y-%m-%d") if action.due_date else "غير محدد"
    # لا يُكشف عنوان الموضوع إلا لمن يسمح له نطاق الرؤية برؤيته (نفس قاعدة عزل التنبيهات)
    if visible_records(action.assigned_to).filter(pk=s.pk).exists():
        message = "أُسندت متابعة الإجراء التالي في الموضوع «%s». تاريخ الاستحقاق: %s." % (s.title, due)
    else:
        message = "أُسندت متابعة إجراء لاحق في أحد موضوعات السجل الإداري. تاريخ الاستحقاق: %s." % due
    NotificationService.notify(
        recipient=action.assigned_to,
        title="تكليف بإجراء لاحق في السجل الإداري",
        message=message,
        category=Notification.Category.TASK,
        link_url=reverse("adminlog:detail", args=[s.pk]),
    )


def _apply(request, s, action):
    vals, errors = read_action_form(request.POST, request.FILES)
    if errors:
        return errors
    rtype = referrals.referral_type()
    existing_ref = getattr(action, "referral", None) if action is not None and action.pk else None
    if rtype is not None and vals["action_type"].pk == rtype.pk and existing_ref is None:
        return ["الإحالة تُسجّل من زر «إحالة» مع تحديد المستلم والمطلوب منه، ولا تُسجّل كإجراء عادي."]
    if existing_ref is not None:
        if rtype is not None and vals["action_type"].pk != rtype.pk:
            return ["لا يمكن تغيير تصنيف إجراء الإحالة؛ أضف إجراءً جديداً بدلاً من تعديله."]
        # العهدة تبقى للمحال إليه حتى يرد أو يُرجع الإحالة
        vals["assigned_to"] = existing_ref.target_user or referrals.next_holder(existing_ref, None)
    previous_assignee_id = action.assigned_to_id if action is not None else None
    if vals["due_date"] and vals["action_date"] and vals["due_date"] < vals["action_date"]:
        return ["تاريخ الاستحقاق قبل تاريخ الإجراء."]
    if vals["due_date"] and s.start_date and vals["due_date"] < s.start_date:
        return ["تاريخ الاستحقاق قبل تاريخ بدء الموضوع."]
    if action is None:
        action = LogAction(record=s, created_by=request.user)
    else:
        action.edited_by, action.edited_at = request.user, timezone.now()
    action.action_type, action.state, action.action_date, action.note = vals["action_type"], vals["state"], vals["action_date"], vals["note"]
    action.assigned_to, action.due_date = vals["assigned_to"], vals["due_date"]
    action.save()
    save_files(action, vals["files"])
    _notify_assignment(s, action, previous_assignee_id)
    return []


@login_required
def action_add(request, pk):
    s = _subject(request, pk)
    if request.method == "POST":
        errors = _apply(request, s, None)
        if errors:
            return redirect("%s?%s" % (reverse("adminlog:detail", args=[pk]), urllib.parse.urlencode([("e", e) for e in errors])))
    return redirect("adminlog:detail", pk)


@login_required
def action_edit(request, pk):
    a = get_object_or_404(LogAction.objects.select_related("record"), pk=pk)
    s = _subject(request, a.record_id)
    errors = []
    if request.method == "POST":
        errors = _apply(request, s, a)
        if not errors:
            return redirect("adminlog:detail", s.pk)
    return render(request, "adminlog/edit_action.html", {"s": s, "a": a, "errors": errors, **_lookups(include_referral=True, user=request.user, subject=s)})


def _my_recipients(user):
    """خطوات الإحالة الموجهة للمستخدم: باسمه، أو إلى وحدته الحالية كوحدة (نفس قاعدة الاتصالات الإدارية)."""
    q = Q(target_user=user)
    unit = getattr(user, "current_unit", None)
    if unit is not None:
        q |= Q(target_unit=unit, target_user__isnull=True)
    return LogReferralRecipient.objects.filter(q)


def _inbox_count(user):
    """عدد الإحالات المفتوحة في وارد المستخدم (شارة على زر «الوارد»)."""
    if not getattr(user, "is_authenticated", False):
        return 0
    return _my_recipients(user).filter(
        status__in=[LogReferralRecipient.Status.PENDING, LogReferralRecipient.Status.RECEIVED],
        referral__record__in=visible_records(user),
    ).count()


@login_required
def referral_inbox(request):
    """وارد الإحالات وصادرها في السجل الإداري."""
    open_first = Case(
        When(status=LogReferralRecipient.Status.PENDING, then=0),
        When(status=LogReferralRecipient.Status.RECEIVED, then=1),
        default=2, output_field=IntegerField(),
    )
    incoming = list(
        _my_recipients(request.user)
        .filter(referral__record__in=visible_records(request.user))
        .select_related("referral", "referral__record", "referral__record__subject",
                        "referral__record__classification", "referral__referred_by", "referral__action", "target_user", "target_unit")
        .annotate(open_order=open_first)
        .order_by("open_order", "referral__action__due_date", "-created_at")
    )
    outgoing = list(
        LogReferral.objects.filter(referred_by=request.user)
        .select_related("record", "record__subject", "record__classification", "target_user", "received_by", "action")
        .prefetch_related("recipients__target_user", "recipients__target_unit")
        .order_by("-created_at")
    )
    return render(request, "adminlog/inbox.html", {
        "incoming": incoming, "outgoing": outgoing, "today": timezone.localdate(),
        "errors": request.GET.getlist("e"), "inbox_count": _inbox_count(request.user), **_lookups(user=request.user),
    })


@login_required
def referral_add(request, pk):
    """تسجيل إحالة على موضوع: إجراء من نوع «إحالة» + وارد لكل مستلم (شخص أو وحدة)."""
    s = _subject(request, pk)
    if request.method != "POST":
        return redirect("adminlog:detail", pk)
    try:
        values = referrals.parse_referral_form(request.POST, targets=referrals.referral_targets(request.user, s),
                                               units=referrals.referral_units(request.user, s))
        referrals.create_referral(subject=s, referred_by=request.user, **values)
    except ValidationError as exc:
        return redirect("%s?%s" % (reverse("adminlog:detail", args=[pk]),
                                  urllib.parse.urlencode([("e", m) for m in exc.messages])))
    return redirect("%s?saved=1" % reverse("adminlog:detail", args=[pk]))


def _referral_or_404(pk):
    return get_object_or_404(
        LogReferral.objects.select_related("record", "record__subject", "referred_by", "target_user", "action")
        .prefetch_related("recipients__target_user", "recipients__target_unit"), pk=pk)


def _resolve_recipient(referral, user, post):
    """تحديد خطوة المستخدم على الإحالة من الطلب، مع التحقق من أنها له فعلاً."""
    raw = (post.get("recipient") or "").strip()
    recs = list(referral.recipients.all())
    if raw.isdigit():
        rec = next((r for r in recs if r.pk == int(raw)), None)
        if rec is None:
            raise ValidationError("المستلم المحدد غير مرتبط بهذه الإحالة.")
        if not referrals.can_act_for(rec, user):
            raise PermissionDenied("هذه الإحالة ليست موجهة إليك.")
        return rec
    rec = referrals.recipient_for(referral, user)
    if rec is not None:
        return rec
    # لا خطوة مفتوحة: نمرّر خطوة المستخدم المغلقة ليصل إليه سبب واضح بدل رفض مبهم
    closed = next((r for r in recs if referrals.can_act_for(r, user)), None)
    if closed is None:
        raise PermissionDenied("هذه الإحالة ليست موجهة إليك.")
    return closed


def _referral_action(request, pk, handler):
    """تشغيل خطوة على إحالة (استلام / رد / إرجاع) ثم الرجوع إلى نفس الشاشة."""
    referral = _referral_or_404(pk)
    if request.method != "POST":
        return redirect("adminlog:detail", referral.subject_id)
    try:
        recipient = _resolve_recipient(referral, request.user, request.POST)
        handler(recipient, request.user, request.POST)
    except ValidationError as exc:
        return redirect("%s?%s" % (reverse("adminlog:inbox"), urllib.parse.urlencode([("e", m) for m in exc.messages])))
    nxt = request.POST.get("next") or ""
    if nxt.startswith("/") and not nxt.startswith("//"):
        return redirect(nxt)
    return redirect("adminlog:detail", referral.subject_id)


@login_required
def referral_receive(request, pk):
    return _referral_action(request, pk, lambda recipient, user, post: referrals.acknowledge(recipient, user))


@login_required
def referral_respond(request, pk):
    return _referral_action(request, pk, lambda recipient, user, post: referrals.respond(
        recipient, user, post.get("response_notes", ""), post.get("next_due", "")))


@login_required
def referral_return(request, pk):
    return _referral_action(request, pk, lambda recipient, user, post: referrals.return_to_sender(recipient, user, post.get("reason", "")))


@login_required
def serve_file(request, pk):
    f = get_object_or_404(LogFile.objects.select_related("action"), pk=pk)
    if not visible_records(request.user).filter(pk=f.action.record_id).exists():
        raise Http404()
    root = Path(settings.SECURE_STORAGE_ROOT).resolve()
    path = (root / f.stored_relative_path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise Http404()
    resp = FileResponse(open(path, "rb"), content_type=f.mime_type or mimetypes.guess_type(f.original_filename)[0] or "application/octet-stream")
    resp["Content-Disposition"] = "inline; filename*=UTF-8''%s" % urllib.parse.quote(f.original_filename)
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Cache-Control"] = "private, no-store"
    return resp
