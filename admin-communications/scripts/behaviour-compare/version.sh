#!/bin/bash
# usage: version.sh <worktree> <name> <port>
set -e
W="$1"; NAME="$2"; PORT="$3"
cd "$W/admin-communications"
rm -f "/tmp/$NAME.sqlite3"
export APP_DB=sqlite APP_DB_PATH="/tmp/$NAME.sqlite3" DJANGO_DEBUG=True
/home/sandbox/venv/bin/python manage.py migrate --noinput > "/tmp/$NAME.migrate.log" 2>&1
/home/sandbox/venv/bin/python manage.py seed_demo_data > "/tmp/$NAME.seed.log" 2>&1
/home/sandbox/venv/bin/python manage.py shell -c "
from django.contrib.auth import get_user_model
U=get_user_model()
U.objects.filter(username__in=['transfers_emp','transfers_sup','hr_sec','hr_head']).update()
for n in ['transfers_emp','transfers_sup','hr_sec','hr_head']:
    u=U.objects.get(username=n); u.set_password('pw'); u.save()
" > /dev/null 2>&1
/home/sandbox/venv/bin/python manage.py runserver "127.0.0.1:$PORT" --noreload > "/tmp/$NAME.server.log" 2>&1 &
SRV=$!
for i in $(seq 1 40); do
  if curl -s -o /dev/null "http://127.0.0.1:$PORT/accounts/login/"; then break; fi
  sleep 0.5
done
/home/sandbox/venv/bin/python "$(dirname "$0")"/run.py "http://127.0.0.1:$PORT" "/tmp/compare/$NAME" || echo "SCENARIO_FAILED"
kill $SRV 2>/dev/null || true
wait $SRV 2>/dev/null || true
echo "done $NAME"
