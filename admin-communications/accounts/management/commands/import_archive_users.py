# -*- encoding: utf-8 -*-
"""استيراد مستخدمي أرشيف القرارات الحقيقيين من ملف JSON محلي (خارج المستودع).

يشغَّل فقط في النشر الحقيقي، ولا يُستخدم في الديمو. الملف لا يدخل git أبداً.

صيغة الملف (قائمة JSON):
[
  {
    "id": 5,                      # رقم المستخدم الداخلي القديم في الأرشيف (إلزامي)
    "username": "ahmed.settle",   # اسم الدخول (إلزامي)
    "first_name": "أحمد",          # اختياري
    "last_name": "محمود",          # اختياري
    "password": "pbkdf2_sha256$...",  # كلمة السر المشفرة كما هي من قاعدة الأرشيف (إلزامي)
    "is_staff": true,              # اختياري (سكرتارية)
    "is_superuser": false          # اختياري
  }
]

لكل مستخدم: يُنشأ حساب موحد بنفس اسم الدخول وكلمة السر المشفرة كما هي
(تعمل مباشرة لأن تنسيق التشفير نفسه)، ويُحفظ رقمه القديم في legacy_archive_id،
ويُنشأ له سجل موظف في «قسم التسويات» ويُربط بالحساب.
يُكتب ملف مطابقة (الرقم القديم -> الرقم الجديد) لاستخدامه في import_archive_data.

مثال:
  python manage.py import_archive_users /path/to/archive_users.json \
      --mapping-out /path/to/user_mapping.json
"""
import json

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone


class Command(BaseCommand):
    help = "يستورد مستخدمي الأرشيف الحقيقيين من ملف JSON محلي ويحفظ أرقامهم القديمة."

    def add_arguments(self, parser):
        parser.add_argument("json_path", help="مسار ملف JSON المحلي (خارج المستودع)")
        parser.add_argument("--mapping-out", default="archive_user_mapping.json",
                            help="مسار ملف المطابقة الناتج (قديم -> جديد)")
        parser.add_argument("--unit-code", default="UNIT_SETTLEMENTS",
                            help="كود الوحدة التنظيمية التي يُسند إليها المستخدمون (افتراضي: قسم التسويات)")

    def handle(self, *args, **opts):
        from organization.models import Employee, OrgUnit, PositionAssignment

        User = get_user_model()
        try:
            rows = json.load(open(opts["json_path"], encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise CommandError("تعذر قراءة الملف: %s" % exc)
        if not isinstance(rows, list):
            raise CommandError("صيغة الملف غير صحيحة: يجب أن يكون قائمة JSON")

        unit = OrgUnit.objects.filter(code=opts["unit_code"]).first()
        if unit is None:
            raise CommandError("الوحدة التنظيمية %s غير موجودة" % opts["unit_code"])

        mapping, created_n, adopted_n, skipped = {}, 0, 0, []
        for row in rows:
            old_id = row.get("id")
            username = (row.get("username") or "").strip()
            pw_hash = row.get("password") or ""
            if not old_id or not username or not pw_hash:
                skipped.append(row)
                continue
            if User.objects.filter(legacy_archive_id=old_id).exists():
                skipped.append(row)
                continue
            existing = User.objects.filter(username=username, legacy_archive_id__isnull=True).first()
            if existing is not None:
                # اسم الدخول موجود مسبقا (مثل مدير المنظومة): نربطه بالرقم القديم ونطبق كلمة السر القديمة كما هي.
                existing.legacy_archive_id = old_id
                existing.password = pw_hash
                if row.get("first_name"):
                    existing.first_name = row.get("first_name", "")
                existing.is_staff = existing.is_staff or bool(row.get("is_staff"))
                existing.is_superuser = existing.is_superuser or bool(row.get("is_superuser"))
                if existing.employee_id is None:
                    emp, _ = Employee.objects.get_or_create(
                        employee_number="ARCH-%s" % old_id,
                        defaults={
                            "full_name": (existing.first_name or username),
                            "job_title": "قسم التسويات",
                            "current_unit": unit,
                        },
                    )
                    if not PositionAssignment.objects.filter(employee=emp).exists():
                        PositionAssignment.objects.create(
                            employee=emp, org_unit=unit, position_title=emp.job_title,
                            start_date=timezone.localdate(), is_current=True,
                        )
                    existing.employee = emp
                existing.save()
                mapping[str(old_id)] = existing.id
                adopted_n += 1
                continue
            if User.objects.filter(username=username).exists():
                skipped.append(row)
                continue
            emp, _ = Employee.objects.get_or_create(
                employee_number="ARCH-%s" % old_id,
                defaults={
                    "full_name": ("%s %s" % (row.get("first_name", ""), row.get("last_name", ""))).strip() or username,
                    "job_title": "قسم التسويات",
                    "current_unit": unit,
                },
            )
            if not PositionAssignment.objects.filter(employee=emp).exists():
                PositionAssignment.objects.create(
                    employee=emp, org_unit=unit, position_title=emp.job_title,
                    start_date=timezone.localdate(), is_current=True,
                )
            u = User(
                username=username,
                first_name=row.get("first_name", ""),
                last_name=row.get("last_name", ""),
                email=row.get("email", "") or "",
                is_active=row.get("is_active", True),
                is_staff=bool(row.get("is_staff")),
                is_superuser=bool(row.get("is_superuser")),
                employee=emp,
                legacy_archive_id=old_id,
            )
            u.password = pw_hash  # الـ hash كما هو: كلمة السر القديمة تعمل مباشرة
            u.save()
            mapping[str(old_id)] = u.id
            created_n += 1

        with open(opts["mapping_out"], "w", encoding="utf-8") as fh:
            json.dump(mapping, fh, ensure_ascii=False, indent=1)
        self.stdout.write("تم استيراد %d مستخدم، ربط %d حساب موجود، تم تخطي %d. ملف المطابقة: %s"
                          % (created_n, adopted_n, len(skipped), opts["mapping_out"]))
