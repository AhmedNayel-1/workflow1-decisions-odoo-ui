#!/usr/bin/env bash
# أمر التشغيل على Render: هجرة القاعدة، ثم بيانات العرض إن كانت فارغة، ثم الخادم.
set -e
if [ -n "$DATABASE_URL" ]; then
  # PostgreSQL: جداول الأرشيف غير المُدارة لازم تنشأ قبل هجرة docmanag 0008 (في قاعدة جديدة فقط، بدون رجوع للخلف)
  if ! python manage.py shell -c "import sys; from django.db import connection as c; sys.exit(0 if 'docmanag_qararkinds' in c.introspection.table_names() else 1)"; then
    python manage.py migrate docmanag 0007 --noinput
  fi
  python manage.py create_unmanaged_tables
fi
python manage.py migrate --noinput
if [ -n "$DATABASE_URL" ]; then
  python manage.py shell -c "from django.db import connection as c; cur=c.cursor(); [cur.execute('ALTER TABLE docmanag_qararkinds ADD COLUMN IF NOT EXISTS %s text' % n) for n in ('fields_config','subtypes_config')]"
fi
if [ -n "$DATABASE_URL" ]; then
  # id في AllDataForUser = رقم القرار وقد يتكرر لكل مستخدم: نزيل قيد المفتاح الأساسي (آمن للتكرار)
  python manage.py shell -c "from django.db import connection as c; cur=c.cursor(); cur.execute('ALTER TABLE \"AllDataForUser\" DROP CONSTRAINT IF EXISTS \"AllDataForUser_pkey\"')"
fi
if [ -n "$DATABASE_URL" ]; then
  # أعمدة القرار الجديدة: سنة الترقيم، درجة السرية، منشئ القرار (آمن للتكرار)
  python manage.py shell -c "from django.db import connection as c; cur=c.cursor(); [cur.execute('ALTER TABLE orders_post ADD COLUMN IF NOT EXISTS %s integer' % n) for n in ('numbering_year','numbering_kind','confidentiality_id','created_by_id')]"
fi
python manage.py bootstrap_demo
exec waitress-serve --port="${PORT:-10000}" --threads=8 config.wsgi:application
