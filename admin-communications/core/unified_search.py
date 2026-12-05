"""شاشة بحث موحّدة: صندوق واحد ونطاقات (الكل / الموضوعات / المستندات / القرارات / الموظفون).

كل نطاق يحتفظ بنفس منطق البحث والصلاحيات الذي كان في الشاشات القديمة:
- الموضوعات والمستندات: نفس مرشحات البحث المتقدم والبحث في الأرشيف، ونفس تصفية الصلاحية والسرية.
- القرارات والموظفون: نفس بحث الأرشيف القديم، والدخول مطلوب.
"""
import csv
import io
from urllib.parse import urlencode

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils.dateparse import parse_date

from accounts.services import PermissionService
from core.pagination import page_size
from docmanag.models import OrderDetails, OrdersPost, QararKinds, VSearch
from documents.models import Document
from organization.models import OrgUnit, Sector
from subjects.models import Subject
from subjects.services import SubjectService

from .models import ConfidentialityLevel, DocumentType, TransactionType
from .views import _filter_visible_documents

SCOPES = (
    ("all", "الكل"),
    ("subjects", "الموضوعات"),
    ("documents", "المستندات"),
    ("decisions", "القرارات"),
    ("employees", "الموظفون"),
)
SCOPE_KEYS = {k for k, _ in SCOPES}
FILTER_KEYS = (
    "status", "transaction_type", "org_unit", "sector", "confidentiality", "doc_type", "source",
    "date_from", "date_to", "order_code", "order_year", "kind", "emp",
    "efect_tarkea", "efect_tqarer", "efect_alwat", "eskat_moda", "order_kind", "order_day", "date_range",
)
FLAG_KEYS = ("efect_tarkea", "efect_tqarer", "efect_alwat", "eskat_moda")
SUBJECT_ONLY = ("status", "transaction_type", "org_unit")
EXPORT_CAP = 5000
ALL_PREVIEW = 5


def _date(value):
    try:
        return parse_date(value) if value else None
    except ValueError:
        return None


def _digits(value):
    return bool(value) and str(value).isdigit()


def _subjects(p, user):
    qs = Subject.objects.select_related(
        "transaction_type", "sector", "org_unit", "confidentiality", "priority", "current_owner"
    ).prefetch_related("referrals__recipients", "memos", "decisions")
    q = p["q"]
    if q:
        qs = qs.filter(
            Q(internal_number__icontains=q) | Q(incoming_number__icontains=q)
            | Q(outgoing_paper_number__icontains=q) | Q(outgoing_auto_number__icontains=q)
            | Q(title__icontains=q) | Q(description__icontains=q) | Q(keywords__icontains=q)
            | Q(applicant_name__icontains=q) | Q(external_source__icontains=q)
            | Q(documents__internal_number__icontains=q) | Q(documents__external_in_out_number__icontains=q)
            | Q(documents__title__icontains=q) | Q(documents__summary__icontains=q)
        ).distinct()
    if _digits(p["transaction_type"]):
        qs = qs.filter(transaction_type_id=int(p["transaction_type"]))
    if _digits(p["doc_type"]):
        qs = qs.filter(documents__doc_type_id=int(p["doc_type"])).distinct()
    if p["source"]:
        s = p["source"]
        qs = qs.filter(
            Q(external_source__icontains=s) | Q(applicant_name__icontains=s)
            | Q(documents__sender_entity__icontains=s) | Q(documents__receiver_entity__icontains=s)
        ).distinct()
    if _digits(p["sector"]):
        qs = qs.filter(sector_id=int(p["sector"]))
    if _digits(p["org_unit"]):
        qs = qs.filter(org_unit_id=int(p["org_unit"]))
    if p["status"]:
        qs = qs.filter(status=p["status"])
    if _digits(p["confidentiality"]):
        qs = qs.filter(confidentiality_id=int(p["confidentiality"]))
    d1, d2 = _date(p["date_from"]), _date(p["date_to"])
    if d1:
        qs = qs.filter(created_at__date__gte=d1)
    if d2:
        qs = qs.filter(created_at__date__lte=d2)
    return PermissionService.filter_visible_subjects(qs, user)


def _documents(p, user):
    qs = Document.objects.select_related(
        "doc_type", "confidentiality", "created_by__employee__current_unit__sector"
    ).prefetch_related("subjects", "versions__attachments")
    q = p["q"]
    if q:
        qs = qs.filter(
            Q(title__icontains=q) | Q(summary__icontains=q) | Q(internal_number__icontains=q)
            | Q(external_in_out_number__icontains=q) | Q(sender_entity__icontains=q) | Q(receiver_entity__icontains=q)
        )
    d1, d2 = _date(p["date_from"]), _date(p["date_to"])
    if d1:
        qs = qs.filter(Q(document_date__gte=d1) | Q(document_date__isnull=True, created_at__date__gte=d1))
    if d2:
        qs = qs.filter(Q(document_date__lte=d2) | Q(document_date__isnull=True, created_at__date__lte=d2))
    if p["source"]:
        s = p["source"]
        qs = qs.filter(
            Q(sender_entity__icontains=s) | Q(receiver_entity__icontains=s)
            | Q(subjects__external_source__icontains=s) | Q(subjects__applicant_name__icontains=s)
        )
    if _digits(p["doc_type"]):
        qs = qs.filter(doc_type_id=int(p["doc_type"]))
    if _digits(p["confidentiality"]):
        qs = qs.filter(confidentiality_id=int(p["confidentiality"]))
    if _digits(p["sector"]):
        sid = int(p["sector"])
        qs = qs.filter(Q(subjects__sector_id=sid) | Q(created_by__employee__current_unit__sector_id=sid))
    has = any([q, p["date_from"], p["date_to"], p["source"], p["doc_type"], p["confidentiality"], p["sector"]])
    qs = qs.distinct().order_by("-created_at")
    # سقف المطابقات في الذاكرة كما في البحث القديم (يمنع تجميد الخادم في الأرشيفات الضخمة)
    qs = qs[:300] if has else qs[:25]
    return _filter_visible_documents(qs, user)


def _decisions(p, user=None):
    qs = OrdersPost.objects.select_related("id_help").order_by("-order_date", "-id")
    from docmanag.secret import visible_orders
    qs = visible_orders(qs, user)
    q = p["q"]
    if q:
        cond = (
            Q(id_help__help_name__icontains=q) | Q(order_note_1__icontains=q)
            | Q(pk__in=OrderDetails.objects.filter(emp_name__icontains=q).values("id"))
        )
        if _digits(q):
            cond |= Q(order_code__icontains=q) | Q(pk__in=OrderDetails.objects.filter(emptid=int(q)).values("id"))
        qs = qs.filter(cond)
    if p["order_code"]:
        qs = qs.filter(order_code__icontains=p["order_code"])
    if _digits(p["order_year"]):
        qs = qs.filter(order_date__year=int(p["order_year"]))
    if p["kind"]:
        qs = qs.filter(id_help__help_name__icontains=p["kind"])
    kid = p.get("kind_id", "")
    if _digits(kid):
        qs = qs.filter(id_help__isnull=True) if int(kid) == 0 else qs.filter(id_help_id=int(kid))
    if p["emp"]:
        e = p["emp"]
        cond = Q(emp_name__icontains=e)
        if _digits(e):
            cond |= Q(emptid=int(e))
        qs = qs.filter(pk__in=OrderDetails.objects.filter(cond).values("id"))
    d1, d2 = _date(p["date_from"]), _date(p["date_to"])
    if d1:
        qs = qs.filter(order_date__gte=d1)
    if d2:
        qs = qs.filter(order_date__lte=d2)
    for k in FLAG_KEYS:
        if p[k] in ("1", "0"):
            qs = qs.filter(**{k: p[k] == "1"})
    if _digits(p["order_kind"]):
        qs = qs.filter(order_kind_id=int(p["order_kind"]))
    d = _date(p["order_day"])
    if d:
        qs = qs.filter(order_date__date=d)
    r = p["date_range"]
    if r in ("today", "yesterday", "week", "month", "year"):
        from datetime import timedelta
        from django.utils import timezone
        now = timezone.now()
        if r == "today":
            qs = qs.filter(order_date__date=now.date())
        elif r == "yesterday":
            qs = qs.filter(order_date__date=(now - timedelta(days=1)).date())
        elif r == "week":
            qs = qs.filter(order_date__gte=now - timedelta(days=7), order_date__lt=now + timedelta(days=1))
        elif r == "month":
            qs = qs.filter(order_date__year=now.year, order_date__month=now.month)
        else:
            qs = qs.filter(order_date__year=now.year)
    return qs


def _employees(p):
    """نفس مصدر نقطة api للموظفين (كل القطاعات)."""
    from api.views import employee_queryset
    if not p["q"]:
        return VSearch.objects.none()
    return employee_queryset(p["q"], None)


def _params(request):
    g = request.GET
    p = {k: g.get(k, "").strip() for k in ("q",) + FILTER_KEYS}
    scope = g.get("scope", "").strip()
    if scope not in SCOPE_KEYS:
        # روابط /search/ القديمة بمرشحات الموضوعات فقط تبقى على الموضوعات
        scope = "subjects" if any(p[k] for k in SUBJECT_ONLY) else "all"
    p["scope"] = scope
    # تصنيف قرارات الموظف حسب النوع: معرف النوع نفسه (0 = بدون نوع)
    p["kind_id"] = g.get("kind_id", "").strip()
    return p


def _chips_url(p, scope):
    d = {"scope": scope}
    if p["q"]:
        d["q"] = p["q"]
    return "?" + urlencode(d)


def _cap(qs_or_list, n):
    return list(qs_or_list[:n])


def _stage(items):
    for it in items:
        it.current_stage_label = SubjectService.get_current_stage_label(it)
    return items


def _export_rows(scope, p, user):
    if scope == "subjects":
        rows = [(s.internal_number, s.title, s.transaction_type.name if s.transaction_type else "",
                 s.get_status_display(), s.confidentiality.name if s.confidentiality else "",
                 s.created_at.strftime("%Y-%m-%d")) for s in _cap(_subjects(p, user), EXPORT_CAP)]
        return ["الرقم", "العنوان", "النوع", "الحالة", "السرية", "التاريخ"], rows
    if scope == "documents":
        rows = [(d.internal_number, d.title, d.doc_type.name if d.doc_type else "",
                 d.document_date.strftime("%Y-%m-%d") if d.document_date else "",
                 d.confidentiality.name if d.confidentiality else "") for d in _documents(p, user)]
        return ["الرقم", "العنوان", "النوع", "التاريخ", "السرية"], rows
    if scope == "decisions":
        rows = []
        for o in _cap(_decisions(p, user), EXPORT_CAP):
            people = "، ".join(
                (x.emp_name or str(x.emptid or "")).strip() for x in OrderDetails.objects.filter(id=o.id)
            )
            rows.append((o.id_help.help_name if o.id_help else "", o.order_code,
                         o.order_date.strftime("%Y-%m-%d") if o.order_date else "",
                         o.do_order_from_date.strftime("%Y-%m-%d") if o.do_order_from_date else "",
                         people, o.order_note_1 or "", o.classification_label))
        return ["النوع", "الكود", "تاريخ القرار", "ساري من", "المنفذ عليهم", "ملاحظات", "تصنيف القرار"], rows
    rows = [(e.empname, e.id, e.jobname or "", e.mgal or "", e.drga or "") for e in _cap(_employees(p), EXPORT_CAP)]
    return ["الاسم", "رقم العامل", "الوظيفة", "المجال", "الدرجة"], rows


def _export(request, p):
    scope = p["scope"]
    if scope == "all":
        scope = "subjects"
    head, rows = _export_rows(scope, p, request.user)
    fmt = request.GET.get("export")
    if fmt == "xlsx":
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.sheet_view.rightToLeft = True
        ws.append(head)
        for r in rows:
            ws.append(["" if v is None else v for v in r])
        buf = io.BytesIO()
        wb.save(buf)
        resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        resp["Content-Disposition"] = 'attachment; filename="search-%s.xlsx"' % scope
        return resp
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(head)
    w.writerows(rows)
    resp = HttpResponse("\ufeff" + buf.getvalue(), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="search-%s.csv"' % scope
    return resp


@login_required
def unified_search(request):
    p = _params(request)
    # داخل الأرشيف (/archive/search/): بحث القرارات والموظفين فقط، وبقائمة وتصميم الأرشيف
    arch = request.path.startswith("/archive/")
    arch_mode = ""
    emp_decisions = None
    if arch:
        # صفحتان منفصلتان تماماً: بحث القرارات فقط، أو الموظفون ثم قراراتهم فقط
        arch_mode = "employees" if p["scope"] == "employees" else "decisions"
        p["scope"] = arch_mode
        if arch_mode == "employees" and p["emp"]:
            p["scope"] = "decisions"   # عرض قرارات الموظف المختار
            from docmanag.models import VSearch
            emp_decisions = (VSearch.objects.filter(id=int(p["emp"])).values_list("empname", flat=True).first()
                             if _digits(p["emp"]) else p["emp"]) or p["emp"]
    emp_auto = False
    emp_q = p["q"]
    if arch and arch_mode == "employees" and not p["emp"] and p["q"]:
        # موظف واحد مطابق: نعرض قراراته مباشرة بلا نقرة إضافية؛ أكثر من واحد: قائمة الموظفين أولاً
        found = list(_employees(p)[:2])
        if len(found) == 1:
            emp_auto = True
            p["emp"] = str(found[0].id)
            p["q"] = ""
            p["scope"] = "decisions"
            emp_decisions = found[0].empname or p["emp"]
    scope = p["scope"]
    if request.GET.get("export") in ("csv", "xlsx"):
        return _export(request, p)

    ctx = {"p": p, "scope": scope, "scopes": [x for x in SCOPES if x[0] in ("decisions", "employees")] if arch else SCOPES, "has_q": bool(p["q"]),
           "filters": request.GET, "counts": {}, "all_preview": ALL_PREVIEW}
    if arch:
        ctx["base_tpl"] = "archive/layouts/base.html"  # نفس قوالب وتنسيق الأرشيف (قوائم الأعلى)
        ctx["arch_mode"] = arch_mode
        ctx["emp_decisions"] = emp_decisions
        ctx["emp_auto"] = emp_auto
        ctx["emp_q"] = emp_q
        ctx["scopes"] = []   # بلا تبويبات: كل صفحة لغرضها
    ctx["chip_urls"] = {k: _chips_url(p, k) for k, _ in SCOPES}
    ctx["is_archive_admin"] = bool(request.user.is_staff or request.user.is_superuser
                                   or getattr(request.user, "is_system_admin", False))
    adv_keys = [k for k in FILTER_KEYS if p[k]]
    ctx["adv_open"] = bool(adv_keys) or (arch_mode == "decisions" and not p["q"])
    ctx["adv_count"] = len(adv_keys)
    ctx["export_qs"] = urlencode({k: v for k, v in p.items() if v})

    paginated = None
    if scope == "all":
        if p["q"]:
            subj = _subjects(p, request.user)
            docs = _documents(p, request.user)
            dec = _decisions(p, request.user)
            emp = _employees(p)
            ctx["counts"] = {"subjects": subj.count(), "documents": len(docs),
                             "decisions": dec.count(), "employees": emp.count()}
            ctx["subj_rows"] = _stage(_cap(subj, ALL_PREVIEW))
            ctx["doc_rows"] = docs[:ALL_PREVIEW]
            ctx["dec_rows"] = _cap(dec, ALL_PREVIEW)
            ctx["emp_rows"] = _cap(emp, ALL_PREVIEW)
    else:
        if scope == "subjects":
            qs = _subjects(p, request.user)
        elif scope == "documents":
            qs = _documents(p, request.user)
        elif scope == "decisions":
            # لا نحمّل القرارات قبل البحث: بدون كلمة أو مرشح تظهر رسالة إرشاد فقط (الصفحة خفيفة)
            ctx["need_query"] = not p["q"] and not adv_keys
            qs = OrdersPost.objects.none() if ctx["need_query"] else _decisions(p, request.user)
        else:
            qs = _employees(p)
        paginated = Paginator(qs, page_size(request))
        page_obj = paginated.get_page(request.GET.get("page", 1))
        # الموظفون: الصفوف تُجلب من api في المتصفح، والخادم يحسب العدد والترقيم فقط
        rows = [] if scope == "employees" else list(page_obj.object_list)
        if scope == "subjects":
            _stage(rows)
        if scope == "decisions" and rows:
            # نفس صلاحيات سجل القرارات: الإداري يعدّل ويحذف الكل، والمنشئ قراراته فقط
            from docmanag.views import _is_archive_admin, _can_edit_order, can_create_decision
            _edit_all = _is_archive_admin(request.user) or _can_edit_order(request.user, OrdersPost(created_by_id=-1))
            ctx["can_edit_all"] = _edit_all
            ctx["my_order_ids"] = set() if _edit_all or not can_create_decision(request.user) else {
                r.id for r in rows if r.created_by_id == request.user.id}
        ctx.update({"rows": rows, "page_obj": page_obj, "paginator": paginated, "total_count": paginated.count})
        ctx["counts"] = {scope: paginated.count}
        if scope == "decisions" and emp_decisions:
            # عدد قرارات هذا الموظف لكل نوع قرار (من قاعدة البيانات، بلا قائمة ثابتة)
            from django.db.models import Count
            pk = dict(p)
            pk["kind"] = ""
            pk["kind_id"] = ""
            base = {k: v for k, v in p.items() if v and k not in ("kind_id", "page")}
            base["scope"] = "employees"   # يبقى على صفحة الموظفين حتى تظل شرائح الأنواع ظاهرة
            chips, total = [], 0
            for r in (_decisions(pk, request.user)
                      .values("id_help_id", "id_help__help_name")
                      .annotate(n=Count("id"))
                      .order_by("-n", "id_help__help_name")):
                total += r["n"]
                d2 = dict(base)
                d2["kind_id"] = r["id_help_id"] or 0
                chips.append({"name": r["id_help__help_name"] or "بدون نوع", "n": r["n"],
                              "sel": str(r["id_help_id"] or 0), "qs": urlencode(d2)})
            ctx["kind_chips"] = chips
            ctx["kind_total"] = total
            ctx["kind_all_qs"] = urlencode(base)

    if scope == "employees":
        from types import SimpleNamespace
        ctx["emp_tpl"] = SimpleNamespace(id="__ID__", empname="__NAME__", jobname="__JOB__", mgal="__MGAL__", drga="__GRADE__")
        ctx["emp_start"] = (page_obj.number - 1) * page_obj.paginator.per_page
        ctx["emp_limit"] = page_obj.paginator.per_page if p["q"] else 0
    ctx["transaction_types"] = TransactionType.objects.all()
    ctx["doc_types"] = DocumentType.objects.filter(is_active=True)
    ctx["sectors"] = Sector.objects.all()
    ctx["org_units"] = OrgUnit.objects.all()
    ctx["confidentialities"] = ConfidentialityLevel.objects.all()
    ctx["status_choices"] = Subject.Status.choices
    ctx["decision_kinds"] = QararKinds.objects.all()
    from docmanag.models import Orderkind
    ctx["order_kinds"] = Orderkind.objects.all()
    ctx["date_ranges"] = (("today", "اليوم"), ("yesterday", "أمس"), ("week", "آخر 7 أيام"), ("month", "هذا الشهر"), ("year", "هذه السنة"))
    return render(request, "core/unified_search.html", ctx)


def _redirect(scope):
    def view(request):
        params = request.GET.copy()
        params["scope"] = scope
        return redirect("/archive/search/?" + params.urlencode())
    return login_required(view)


old_lookups_search = _redirect("employees")
old_orders_page = _redirect("decisions")
old_archive_search = _redirect("decisions")


@login_required
def old_empfilter(request):
    """/archive/empfilter -> unified search, decisions scope, employee filter."""
    g = request.GET
    emp = (g.get("emptid") or g.get("emp_name") or "").strip()
    params = {"scope": "employees"}
    if emp:
        params["q"] = emp
    return redirect("/archive/search/?" + urlencode(params))


@login_required
def old_datafilter(request):
    """/archive/datafilter -> unified search, decisions scope, same filters."""
    g = request.GET
    params = {"scope": "decisions"}
    def put(dst, src):
        v = (g.get(src) or "").strip()
        if v:
            params[dst] = v
    put("order_code", "order_code"); put("order_year", "year")
    put("order_kind", "order_kind"); put("date_from", "start_date"); put("date_to", "end_date")
    put("order_day", "reserved_date"); put("date_range", "date_range")
    for k in FLAG_KEYS:
        v = (g.get(k) or "").strip().lower()
        if v in ("2", "true", "on", "1"):
            params[k] = "1"
        elif v in ("3", "false", "0"):
            params[k] = "0"
    return redirect("/archive/search/?" + urlencode(params))
