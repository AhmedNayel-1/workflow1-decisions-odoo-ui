from datetime import date
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from documents.services import DocumentService

from .models import ActionType, LogFile, State

VAULT_FOLDER = "adminlog"


def active_users():
    """المستخدمون الذين يمكن إسناد إجراء تال إليهم: الحسابات المفعّلة فقط."""
    return get_user_model().objects.filter(is_active=True).order_by("first_name", "last_name", "username")


def read_action_form(post, files):
    """يرجع (القيم, الأخطاء). التصنيف والحالة من الجداول القابلة للتعديل (المفعّلة فقط)."""
    errors = []
    at = ActionType.objects.filter(pk=post.get("action_type") or 0, is_active=True).first()
    st = State.objects.filter(pk=post.get("state") or 0, is_active=True).first()
    if at is None:
        errors.append("اختر تصنيف الإجراء.")
    if st is None:
        errors.append("اختر الحالة.")
    try:
        d = date.fromisoformat(post.get("action_date", ""))
    except ValueError:
        d = None
        errors.append("اكتب تاريخ الإجراء.")
    assigned_to = None
    raw_assigned = (post.get("assigned_to") or "").strip()
    if raw_assigned:
        assigned_to = active_users().filter(pk=raw_assigned).first() if raw_assigned.isdigit() else None
        if assigned_to is None:
            errors.append("المستخدم المختار للإجراء التالي غير موجود أو غير مفعّل.")
    due = None
    raw_due = (post.get("due_date") or "").strip()
    if raw_due:
        try:
            due = date.fromisoformat(raw_due)
        except ValueError:
            errors.append("اكتب تاريخ الاستحقاق بالصيغة الصحيحة (سنة-شهر-يوم).")
    upl = files.getlist("docfile")
    for f in upl:
        try:
            DocumentService.validate_uploaded_file(f)
        except ValidationError as e:
            errors.append("%s: %s" % (f.name, "; ".join(e.messages)))
    return {"action_type": at, "state": st, "action_date": d, "note": post.get("note", "").strip(),
            "assigned_to": assigned_to, "due_date": due, "files": upl}, errors


def save_files(action, upl):
    for f in upl:
        rel, sha, size, mime = DocumentService.store_file_in_vault(f, VAULT_FOLDER)
        LogFile.objects.create(action=action, original_filename=Path(f.name).name, stored_relative_path=rel,
                               mime_type=mime, file_size=size, sha256_hash=sha)
