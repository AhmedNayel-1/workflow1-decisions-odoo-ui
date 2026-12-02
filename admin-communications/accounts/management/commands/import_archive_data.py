# -*- encoding: utf-8 -*-
"""استيراد بيانات أرشيف القرارات الحقيقية (قرارات/استلامات/توزيعات) من ملف JSON محلي.

يشغَّل فقط في النشر الحقيقي بعد import_archive_users. الملف خارج المستودع ولا يدخل git.

صيغة الملف (كائن JSON بالمفاتيح التالية، كلها اختيارية):
{
  "qarar_kinds":   [{"id": 1, "help_name": "قرار ترقية", "catogry": 1, "catogry_name": "...", "old_code": 12}, ...],
  "orderkinds":    [{"id": 1, "OrderkindName": "قرار إداري"}, ...],
  "orders":        [{"id": 1, "order_code": 7001, "order_date": "2024-01-15T10:00:00",
                     "do_order_from_date": "...", "order_note_1": "...", "order_note_2": "...",
                     "orderkind_id": 1, "id_help_id": 1, "sector": 1}, ...],
  "order_details": [{"id": 33, "order_id": 1, "emptid": 5001, "emp_name": "...",
                     "job_name": "...", "num_drga": 2, "num_mgal": 1, "department": 10,
                     "sector": 1, "note": "...", "responsible_user_old_id": 5}, ...],
  "emp_reservers": [{"order_id": 1, "reserver_name": "أحمد", "reserver_department": "10",
                     "reserved_data": "2024-01-16T09:00:00", "user_re_old_id": 5, "done": 1}, ...],
  "distribution":  [{"field": "إداري", "level": "عام", "user_old_id": 6}, ...]
}

أرقام المستخدمين القديمة (*_old_id) تُحوَّل للأرقام الجديدة عبر legacy_archive_id
أو عبر ملف المطابقة --mapping الناتج من import_archive_users.
"""
import json

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


def _dt(value):
    if not value:
        return None
    from dateutil.parser import parse
    return parse(value)


class Command(BaseCommand):
    help = "يستورد بيانات الأرشيف الحقيقية من ملف JSON محلي ويعيد ربط المستخدمين."

    def add_arguments(self, parser):
        parser.add_argument("json_path", help="مسار ملف JSON المحلي (خارج المستودع)")
        parser.add_argument("--mapping", default=None, help="ملف مطابقة المستخدمين (قديم -> جديد)")

    def handle(self, *args, **opts):
        from docmanag.models import (
            DistributionTable, EmpReservers, OrderDetails, Orderkind,
            OrdersPost, QararKinds,
        )

        User = get_user_model()
        try:
            data = json.load(open(opts["json_path"], encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise CommandError("تعذر قراءة الملف: %s" % exc)

        user_map = {}
        if opts["mapping"]:
            user_map = json.load(open(opts["mapping"], encoding="utf-8"))

        def new_user(old_id):
            if old_id is None:
                return None
            key = str(old_id)
            if key in user_map:
                return User.objects.filter(id=user_map[key]).first()
            return User.objects.filter(legacy_archive_id=old_id).first()

        kinds = {}
        for r in data.get("qarar_kinds", []):
            obj, _ = QararKinds.objects.get_or_create(
                id=r["id"],
                defaults={"help_name": r.get("help_name", ""), "catogry": r.get("catogry"),
                          "catogry_name": r.get("catogry_name", ""), "old_code": r.get("old_code")})
            kinds[r["id"]] = obj
        okinds = {}
        for r in data.get("orderkinds", []):
            obj, _ = Orderkind.objects.get_or_create(id=r["id"], defaults={"OrderkindName": r.get("OrderkindName", "")})
            okinds[r["id"]] = obj
        orders = {}
        for r in data.get("orders", []):
            obj, _ = OrdersPost.objects.get_or_create(
                id=r["id"],
                defaults={
                    "order_code": r.get("order_code"), "order_date": _dt(r.get("order_date")),
                    "do_order_from_date": _dt(r.get("do_order_from_date")),
                    "order_note_1": r.get("order_note_1", ""), "order_note_2": r.get("order_note_2", ""),
                    "order_kind": okinds.get(r.get("orderkind_id")),
                    "id_help": kinds.get(r.get("id_help_id")), "sector": r.get("sector"),
                })
            orders[r["id"]] = obj
        n_det = 0
        for r in data.get("order_details", []):
            op = orders.get(r.get("order_id"))
            if op is None:
                continue
            OrderDetails.objects.create(
                id=op, code_order=str(op.order_code or ""),
                date_order=op.order_date, emptid=r.get("emptid"),
                emp_name=r.get("emp_name", ""), job_name=r.get("job_name", ""),
                num_drga=r.get("num_drga"), num_mgal=r.get("num_mgal"),
                department=r.get("department"), sector=r.get("sector"),
                note=r.get("note", ""),
                responsible_user=new_user(r.get("responsible_user_old_id")))
            n_det += 1
        n_rec = 0
        for r in data.get("emp_reservers", []):
            op = orders.get(r.get("order_id"))
            if op is None:
                continue
            EmpReservers.objects.create(
                id=op, user_re=new_user(r.get("user_re_old_id")),
                reserver_name=r.get("reserver_name", ""),
                reserver_department=r.get("reserver_department", ""),
                reserved_data=_dt(r.get("reserved_data")), done=r.get("done"))
            n_rec += 1
        n_dist = 0
        for r in data.get("distribution", []):
            u = new_user(r.get("user_old_id"))
            if u is None:
                continue
            DistributionTable.objects.get_or_create(
                field=r.get("field", ""), level=r.get("level", ""), user=u)
            n_dist += 1
        self.stdout.write(
            "تم الاستيراد: أنواع=%d قرارات=%d تفاصيل=%d استلامات=%d توزيعات=%d"
            % (len(kinds), len(orders), n_det, n_rec, n_dist))
