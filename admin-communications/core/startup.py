"""بوابة تجهيز القاعدة.

على نسخة Render المجانية تُبنى قاعدة SQLite من الصفر في كل نشر، والهجرة مع زرع بيانات
العرض كانت تتجاوز مهلة فتح البورت عند Render (Timeout) في بعض النشرات.

الحل: الخادم يفتح البورت فوراً، وتجهيز القاعدة (migrate + bootstrap_demo) يجري في الخلفية.
هذه الوحدة تقدّم:
- healthz: مسار فحص صحة سريع لا يلمس القاعدة (يستخدمه Render في Health Check Path).
- StartupGateMiddleware: أثناء التجهيز تظهر صفحة انتظار قصيرة بدل أخطاء 500.
"""
import os
from pathlib import Path

from django.http import HttpResponse

READY_MARKER = Path(os.environ.get("DB_READY_MARKER", "/tmp/.db_ready"))

WARMING_HTML = """<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="10">
<title>جاري التجهيز</title></head>
<body style="font-family:system-ui,'Segoe UI',Tahoma,sans-serif;padding:56px 24px;text-align:center;color:#3b2b3a">
<h2 style="margin:0 0 12px">جاري تجهيز النسخة التجريبية</h2>
<p style="margin:0;color:#6b5b69">قاعدة البيانات بتتبني الآن، والصفحة هتفتح لوحدها بعد لحظات.</p>
</body></html>"""


def healthz(request):
    """فحص صحة سريع: لا يلمس القاعدة ولا يحتاج تسجيل دخول."""
    return HttpResponse("ok", content_type="text/plain; charset=utf-8")


class StartupGateMiddleware:
    """يرد بصفحة انتظار أثناء تجهيز القاعدة. يعمل فقط عند STARTUP_BACKGROUND=1."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if os.environ.get("STARTUP_BACKGROUND") == "1" and not READY_MARKER.exists():
            path = request.path or "/"
            if not (path.startswith("/healthz") or path.startswith("/static/")):
                return HttpResponse(
                    WARMING_HTML,
                    status=503,
                    content_type="text/html; charset=utf-8",
                    headers={"Retry-After": "10"},
                )
        return self.get_response(request)
