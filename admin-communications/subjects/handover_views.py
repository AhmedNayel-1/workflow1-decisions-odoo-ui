"""شاشات التحويل بين الاتصالات الإدارية/المتابعة والسجل الإداري.

كل شاشة تجمع أقل بيانات ممكنة: التحويل للسجل محتاج تصنيف وتاريخ البدء والمسؤول عن الإجراء
الأول؛ والتحويل للاتصالات محتاج بيانات المعاملة اللي شاشة الاتصالات نفسها بتطلبها. الباقي
بياخده الموضوع من مكانه الواحد، فمافيش إعادة كتابة ولا نسخة تانية من البيانات.
"""
from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from adminlog.forms_util import active_users
from adminlog.models import SubjectClass
from core.models import ConfidentialityLevel, PriorityLevel, TransactionType
from organization.models import OrgUnit, Sector
from subjects.models import Subject

from . import handover
from .write_service import ADMIN_LOG_TX_CODE


def _subject(subject_id):
    return get_object_or_404(
        Subject.all_objects.select_related(
            "transaction_type", "sector", "org_unit", "confidentiality", "priority", "current_owner",
        ),
        id=subject_id,
    )


@login_required
def handover_to_log(request, subject_id):
    subject = _subject(subject_id)
    if not handover.can_hand_to_log(request.user, subject):
        raise PermissionDenied("لا تملك صلاحية تحويل هذا الموضوع إلى السجل الإداري.")
    errors = []
    form = {"classification": "", "start_date": timezone.localdate().isoformat(),
            "assignee": str(request.user.id), "note": ""}
    if request.method == "POST":
        form.update(classification=(request.POST.get("classification") or "").strip(),
                    start_date=(request.POST.get("start_date") or "").strip(),
                    assignee=(request.POST.get("assignee") or "").strip(),
                    note=(request.POST.get("note") or "").strip())
        classification = SubjectClass.objects.filter(pk=form["classification"] or 0, is_active=True).first()
        try:
            start = date.fromisoformat(form["start_date"])
        except ValueError:
            start = None
        assignee = active_users().filter(pk=form["assignee"] or 0).first()
        if classification is None:
            errors.append("اختر تصنيف الموضوع في السجل الإداري.")
        if start is None:
            errors.append("اكتب تاريخ البدء في السجل.")
        if assignee is None:
            errors.append("اختر المسؤول عن الإجراء الأول.")
        if not errors:
            try:
                record = handover.hand_to_log(subject=subject, actor=request.user, classification=classification,
                                              start_date=start, assignee=assignee, note=form["note"])
            except (PermissionDenied, ValidationError) as exc:
                errors.extend(exc.messages if hasattr(exc, "messages") else [str(exc)])
            else:
                messages.success(request, "تم تحويل الموضوع إلى السجل الإداري بنفس رقمه وتاريخه.")
                return redirect("%s?saved=1" % _detail_url(record))
    from adminlog.auto import is_unclassified

    record = getattr(subject, "adminlog_record", None)
    return render(request, "subjects/handover_log.html", {
        "subject": subject, "errors": errors, "form": form,
        "classes": SubjectClass.objects.filter(is_active=True), "users": active_users(),
        # موضوع له صف تسجيل تلقائي بتصنيف «غير مصنّف»: الشاشة دي بتحدد تصنيفه بدل ما تفتح صف جديد
        "upgrade": record is not None and is_unclassified(record),
    })


def _detail_url(record):
    from django.urls import reverse

    return reverse("adminlog:detail", args=[record.pk])


@login_required
def handover_to_comms(request, subject_id):
    subject = _subject(subject_id)
    if not handover.can_hand_to_comms(request.user, subject):
        raise PermissionDenied("لا تملك صلاحية تحويل هذا الموضوع إلى الاتصالات الإدارية.")
    errors = []
    form = {
        "transaction_type": "", "direction": "IN",
        "sector": str(subject.sector_id or ""), "org_unit": str(subject.org_unit_id or ""),
        "confidentiality": str(subject.confidentiality_id), "priority": str(subject.priority_id),
        "owner": str(request.user.id), "due_date": "", "applicant_name": subject.applicant_name,
        "external_source": subject.external_source, "note": "",
    }
    if request.method == "POST":
        for key in form:
            if key in request.POST:
                form[key] = (request.POST.get(key) or "").strip()
        transaction_type = (TransactionType.objects.filter(pk=form["transaction_type"] or 0, is_active=True)
                            .exclude(code=ADMIN_LOG_TX_CODE).first())
        confidentiality = ConfidentialityLevel.objects.filter(pk=form["confidentiality"] or 0, is_active=True).first()
        priority = PriorityLevel.objects.filter(pk=form["priority"] or 0, is_active=True).first()
        owner = active_users().filter(pk=form["owner"] or 0).first()
        sector = Sector.objects.filter(pk=form["sector"] or 0).first()
        unit = OrgUnit.objects.filter(pk=form["org_unit"] or 0).first()
        due = None
        if form["due_date"]:
            try:
                due = date.fromisoformat(form["due_date"])
            except ValueError:
                errors.append("تاريخ الاستحقاق غير صالح.")
        if transaction_type is None:
            errors.append("اختر نوع المعاملة في الاتصالات الإدارية.")
        if form["direction"] not in ("IN", "OUT"):
            errors.append("اختر اتجاه المعاملة: وارد أو صادر.")
        if confidentiality is None or priority is None:
            errors.append("اختر درجة السرية والأولوية.")
        if owner is None:
            errors.append("اختر المسؤول عن الموضوع.")
        if not errors:
            try:
                handover.hand_to_comms(
                    subject=subject, actor=request.user, transaction_type=transaction_type,
                    direction=form["direction"], confidentiality=confidentiality, priority=priority, owner=owner,
                    sector=sector, org_unit=unit, due_date=due,
                    applicant_name=form["applicant_name"], external_source=form["external_source"],
                    note=form["note"],
                )
            except (PermissionDenied, ValidationError) as exc:
                errors.extend(exc.messages if hasattr(exc, "messages") else [str(exc)])
            else:
                messages.success(request, "تم تحويل الموضوع إلى الاتصالات الإدارية بنفس رقمه وتاريخه.")
                return redirect("subjects:subject_detail", subject_id=subject.id)
    return render(request, "subjects/handover_comms.html", {
        "subject": subject, "errors": errors, "form": form,
        "transaction_types": TransactionType.objects.filter(is_active=True).exclude(code=ADMIN_LOG_TX_CODE),
        "sectors": Sector.objects.filter(is_active=True),
        "units": OrgUnit.objects.select_related("sector").order_by("name"),
        "confidentialities": ConfidentialityLevel.objects.filter(is_active=True).order_by("rank"),
        "priorities": PriorityLevel.objects.filter(is_active=True).order_by("rank"),
        "users": active_users(),
    })
