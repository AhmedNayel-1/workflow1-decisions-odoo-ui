from datetime import date, datetime
import json

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth import get_user_model
User = get_user_model()
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_GET
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_protect

from docmanag.models import EmpReservers, OrderDetails, OrdersPost, VSearch


def _value(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _order_data(order):
    order_kind = getattr(order, "order_kind", None) or getattr(order, "id_help", None)
    return {
        "id": order.id,
        "order_code": order.order_code,
        "order_date": _value(order.order_date),
        "from_date": _value(order.do_order_from_date),
        "order_kind": getattr(order_kind, "help_name", None)
        or getattr(order_kind, "OrderkindName", None),
        "order_note_1": order.order_note_1,
        "order_note_2": order.order_note_2,
    }


def _detail_data(detail):
    return {
        "id": detail.idorder_details,
        "order_id": detail.id_id,
        "employee_id": detail.emptid,
        "employee_name": detail.emp_name,
        "job_name": detail.job_name,
        "grade": detail.num_drga_text,
        "grade_id": detail.num_drga,
        "department": detail.department_text,
        "department_id": detail.department,
        "sector": detail.sector_text,
        "note": detail.note,
        "start_date": _value(detail.date_start),
        "end_date": _value(detail.date_end),
        "received": bool(detail.audit_1),
        "executed": bool(detail.audit_2),
        "responsible_user_id": detail.responsible_user_id,
    }


@require_GET
def health(request):
    return JsonResponse({"success": True, "service": "api", "read_only": True})


@require_POST
@csrf_protect
def login_api(request):
    try:
        data = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"success": False, "error": "Invalid JSON"}, status=400)

    username = data.get("username", "").strip()
    password = data.get("password", "")
    user = authenticate(request, username=username, password=password)
    if user is None:
        return JsonResponse(
            {"success": False, "error": "Invalid credentials"}, status=401
        )
    login(request, user)
    return JsonResponse({
        "success": True,
        "user": {
            "id": user.id,
            "username": user.username,
            "name": user.get_full_name() or user.username,
            "is_staff": user.is_staff,
            "is_superuser": user.is_superuser,
        },
    })


@require_POST
@login_required
def logout_api(request):
    logout(request)
    return JsonResponse({"success": True})


@require_GET
def current_user(request):
    if not request.user.is_authenticated:
        return JsonResponse({"success": False, "authenticated": False}, status=401)
    return JsonResponse({
        "success": True,
        "authenticated": True,
        "user": {
            "id": request.user.id,
            "username": request.user.username,
            "name": request.user.get_full_name() or request.user.username,
            "is_staff": request.user.is_staff,
            "is_superuser": request.user.is_superuser,
        },
    })


def _is_secretariat(request):
    return request.user.is_staff or request.user.is_superuser


def _request_data(request):
    if request.content_type.startswith("multipart/"):
        data = request.POST.dict()
        for key in ("employee_ids", "assignee_user_ids", "effects"):
            if key in request.POST:
                try:
                    data[key] = json.loads(request.POST[key])
                except json.JSONDecodeError:
                    data[key] = request.POST.getlist(key)
        return data
    try:
        return json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return None


def _as_id_list(value):
    if value is None:
        return []
    if not isinstance(value, list):
        value = [value]
    try:
        return [int(item) for item in value]
    except (TypeError, ValueError):
        return None


@login_required
@require_POST
@csrf_protect
def create_decision(request):
    if not _is_secretariat(request):
        return JsonResponse({"success": False, "error": "Permission denied"}, status=403)

    data = _request_data(request)
    if data is None:
        return JsonResponse({"success": False, "error": "Invalid JSON"}, status=400)

    employee_ids = _as_id_list(data.get("employee_ids"))
    assignee_ids = _as_id_list(data.get("assignee_user_ids", []))
    if not employee_ids:
        return JsonResponse({"success": False, "error": "employee_ids is required"}, status=400)
    if assignee_ids is None or employee_ids is None:
        return JsonResponse({"success": False, "error": "IDs must be numeric lists"}, status=400)

    order_date = parse_date(str(data.get("order_date", "")))
    from_date = parse_date(str(data.get("do_order_from_date", "")))
    if not order_date or not from_date:
        return JsonResponse({
            "success": False,
            "error": "order_date and do_order_from_date are required as YYYY-MM-DD",
        }, status=400)

    try:
        order_code = int(data.get("order_code")) if data.get("order_code") not in (None, "") else None
        kind_id = int(data.get("kind_id")) if data.get("kind_id") not in (None, "") else None
        sector = int(data.get("sector")) if data.get("sector") not in (None, "") else None
    except (TypeError, ValueError):
        return JsonResponse({"success": False, "error": "order_code, kind_id and sector must be numeric"}, status=400)

    employees = list(VSearch.objects.filter(id__in=employee_ids))
    missing_employees = sorted(set(employee_ids) - {employee.id for employee in employees})
    if missing_employees:
        return JsonResponse({"success": False, "error": "Unknown employees", "ids": missing_employees}, status=400)

    users = list(User.objects.filter(id__in=assignee_ids))
    missing_users = sorted(set(assignee_ids) - {user.id for user in users})
    if missing_users:
        return JsonResponse({"success": False, "error": "Unknown assignees", "ids": missing_users}, status=400)

    effects = data.get("effects", {}) or {}
    if isinstance(effects, list):
        effects = {name: True for name in effects}
    effect_fields = {
        "efect_tarkea", "efect_tqarer", "efect_alwat", "eskat_moda", "efect_1", "efect_2", "efect_3"
    }
    effects = {field: bool(effects.get(field)) for field in effect_fields}

    try:
        with transaction.atomic():
            order = OrdersPost.objects.create(
                order_code=order_code,
                order_date=order_date,
                do_order_from_date=from_date,
                order_note_1=data.get("order_note_1", ""),
                order_note_2=data.get("order_note_2", ""),
                id_help_id=kind_id,
                sector=sector,
                reserved_date=timezone.now(),
                created_by_id=request.user.id,
                **effects,
            )
            from docmanag.auditlog import audit_decision, order_snapshot
            audit_decision(request.user, 'DECISION_CREATE', order.id, after=order_snapshot(order))

            for employee in employees:
                OrderDetails.objects.create(
                    id=order,
                    emptid=employee.id,
                    emp_name=employee.empname,
                    code_order=order_code,
                    job_name=employee.jobname,
                    num_drga=employee.num_drga,
                    num_drga_text=employee.drga,
                    num_mgal=employee.num_mgal,
                    num_mgal_text=employee.mgal,
                    department=employee.deparments_code,
                    department_text=employee.departments,
                    sector=employee.sector,
                    date1=employee.date1,
                    last_drga=employee.last_drga,
                )

            for user in users:
                EmpReservers.objects.create(
                    id=order,
                    user_re=user,
                    reserver_name=user.first_name or user.username,
                    reserved_data=timezone.now(),
                )

            for uploaded_file in request.FILES.getlist("files") + request.FILES.getlist("uploadfoles"):
                from docmanag.models import uploadfile
                uploadfile.objects.create(order=order, files=uploaded_file)
    except Exception as error:
        return JsonResponse({"success": False, "error": str(error)}, status=400)

    return JsonResponse({
        "success": True,
        "message": "Decision created",
        "data": {"id": order.id, "order_code": order.order_code},
    }, status=201)


@login_required
@require_GET
def dashboard(request):
    return JsonResponse({
        "success": True,
        "data": {
            "total_decisions": OrdersPost.objects.count(),
            "total_details": OrderDetails.objects.count(),
            "received_details": OrderDetails.objects.filter(audit_1=1).count(),
            "executed_details": OrderDetails.objects.filter(audit_2=1).count(),
            "my_assignments": OrderDetails.objects.filter(
                responsible_user=request.user
            ).count(),
        },
    })


@login_required
@require_GET
def decisions(request):
    from docmanag.secret import visible_orders
    queryset = OrderDetails.objects.select_related("id").filter(id__in=visible_orders(OrdersPost.objects.all(), request.user).values("id")).order_by("-date_order")
    query = request.GET.get("q", "").strip()
    if query:
        queryset = queryset.filter(
            Q(emp_name__icontains=query)
            | Q(code_order__icontains=query)
            | Q(department_text__icontains=query)
            | Q(job_name__icontains=query)
        )
    if request.GET.get("received") in {"0", "1"}:
        queryset = queryset.filter(audit_1=int(request.GET["received"]))
    if request.GET.get("executed") in {"0", "1"}:
        queryset = queryset.filter(audit_2=int(request.GET["executed"]))

    limit = min(max(int(request.GET.get("limit", 50)), 1), 100)
    offset = max(int(request.GET.get("offset", 0)), 0)
    rows = list(queryset[offset:offset + limit])
    return JsonResponse({
        "success": True,
        "count": queryset.count(),
        "offset": offset,
        "limit": limit,
        "results": [_detail_data(row) for row in rows],
    })


@login_required
@require_GET
def my_decisions(request):
    queryset = OrderDetails.objects.filter(
        responsible_user=request.user
    ).order_by("-date_order")
    status = request.GET.get("status")
    if status == "pending":
        queryset = queryset.filter(audit_1=0)
    elif status == "received":
        queryset = queryset.filter(audit_1=1)
    return JsonResponse({
        "success": True,
        "count": queryset.count(),
        "results": [_detail_data(row) for row in queryset[:100]],
    })


@login_required
@require_GET
def decision_detail(request, detail_id):
    detail = get_object_or_404(OrderDetails, idorder_details=detail_id)
    from docmanag.secret import can_view_order
    if not can_view_order(request.user, detail.id):
        raise Http404
    return JsonResponse({
        "success": True,
        "data": {
            "order": _order_data(detail.id),
            "detail": _detail_data(detail),
            "assignees": [
                {
                    "id": item.reserver_id,
                    "name": item.reserver_name,
                    "user_id": item.user_re_id,
                    "received": bool(item.done),
                    "received_at": _value(item.reserved_data),
                }
                for item in EmpReservers.objects.filter(id=detail.id_id)
            ],
        },
    })


_AR_CLASSES = {"أ": "أإآاٱ", "إ": "أإآاٱ", "آ": "أإآاٱ", "ا": "أإآاٱ", "ٱ": "أإآاٱ",
               "ى": "ىي", "ي": "ىي", "ة": "ةه", "ه": "ةه"}


def _word_regex(word):
    """كلمة بحث تتجاهل الفروق بين الهمزات والياء/الألف المقصورة والتاء المربوطة/الهاء."""
    import re
    out = []
    for ch in word:
        cls = _AR_CLASSES.get(ch)
        out.append("[%s]" % cls if cls else re.escape(ch))
    return "".join(out)


def employee_queryset(query="", sectors=None):
    """مصدر واحد لبحث الموظفين (v_search): كلمات الاسم (تتجاهل فروق الهمزات) أو جزء من الرقم، مرتبة بالاسم.
    تستعمله نقطة api وشاشة البحث الموحدة (العدّاد والتصدير)."""
    qs = VSearch.objects.all()
    if sectors:
        qs = qs.filter(sector__in=sectors)
    for word in (query or "").split()[:6]:
        qs = qs.filter(Q(empname__iregex=_word_regex(word)) | Q(id__icontains=word))
    return qs.order_by("empname", "id")


@login_required
@require_GET
def employee_search(request):
    """بحث الموظفين. المعاملات: q (كلمات)، sector (مثل 1,2)، limit (حتى 100)، offset،
    all=1 للسماح بالقائمة بدون كلمة بحث (للتصفح)."""
    query = request.GET.get("q", "").strip()
    browse = request.GET.get("all") == "1"
    if not query and not browse:
        return JsonResponse({"success": True, "results": []})
    try:
        limit = min(max(int(request.GET.get("limit", 20)), 1), 100)
        offset = max(int(request.GET.get("offset", 0)), 0)
    except ValueError:
        return JsonResponse({"success": False, "error": "limit/offset must be numbers"}, status=400)
    sectors = [int(x) for x in request.GET.get("sector", "").split(",") if x.strip().isdigit()]
    qs = employee_queryset(query, sectors)
    total = qs.count()
    employees = list(qs[offset:offset + limit])
    return JsonResponse({
        "success": True,
        "total": total,
        "has_more": offset + len(employees) < total,
        "results": [
            {
                "id": employee.id,
                "name": employee.empname,
                "job_name": employee.jobname,
                "grade": employee.drga,
                "department": employee.departments,
                "mgal": employee.mgal,
                "sector": employee.sector,
            }
            for employee in employees
        ],
    })


@login_required
@require_GET
def employee_detail(request, employee_id):
    employee = get_object_or_404(VSearch, id=employee_id)
    details = OrderDetails.objects.filter(emptid=employee_id).order_by("-date_order")
    return JsonResponse({
        "success": True,
        "data": {
            "employee": {
                "id": employee.id,
                "name": employee.empname,
                "job_name": employee.jobname,
                "grade": employee.drga,
                "department": employee.departments,
                "sector": employee.sector,
            },
            "decisions": [_detail_data(row) for row in details[:100]],
        },
    })
