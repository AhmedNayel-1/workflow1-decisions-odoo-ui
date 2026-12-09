# -*- encoding: utf-8 -*-
"""Seed FAKE demo data for the SQLite demo deploy (no real data).

Creates tables for the unmanaged (SQL Server view) models so the demo
pages work on SQLite, then regenerates a large set of clearly fake
employees, decisions, and users on every start. Runs only on SQLite.
"""
import os
import random
import secrets
import string
from datetime import timedelta

from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection
from django.utils import timezone


def _random_password(length: int = 18) -> str:
    """كلمة مرور عشوائية لحسابات الأرشيف التجريبية، تُطبع مرة واحدة عند الزرع فقط."""
    alphabet = string.ascii_letters + string.digits + "!@#$%*+-_=?"
    while True:
        candidate = "".join(secrets.choice(alphabet) for _ in range(length))
        if (
            any(c.islower() for c in candidate)
            and any(c.isupper() for c in candidate)
            and any(c.isdigit() for c in candidate)
            and any(not c.isalnum() for c in candidate)
        ):
            return candidate


def demo_password() -> str:
    """كلمة مرور حسابات الأرشيف التجريبية.

    لا توجد كلمة مرور ثابتة في المستودع: تُقرأ من المتغير DEMO_PASSWORD إن كان قوياً،
    وإلا تُولَّد عشوائياً وتُطبع مرة واحدة في الطرفية عند الزرع.
    """
    candidate = os.environ.get("DEMO_PASSWORD", "").strip()
    if len(candidate) >= 12 and candidate.lower() not in {"123", "demo@test2026", "pass@12345"}:
        return candidate
    return _random_password()


USERS = [
    ("tester",   "مختبر", "تجريبي",   True),
    ("ahmed.sec", "أحمد", "سكرتارية", True),
    ("mona.sec",  "منى",  "سكرتارية", True),
    ("khaled.hr", "خالد", "موارد",    True),
    ("sara.hr",   "سارة", "تنفيذ",    False),
    ("omar.hr",   "عمر",  "تنفيذ",    False),
]
FIRST = ["أحمد", "محمد", "محمود", "مصطفى", "خالد", "سامي", "طارق", "هشام", "وليد", "كريم",
         "منى", "هالة", "رانيا", "سارة", "دينا", "نهى", "أسماء", "هدى", "سلمى", "ياسمين"]
LAST = ["محمود علي", "سعيد حسن", "عبد الله", "فؤاد إبراهيم", "مصطفى عمر", "كمال الدين",
        "عبد الرحمن", "سيد أحمد", "حسن خليل", "عبد العزيز", "الشاذلي", "مرسي"]
GRADES = [(2, "الثانية"), (3, "الثالثة"), (4, "الرابعة")]
FIELDS = [(1, "إداري"), (2, "فني"), (3, "هندسي")]
DEPTS = [(10, "إدارة شؤون الأفراد"), (20, "إدارة الشؤون القانونية"), (30, "إدارة الحسابات")]
SECTORS = [(1, "قطاع الموارد البشرية"), (2, "قطاع الشؤون المالية")]
KINDS = ["قرار ترقية", "قرار ندب", "قرار نقل", "قرار علاوة", "قرار جزاء", "قرار إعارة", "قرار إجازة خاصة", "قرار إنهاء خدمة"]
OKINDS = ["قرار إداري", "خطاب رسمي", "مذكرة داخلية", "قرار لجنة"]


class Command(BaseCommand):
    help = "Create unmanaged tables on SQLite and seed fake demo data (idempotent unless --force)"

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="امسح بيانات الأرشيف التجريبية وأعد زرعها من جديد (للعروض). بدونها يُتخطى الزرع إن كانت البيانات موجودة.",
        )

    def demo_present(self):
        """هل توجد بيانات أرشيف تجريبية مزروعة بالفعل؟ (آمن لو الجداول غير موجودة)."""
        from docmanag import models as dm
        try:
            return dm.OrdersPost.objects.exists() or dm.Employee.objects.exists()
        except Exception:
            return False

    def handle(self, *args, **opts):
        if settings.DATABASES["default"]["ENGINE"] != "django.db.backends.sqlite3":
            self.stdout.write("not sqlite; seed_demo skipped")
            return
        self.create_unmanaged_tables()
        force = bool(opts.get("force")) or os.environ.get("FORCE_DEMO_RESEED", "").lower() in ("1", "true", "yes")
        if not force and self.demo_present():
            self.stdout.write("demo archive data present; skipped wipe/reseed (use --force or FORCE_DEMO_RESEED=1 to rebuild)")
            return
        self.wipe()
        self.seed()

    def create_unmanaged_tables(self):
        created, skipped = [], []
        with connection.schema_editor() as se:
            for model in apps.get_models():
                if model._meta.managed:
                    continue
                model._meta.managed = True
                try:
                    se.create_model(model)
                    created.append(model._meta.db_table)
                except Exception:
                    skipped.append(model._meta.db_table)
        self.stdout.write("unmanaged tables created=%d skipped=%d" % (len(created), len(skipped)))

    def wipe(self):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        from docmanag import models as dm
        for m in ["EmpReservers", "OrderDetails", "OrdersPost", "Alldataforuser",
                  "CountUsersNotReseved", "Empqrarat", "NotReseved", "VSearch",
                  "EmpData", "Employee", "QararKinds", "Orderkind", "HellpAll",
                  "Department", "DistributionTable", "emp_resevers"]:
            try:
                getattr(dm, m).objects.all().delete()
            except Exception:
                pass
        try:
            from managers.models import DepartHelp, ReportSecret2021, magal, types
            DepartHelp.objects.all().delete(); ReportSecret2021.objects.all().delete()
            magal.objects.all().delete(); types.objects.all().delete()
        except Exception:
            pass
        User.objects.filter(username__in=[u for u, *_ in USERS]).delete()

    def seed(self):
        random.seed(42)
        from django.contrib.auth import get_user_model
        User = get_user_model()
        from organization.models import Employee as OrgEmployee, OrgUnit, PositionAssignment
        from docmanag.models import (
            QararKinds, Orderkind, Employee, VSearch, OrdersPost, OrderDetails,
            EmpReservers, Alldataforuser, CountUsersNotReseved, Empqrarat,
            HellpAll, Department, EmpData, NotReseved, DistributionTable,
        )
        from managers.models import DepartHelp, ReportSecret2021, magal, types
        now = timezone.now()
        # المستخدمون التجريبيون للأرشيف: موظفون وهميون في «قسم التسويات»
        # (الهيكل التنظيمي الموحد)، بحساب واحد وlegacy_archive_id وهمي.
        unit = OrgUnit.objects.filter(code="UNIT_SETTLEMENTS").first()
        password = demo_password()
        users = {}
        for i, (un, fn, ln, staff) in enumerate(USERS, start=1):
            emp = None
            if unit is not None:
                emp, _ = OrgEmployee.objects.get_or_create(
                    employee_number="ARCH-DEMO-%02d" % i,
                    defaults={
                        "full_name": "%s %s (تجريبي)" % (fn, ln),
                        "job_title": "أخصائي تسويات (تجريبي)",
                        "current_unit": unit,
                    },
                )
                if not PositionAssignment.objects.filter(employee=emp).exists():
                    PositionAssignment.objects.create(
                        employee=emp, org_unit=unit,
                        position_title="أخصائي تسويات (تجريبي)",
                        start_date=timezone.localdate(), is_current=True,
                    )
            users[un] = User.objects.create_user(
                username=un, password=password, first_name=fn, last_name=ln,
                is_staff=staff, is_superuser=(un == "tester"),
                employee=emp, legacy_archive_id=i)
        self.stdout.write(
            "حسابات الأرشيف التجريبية أُنشئت بكلمة مرور واحدة (تُعرض مرة واحدة الآن فقط): %s"
            % password
        )
        # توزيع المسؤولية: لكل (مجال × درجة) مستخدم مسؤول، بنفس منطق الأرشيف
        # (البحث في التنفيذ القديم يكون بالمجال والدرجة معاً).
        resp_cycle = [users["khaled.hr"], users["sara.hr"], users["omar.hr"]]
        i = 0
        for fcode, fname in FIELDS:
            for gcode, gname in GRADES:
                DistributionTable.objects.create(field=fname, level=gname, user=resp_cycle[i % 3])
                i += 1
        kinds = [QararKinds.objects.create(help_name=k, catogry=i + 1, catogry_name="قرارات إدارية") for i, k in enumerate(KINDS)]
        okinds = [Orderkind.objects.create(OrderkindName=k) for k in OKINDS]
        for g, gname in GRADES:
            HellpAll.objects.create(help_name=gname, help_name_2="درجة", catogry=1, oorder=g)
        for f, fname in FIELDS:
            HellpAll.objects.create(help_name=fname, help_name_2="مجال", catogry=2, oorder=f)
            magal.objects.create(id=f, magal_name=fname)
        for d, dname in DEPTS:
            Department.objects.create(Deptl_Code=d, Dept_Text=dname, oorder=d, Code_Per=1, Sector=1, Dept_Level=2, Lattel_Title="Dept %d" % d)
            DepartHelp.objects.create(id=d, help_name=dname, help_name_2="جهة", catogry=3, oorder=d, dept=d)
        types.objects.create(type_name="قرار إداري"); types.objects.create(type_name="خطاب")
        employees = []
        for i in range(40):
            eid = 1001 + i
            nm = "%s %s (تجريبي)" % (random.choice(FIRST), random.choice(LAST))
            g, gname = random.choice(GRADES)
            f, fname = random.choice(FIELDS)
            d, dname = random.choice(DEPTS)
            s, sname = random.choice(SECTORS)
            employees.append((eid, nm, g, gname, f, fname, d, dname, s, sname))
            Employee.objects.create(emp_id=eid, empname=nm, mgal=fname, drag=gname, jobname="أخصائي %s" % fname)
            VSearch.objects.create(
                id=eid, empname=nm, jobname="أخصائي %s" % fname, mgal=fname, drga=gname,
                departments=dname, sector=s, num_drga=g, num_mgal=f, deparments_code=d,
                kind=1, ordee_desc=i + 1, kind_text="عامل",
                date1=now - timedelta(days=random.randint(300, 3000)),
                last_drga=now - timedelta(days=random.randint(30, 700)))
            EmpData.objects.create(
                emptid=eid, emp_name=nm, job_name="أخصائي %s" % fname, kind=1,
                ordee_desc=i + 1, kind_text="عامل", num_drga=g, num_drga_text=gname,
                num_mgal=f, num_mgal_text=fname, department=d, department_text=dname,
                sector=s, sector_text=sname, id_stus=1, stuts_text="على رأس العمل", expr1=0)
        staff_users = [users["tester"], users["ahmed.sec"], users["mona.sec"], users["khaled.hr"], users["sara.hr"], users["omar.hr"]]
        pending = {u.username: 0 for u in staff_users}
        ald_id, qid, not_id = 0, 0, 0
        for i in range(60):
            code = 6001 + i
            odate = now - timedelta(days=random.randint(0, 180), hours=random.randint(0, 20))
            kind = random.choice(kinds)
            op = OrdersPost.objects.create(
                reserved_date=odate, order_code=code, order_date=odate,
                do_order_from_date=odate, order_kind=random.choice(okinds),
                order_note_1="%s تجريبي رقم %d (بيانات وهمية)" % (kind.help_name, code),
                order_note_2="", id_help=kind, sector=random.choice([1, 2]))
            for emp in random.sample(employees, random.randint(1, 3)):
                eid, nm, g, gname, f, fname, d, dname, s, sname = emp
                try:
                    responsible = DistributionTable.objects.get(field=fname, level=gname).user
                except DistributionTable.DoesNotExist:
                    responsible = None
                OrderDetails.objects.create(
                    id=op, code_order=str(code), date_order=odate, emptid=eid,
                    emp_name=nm, job_name="أخصائي %s" % fname, num_drga=g,
                    num_drga_text=gname, num_mgal=f, num_mgal_text=fname,
                    department=d, department_text=dname, sector=s, sector_text=sname,
                    id_stus=1, stuts_text="على رأس العمل", note="بيانات تجريبية",
                    dateenter=odate, responsible_user=responsible)
                qid += 1
                Empqrarat.objects.create(
                    id=qid, order_code=code, order_date=odate, do_order_from_date=odate,
                    order_note_1=op.order_note_1, efect_tarkea=1, efect_tqarer=0,
                    efect_alwat=0, eskat_moda=0, id_help=kind.id, help_name=kind.help_name,
                    emptid=eid, emp_name=nm, job_name="أخصائي %s" % fname,
                    num_drga_text=gname, num_mgal_text=fname, department_text=dname,
                    sector_text=sname, stuts_text="على رأس العمل", last_drga=odate)
            if random.random() < 0.65:  # received
                u = random.choice(staff_users)
                done = 1 if random.random() < 0.6 else None
                if done is None:
                    pending[u.username] += 1
                EmpReservers.objects.create(
                    id=op, reserver_name=u.first_name, reserver_department="10",
                    reserved_data=odate, user_re=u, done=done)
                ald_id += 1
                Alldataforuser.objects.create(
                    id=ald_id, order_code=code, order_date=odate, do_order_from_date=odate,
                    order_note_1=op.order_note_1, efect_tarkea=1, efect_tqarer=0,
                    efect_alwat=0, eskat_moda=0, id_help=kind.id, help_name=kind.help_name,
                    user_re_id=u.id, expr1=0, reserver_name=u.first_name,
                    first_name=u.first_name, done=done, reserved_date=odate)
            else:  # not received yet
                not_id += 1
                NotReseved.objects.create(
                    id=not_id, order_code=code, emp_resevers=None, order_date=odate,
                    order_note_1=op.order_note_1, reserver_name=None, user_re_id=None,
                    done=None, reserved_data=None)
        cid = 0
        for u in staff_users:
            cid += 1
            CountUsersNotReseved.objects.create(id=cid, cou=pending[u.username], first_name=u.first_name)
        for i, (g, gname) in enumerate(GRADES, start=1):
            ReportSecret2021.objects.create(emptid=1000 + i, id_order=6000 + i, empname="موظف تجريبي %d" % i, gha="جهة تجريبية %d" % i, gha_or=1, mg=gname, mg_or=1, dr=gname, dr_or=1, note="بيانات وهمية", takder="ممتاز")
        # Seed 2 clearly fake demo images as uploads on the first two orders,
        # so the order details pages show working media files.
        from django.core.files.base import ContentFile
        from docmanag.models import uploadfile
        pngs = [_demo_png("مستند تجريبي 1"), _demo_png("مستند تجريبي 2")]
        for op, png, name in zip(
                OrdersPost.objects.order_by("id")[:2], pngs,
                ["demo-document-1.png", "demo-document-2.png"]):
            uploadfile.objects.create(order=op, files=ContentFile(png, name=name))

        self.stdout.write("demo seed done: users=%d employees=%d decisions=60" % (len(USERS), len(employees)))

def _demo_png(text):
    """Build a small clearly-fake demo PNG (gray background + text)."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (640, 400), (235, 235, 235))
    d = ImageDraw.Draw(img)
    d.rectangle([10, 10, 629, 389], outline=(120, 120, 120), width=3)
    d.text((40, 170), "DEMO DOCUMENT - FAKE DATA", fill=(40, 40, 40))
    d.text((40, 200), text, fill=(40, 40, 40))
    d.text((40, 230), "decisions-archive-demo", fill=(120, 120, 120))
    import io as _io
    buf = _io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

