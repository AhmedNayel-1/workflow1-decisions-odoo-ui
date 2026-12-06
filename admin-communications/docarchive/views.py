import mimetypes
from datetime import date
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from docmanag.distribution import form_context
from documents.services import DocumentService

from .models import AccessLog, ArchivedDocument, ArchivedFile
from .visibility import S, chain_above_user_ids, searchable_documents, visible_documents

VAULT_FOLDER = "docarchive"
SECRET_LEVELS = (S.SECRET, S.TOP)


def _users():
    return get_user_model().objects.filter(is_active=True).select_related("employee").order_by("username")


@login_required
def new(request):
    User = get_user_model()
    users = list(_users())
    errors = []
    pf = {"title": "", "classification": "admin_decision", "doc_date": date.today().isoformat(),
          "secrecy": S.NORMAL, "res_ids": chain_above_user_ids(request.user)}
    if request.method == "POST":
        pf.update(title=request.POST.get("title", "").strip(), classification=request.POST.get("classification", ""),
                  doc_date=request.POST.get("doc_date", ""), secrecy=request.POST.get("secrecy", S.NORMAL),
                  res_ids={int(x) for x in request.POST.getlist("resevers") if x.isdigit()})
        files = request.FILES.getlist("docfile")
        if not pf["title"]:
            errors.append("اكتب عنوان المستند.")
        if pf["classification"] not in dict(ArchivedDocument.CLASSIFICATIONS):
            errors.append("اختر التصنيف.")
        if pf["secrecy"] not in S.values:
            errors.append("اختر درجة السرية.")
        try:
            d = date.fromisoformat(pf["doc_date"])
        except ValueError:
            d = None
            errors.append("اكتب تاريخ المستند.")
        if not files:
            errors.append("أرفق ملفا واحدا على الأقل (من الجهاز أو من الاسكانر).")
        for f in files:
            try:
                DocumentService.validate_uploaded_file(f)
            except ValidationError as e:
                errors.append("%s: %s" % (f.name, "; ".join(e.messages)))
        if not errors:
            unit = getattr(request.user, "current_unit", None)
            doc = ArchivedDocument.objects.create(
                title=pf["title"], classification=pf["classification"], doc_date=d, secrecy=pf["secrecy"],
                created_by=request.user, org_unit=unit)
            chosen = set(User.objects.filter(is_active=True, pk__in=pf["res_ids"]).values_list("pk", flat=True))
            chosen.add(request.user.id)  # المؤرشف يرى مستنده دائما
            doc.viewers.set(chosen)
            for f in files:
                rel, sha, size, mime = DocumentService.store_file_in_vault(f, VAULT_FOLDER)
                ArchivedFile.objects.create(document=doc, original_filename=Path(f.name).name, stored_relative_path=rel,
                                            mime_type=mime, file_size=size, sha256_hash=sha)
            return redirect("%s?saved=%d" % (reverse("docarchive:browse"), doc.pk))
    ctx = {"pf": pf, "errors": errors, "classifications": ArchivedDocument.CLASSIFICATIONS,
           "secrecy_levels": ArchivedDocument.Secrecy.choices}
    ctx.update(form_context(request.user, users))
    return render(request, "docarchive/new.html", ctx)


@login_required
def browse(request):
    q = request.GET.get("q", "").strip()
    cls = request.GET.get("cls", "")
    dfrom, dto = request.GET.get("from", ""), request.GET.get("to", "")
    unit = request.GET.get("unit", "")
    # البحث لا يُظهر سرى للغاية أبدا؛ وبدون بحث تظهر كل مستنداتك المسموحة.
    qs = searchable_documents(request.user) if q else visible_documents(request.user)
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(created_by__first_name__icontains=q) | Q(created_by__last_name__icontains=q)
                       | Q(created_by__username__icontains=q))
    if cls:
        qs = qs.filter(classification=cls)
    for val, lookup in ((dfrom, "doc_date__gte"), (dto, "doc_date__lte")):
        try:
            qs = qs.filter(**{lookup: date.fromisoformat(val)})
        except ValueError:
            pass
    if unit.isdigit():
        qs = qs.filter(org_unit_id=int(unit))
    qs = qs.select_related("created_by", "org_unit").prefetch_related("files")
    docs = list(qs[:300])
    from organization.models import OrgUnit
    unit_ids = set(visible_documents(request.user).values_list("org_unit_id", flat=True)) - {None}
    ctx = {"docs": docs, "q": q, "cls": cls, "dfrom": dfrom, "dto": dto, "unit": unit,
           "classifications": ArchivedDocument.CLASSIFICATIONS, "units": OrgUnit.objects.filter(id__in=unit_ids).order_by("name"),
           "saved": request.GET.get("saved", "")}
    return render(request, "docarchive/browse.html", ctx)


def _file_for(request, pk):
    f = get_object_or_404(ArchivedFile.objects.select_related("document"), pk=pk)
    if not visible_documents(request.user).filter(pk=f.document_id).exists():
        raise Http404()
    return f


@login_required
def serve_file(request, pk):
    f = _file_for(request, pk)
    root = Path(settings.SECURE_STORAGE_ROOT).resolve()
    path = (root / f.stored_relative_path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise Http404()
    if f.document.secrecy in SECRET_LEVELS:
        act = request.GET.get("a", "open")
        AccessLog.objects.create(document=f.document, user=request.user, action=act if act in ("open", "print", "view") else "open")
    ctype = f.mime_type or mimetypes.guess_type(f.original_filename)[0] or "application/octet-stream"
    resp = FileResponse(open(path, "rb"), content_type=ctype)
    resp["Content-Disposition"] = "inline; filename*=UTF-8''%s" % __import__("urllib.parse", fromlist=["quote"]).quote(f.original_filename)
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Cache-Control"] = "private, no-store"
    return resp


@login_required
def print_page(request, pk):
    doc = get_object_or_404(visible_documents(request.user), pk=pk)
    f = doc.files.first()
    if f is None:
        raise Http404()
    return render(request, "docarchive/print.html", {"doc": doc, "f": f})


@login_required
def access_log(request, pk):
    """سجل الفتح والطباعة للمستند السرى: للمؤرشف فقط."""
    doc = get_object_or_404(ArchivedDocument, pk=pk, created_by=request.user)
    rows = doc.access_logs.select_related("user").all()[:500]
    return render(request, "docarchive/log.html", {"doc": doc, "rows": rows})
