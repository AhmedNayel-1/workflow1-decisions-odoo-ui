import mimetypes
import urllib.parse
from datetime import date
from pathlib import Path

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from .forms_util import active_users, read_action_form, save_files
from .models import ActionType, LogAction, LogFile, LogSubject, State, SubjectClass
from .visibility import visible_subjects
from notifications.models import Notification
from notifications.services import NotificationService


def _lookups():
    return {"classes": SubjectClass.objects.filter(is_active=True), "types": ActionType.objects.filter(is_active=True),
            "states": State.objects.filter(is_active=True), "users": active_users()}


def _subject(request, pk):
    return get_object_or_404(visible_subjects(request.user).select_related("classification", "current_state", "owner", "current_holder"), pk=pk)


@login_required
def browse(request):
    q, cls, st = request.GET.get("q", "").strip(), request.GET.get("cls", ""), request.GET.get("state", "")
    qs = visible_subjects(request.user)
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(owner__first_name__icontains=q) | Q(owner__last_name__icontains=q) | Q(owner__username__icontains=q))
    if cls.isdigit():
        qs = qs.filter(classification_id=int(cls))
    if st.isdigit():
        qs = qs.filter(current_state_id=int(st))
    for key, lookup in (("from", "last_action_date__gte"), ("to", "last_action_date__lte")):
        try:
            qs = qs.filter(**{lookup: date.fromisoformat(request.GET.get(key, ""))})
        except ValueError:
            pass
    subjects = list(qs.select_related("classification", "current_state", "owner", "current_holder")[:300])
    latest = {}
    for a in LogAction.objects.filter(subject__in=subjects).select_related("action_type", "state").prefetch_related("files").order_by("action_date", "id"):
        latest[a.subject_id] = a
    for s in subjects:
        s.latest = latest.get(s.id)
    ctx = {"subjects": subjects, "q": q, "cls": cls, "st": st, "dfrom": request.GET.get("from", ""), "dto": request.GET.get("to", ""),
           "saved": request.GET.get("saved", ""), **_lookups()}
    return render(request, "adminlog/browse.html", ctx)


@login_required
def new(request):
    errors, pf = [], {"title": "", "cls": "", "start": date.today().isoformat(), "note": ""}
    if request.method == "POST":
        pf.update(title=request.POST.get("title", "").strip(), cls=request.POST.get("classification", ""),
                  start=request.POST.get("start_date", ""), note=request.POST.get("note", "").strip())
        sc = SubjectClass.objects.filter(pk=pf["cls"] or 0, is_active=True).first()
        if not pf["title"]:
            errors.append("اكتب عنوان الموضوع.")
        if sc is None:
            errors.append("اختر التصنيف.")
        try:
            d = date.fromisoformat(pf["start"])
        except ValueError:
            d = None
            errors.append("اكتب التاريخ.")
        upl = request.FILES.getlist("docfile")
        from django.core.exceptions import ValidationError
        from documents.services import DocumentService
        for f in upl:
            try:
                DocumentService.validate_uploaded_file(f)
            except ValidationError as e:
                errors.append("%s: %s" % (f.name, "; ".join(e.messages)))
        first_state = State.objects.filter(is_active=True).first()
        first_type = ActionType.objects.filter(is_active=True).first()
        if not errors and (first_state is None or first_type is None):
            errors.append("لا توجد حالات أو تصنيفات إجراء مفعّلة. أضفها من لوحة الإدارة.")
        if not errors:
            unit = getattr(request.user, "current_unit", None)
            s = LogSubject.objects.create(title=pf["title"], classification=sc, start_date=d, owner=request.user,
                                          created_by=request.user, org_unit=unit, sector=unit.sector if unit else None)
            a = LogAction.objects.create(subject=s, action_type=first_type, state=first_state, note=pf["note"] or "تسجيل الموضوع.",
                                         action_date=d, created_by=request.user)
            save_files(a, upl)
            s.refresh_current()
            return redirect("%s?saved=%d" % (reverse("adminlog:browse"), s.pk))
    return render(request, "adminlog/new.html", {"pf": pf, "errors": errors, **_lookups()})


@login_required
def detail(request, pk):
    s = _subject(request, pk)
    actions = list(s.actions.select_related("action_type", "state", "created_by", "edited_by", "assigned_to").prefetch_related("files"))
    latest = s.latest_action()
    return render(request, "adminlog/detail.html", {"s": s, "actions": actions, "latest": latest, "today": date.today().isoformat(),
                                                    "errors": request.GET.getlist("e"), **_lookups()})


def _notify_assignment(s, action, previous_assignee_id):
    """تنبيه داخلي للمسؤول عن الإجراء التالي. يُرسل فقط عند تغير المسؤول على آخر إجراء للموضوع."""
    if action.assigned_to_id is None or action.assigned_to_id == previous_assignee_id:
        return
    latest = s.latest_action()
    if latest is None or latest.pk != action.pk:
        return
    due = action.due_date.strftime("%Y-%m-%d") if action.due_date else "غير محدد"
    # لا يُكشف عنوان الموضوع إلا لمن يسمح له نطاق الرؤية برؤيته (نفس قاعدة عزل التنبيهات)
    if visible_subjects(action.assigned_to).filter(pk=s.pk).exists():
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
    previous_assignee_id = action.assigned_to_id if action is not None else None
    if action is None:
        action = LogAction(subject=s, created_by=request.user)
    else:
        action.edited_by, action.edited_at = request.user, timezone.now()
    action.action_type, action.state, action.action_date, action.note = vals["action_type"], vals["state"], vals["action_date"], vals["note"]
    action.assigned_to, action.due_date = vals["assigned_to"], vals["due_date"]
    action.save()
    save_files(action, vals["files"])
    s.refresh_current()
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
    a = get_object_or_404(LogAction.objects.select_related("subject"), pk=pk)
    s = _subject(request, a.subject_id)
    errors = []
    if request.method == "POST":
        errors = _apply(request, s, a)
        if not errors:
            return redirect("adminlog:detail", s.pk)
    return render(request, "adminlog/edit_action.html", {"s": s, "a": a, "errors": errors, **_lookups()})


@login_required
def serve_file(request, pk):
    f = get_object_or_404(LogFile.objects.select_related("action"), pk=pk)
    if not visible_subjects(request.user).filter(pk=f.action.subject_id).exists():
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
