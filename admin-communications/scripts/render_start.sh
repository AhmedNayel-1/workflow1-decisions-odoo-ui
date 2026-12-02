#!/usr/bin/env bash
# أمر التشغيل على Render: هجرة القاعدة، ثم بيانات العرض إن كانت فارغة، ثم الخادم.
set -e
if [ -n "$DATABASE_URL" ]; then
  # PostgreSQL: جداول الأرشيف غير المُدارة لازم تنشأ قبل هجرة docmanag 0008
  python manage.py migrate docmanag 0007 --noinput
  python manage.py create_unmanaged_tables
fi
python manage.py migrate --noinput
python manage.py bootstrap_demo
exec waitress-serve --port="${PORT:-10000}" --threads=8 config.wsgi:application
