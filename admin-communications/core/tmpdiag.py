"""مؤقت: يعرض سبب خطأ 500 للمستخدم المسجّل على المعاينة فقط (REAL_DATA=1). يُحذف بعد التشخيص."""
import os
import traceback

from django.http import HttpResponse


class TmpDiag:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exc):
        if os.environ.get("REAL_DATA") == "1" and request.user.is_authenticated:
            return HttpResponse("TMPDIAG\n" + traceback.format_exc()[-3500:], content_type="text/plain; charset=utf-8", status=500)
        return None
