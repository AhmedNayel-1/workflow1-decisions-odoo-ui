# -*- encoding: utf-8 -*-
"""مزامنة جداول «العرض» (كانت views في قاعدة SQL Server القديمة) مع الجداول الأساسية.

في النشر القديم هذه الجداول views تتحدث تلقائيا. في النشر الموحد على SQLite/PostgreSQL هي جداول عادية،
فنحدّثها من emp_reservers / order_details عند التسجيل والتوزيع والاستلام والحذف.
لا تفعل شيئا على SQL Server (حيث هي views حقيقية).
"""
from django.conf import settings
from django.db import connection


def _enabled():
    return settings.DATABASES["default"]["ENGINE"] != "mssql"


def _flag(v):
    return int(bool(v)) if v is not None else 0


def sync_order(order_id):
    """يعيد بناء صفوف قرار واحد في جداول العرض، ويحدّث عدادات المعلق."""
    if not _enabled():
        return
    from django.contrib.auth import get_user_model
    from .models import (Alldataforuser, CountUsersNotReseved, EmpReservers, Empqrarat,
                         NotReseved, OrderDetails, OrdersPost, QararKinds)
    User = get_user_model()
    op = OrdersPost.objects.filter(id=order_id).first()
    if op is None:
        remove_order(order_id)
        return
    kind = QararKinds.objects.filter(id=op.id_help_id).first() if op.id_help_id else None
    help_name = kind.help_name if kind else None
    common = dict(order_code=op.order_code, order_date=op.order_date,
                  do_order_from_date=op.do_order_from_date, order_note_1=op.order_note_1,
                  efect_tarkea=_flag(op.efect_tarkea), efect_tqarer=_flag(op.efect_tqarer),
                  efect_alwat=_flag(op.efect_alwat), eskat_moda=_flag(op.eskat_moda),
                  id_help=op.id_help_id, help_name=help_name)

    # --- الاستلامات (Alldataforuser): المفتاح = reserver_id ---
    recs = list(EmpReservers.objects.filter(id=op.id))
    users = {u.id: u for u in User.objects.filter(id__in=[r.user_re_id for r in recs if r.user_re_id])}
    # عمود id في هذا الجدول = رقم القرار (مثل الـ view القديم) وقد يتكرر لكل مستخدم
    Alldataforuser.objects.filter(id=op.id).delete()
    rows = []
    for r in recs:
        u = users.get(r.user_re_id)
        rows.append(Alldataforuser(**dict(common, id=op.id, user_re_id=r.user_re_id, expr1=0, reserver_name=(r.reserver_name or "")[:50] or None,
                          first_name=((u.first_name if u else "") or (u.username if u else ""))[:30],
                          done=r.done, reserved_date=r.reserved_data)))
    Alldataforuser.objects.bulk_create(rows)

    # --- لم يُستلم بعد (NotReseved) ---
    NotReseved.objects.filter(order_code=op.order_code, order_date=op.order_date).delete()
    if not recs:
        nid = (NotReseved.objects.order_by("-id").values_list("id", flat=True).first() or 0) + 1
        NotReseved.objects.create(id=nid, order_code=op.order_code, emp_resevers=None, order_date=op.order_date,
                                  order_note_1=op.order_note_1, reserver_name=None, user_re_id=None,
                                  done=None, reserved_data=None)

    # --- قرارات الموظفين (Empqrarat) ---
    Empqrarat.objects.filter(order_code=op.order_code, order_date=op.order_date).delete()
    nxt = (Empqrarat.objects.order_by("-id").values_list("id", flat=True).first() or 0)
    rows = []
    for d in OrderDetails.objects.filter(id=op.id).order_by("idorder_details"):
        nxt += 1
        rows.append(Empqrarat(id=nxt, emptid=d.emptid, emp_name=d.emp_name, job_name=d.job_name,
                              num_drga_text=d.num_drga_text, num_mgal_text=d.num_mgal_text,
                              department_text=d.department_text, sector_text=d.sector_text,
                              stuts_text=d.stuts_text, last_drga=op.order_date, **common))
    Empqrarat.objects.bulk_create(rows)
    refresh_counts()


def remove_order(order_id, order_code=None):
    if not _enabled():
        return
    from .models import Alldataforuser, Empqrarat, NotReseved
    if order_code is not None:
        Alldataforuser.objects.filter(order_code=order_code).delete()
        NotReseved.objects.filter(order_code=order_code).delete()
        Empqrarat.objects.filter(order_code=order_code).delete()
    refresh_counts()


def refresh_counts():
    """عدد القرارات المعلقة (غير المنفذة) لكل مستخدم."""
    if not _enabled():
        return
    from django.contrib.auth import get_user_model
    from django.db.models import Count
    from .models import CountUsersNotReseved, EmpReservers
    User = get_user_model()
    CountUsersNotReseved.objects.all().delete()
    pend = (EmpReservers.objects.filter(done__isnull=True, user_re__isnull=False)
            .values("user_re").annotate(c=Count("reserver_id")))
    users = {u.id: u for u in User.objects.filter(id__in=[p["user_re"] for p in pend])}
    CountUsersNotReseved.objects.bulk_create([
        CountUsersNotReseved(id=i, cou=p["c"], first_name=(users[p["user_re"]].first_name or users[p["user_re"]].username or "")[:30])
        for i, p in enumerate(pend, start=1)])


def scope_users(user):
    """كل مستخدمي وحدة هذا المستخدم ووحداتها الفرعية (حسب دوره أو سجل موظفه)."""
    from django.contrib.auth import get_user_model
    from docmanag.distribution import _acting_unit_ids, _unit_and_descendants, _users_of_units
    User = get_user_model()
    ids = _users_of_units(_unit_and_descendants(_acting_unit_ids(user)))
    if not ids:
        return User.objects.none()
    return User.objects.filter(id__in=ids, is_active=True).order_by("id")


def settlements_users():
    """مستخدمو قسم التسويات (الهيكل التنظيمي الموحد): من لهم موظف في الوحدة وما تحتها."""
    from django.contrib.auth import get_user_model
    from organization.models import OrgUnit
    User = get_user_model()
    unit = OrgUnit.objects.filter(code="UNIT_SETTLEMENTS").first()
    if unit is None:
        return User.objects.none()
    ids = {unit.id}
    frontier = [unit.id]
    while frontier:
        kids = list(OrgUnit.objects.filter(parent_id__in=frontier).values_list("id", flat=True))
        kids = [k for k in kids if k not in ids]
        ids.update(kids)
        frontier = kids
    return User.objects.filter(employee__current_unit_id__in=ids, is_active=True).order_by("id")
