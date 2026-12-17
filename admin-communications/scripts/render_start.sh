#!/usr/bin/env bash
# أمر التشغيل على Render.
# الخادم يفتح البورت أولاً، وتجهيز القاعدة (هجرة + بيانات العرض) يجري في الخلفية:
# هجرة قاعدة SQLite من الصفر على الخطة المجانية بتاخد وقتاً متغيراً (5–19 دقيقة)، وكان Render
# يوقف النشر بـ Timeout قبل أن يفتح الخادم البورت. الآن يُفتح البورت فوراً، ويستخدم Render
# مسار الفحص /healthz (لا يلمس القاعدة)، وأثناء التجهيز تظهر صفحة انتظار قصيرة بدل أخطاء 500.
set -e
# مبدّل حسابات العرض: مفعّل لهذه المعاينة التجريبية فقط (حسابات العرض المسماة، انظر config/settings.py). للإيقاف: DEMO_ACCOUNT_SWITCHER=0
export DEMO_ACCOUNT_SWITCHER="${DEMO_ACCOUNT_SWITCHER:-1}"
export STARTUP_BACKGROUND=1
export DB_READY_MARKER="${DB_READY_MARKER:-/tmp/.db_ready}"
rm -f "$DB_READY_MARKER"

prepare_database() {
if [ -n "$DATABASE_URL" ]; then
  # PostgreSQL: جداول الأرشيف غير المُدارة لازم تنشأ قبل هجرة docmanag 0008 (في قاعدة جديدة فقط، بدون رجوع للخلف)
  if ! python manage.py shell -c "import sys; from django.db import connection as c; sys.exit(0 if 'docmanag_qararkinds' in c.introspection.table_names() else 1)"; then
    python manage.py migrate docmanag 0007 --noinput
  fi
  python manage.py create_unmanaged_tables
fi
python manage.py migrate --noinput

# معاينة فقط: تعيين كلمة مرور حساب المدير الأعلى (an) من متغير بيئة في لوحة الاستضافة،
# وليس من المستودع. لو لم يكن المتغير مضبوطاً لا يتغير شيء.
# لا نعيد صياغة كلمة المرور إن كانت مطابقة: تغيير البصمة مع كل إقلاع كان يُبطل جلسة
# المسؤول في كل نشرة (دجانجو يقارن بصمة الجلسة ببصمة كلمة المرور الحالية).
if [ -n "$PREVIEW_ADMIN_PASSWORD" ]; then
  python manage.py shell -c "
import os
from django.contrib.auth import get_user_model
U = get_user_model()
u, _ = U.objects.get_or_create(username='an')
changed = False
if not u.check_password(os.environ['PREVIEW_ADMIN_PASSWORD']):
    u.set_password(os.environ['PREVIEW_ADMIN_PASSWORD'])
    changed = True
for field in ('is_staff', 'is_superuser', 'is_system_admin', 'is_active'):
    if not getattr(u, field, False):
        setattr(u, field, True)
        changed = True
if changed:
    u.save()
    print('preview admin account updated from environment')
else:
    print('preview admin account unchanged')
"
fi
if [ -n "$DATABASE_URL" ]; then
  python manage.py shell -c "from django.db import connection as c; cur=c.cursor(); [cur.execute('ALTER TABLE docmanag_qararkinds ADD COLUMN IF NOT EXISTS %s text' % n) for n in ('fields_config','subtypes_config')]"
fi
if [ -n "$DATABASE_URL" ]; then
  # id في AllDataForUser = رقم القرار وقد يتكرر لكل مستخدم: نزيل قيد المفتاح الأساسي (آمن للتكرار)
  python manage.py shell -c "from django.db import connection as c; cur=c.cursor(); cur.execute('ALTER TABLE \"AllDataForUser\" DROP CONSTRAINT IF EXISTS \"AllDataForUser_pkey\"')"
fi
# أعمدة القرار الجديدة (سنة الترقيم، نوع الترقيم، درجة السرية، منشئ القرار) في جدول orders_post الواحد المشترك.
# آمن للتكرار: يضيف العمود فقط إن لم يكن موجودا (PostgreSQL و SQLite).
python manage.py shell -c "
from django.db import connection as c
cols = ('numbering_year','numbering_kind','confidentiality_id','created_by_id')
with c.cursor() as cur:
    have = {x.name for x in c.introspection.get_table_description(cur, 'orders_post')}
    for n in cols:
        if n not in have:
            cur.execute('ALTER TABLE orders_post ADD COLUMN %s integer' % n)
            print('added column orders_post.' + n)
"
python manage.py shell -c "from docmanag.classification import ensure_rows; ensure_rows(); print('classification rows ok')"
python manage.py bootstrap_demo
}

(
  if prepare_database; then
    touch "$DB_READY_MARKER"
    echo "startup: database ready"
  else
    echo "startup: database setup FAILED"
  fi
) &

exec waitress-serve --port="${PORT:-10000}" --threads=8 config.wsgi:application
