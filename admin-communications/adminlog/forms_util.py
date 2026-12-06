from datetime import date
from pathlib import Path

from django.core.exceptions import ValidationError

from documents.services import DocumentService

from .models import ActionType, LogFile, State

VAULT_FOLDER = "adminlog"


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
    upl = files.getlist("docfile")
    for f in upl:
        try:
            DocumentService.validate_uploaded_file(f)
        except ValidationError as e:
            errors.append("%s: %s" % (f.name, "; ".join(e.messages)))
    return {"action_type": at, "state": st, "action_date": d, "note": post.get("note", "").strip(), "files": upl}, errors


def save_files(action, upl):
    for f in upl:
        rel, sha, size, mime = DocumentService.store_file_in_vault(f, VAULT_FOLDER)
        LogFile.objects.create(action=action, original_filename=Path(f.name).name, stored_relative_path=rel,
                               mime_type=mime, file_size=size, sha256_hash=sha)
