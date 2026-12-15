"""
توجيه الروابط الرئيسي للمنظومة.
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("favicon.ico", RedirectView.as_view(url=settings.STATIC_URL + "favicon.ico", permanent=False)),
    path("django-admin/", admin.site.urls),
    path("", include("core.urls")),
    path("accounts/", include("accounts.urls")),
    path("organization/", include("organization.urls")),
    path("subjects/", include("subjects.urls")),
    path("documents/", include("documents.urls")),
    path("workflow/", include("workflow.urls")),
    # تطبيق اللجان المستقل (committee_engine) — الوحيد الذي يملك مسار /committees/
    path("committees/", include("committee_engine.urls")),
    # الموديول القديم للجان (committees) معزول على مسار مستقل بلا أي رابط في الترويسة
    path("committees-legacy/", include("committees.urls")),
    path("decisions/", include("decisions.urls")),
    path("notifications/", include("notifications.urls")),
    path("audit/", include("audit.urls")),
    path("reports/", include("reports.urls")),
    path("chat/", include("chat.urls")),
    path("followup/", include("followup.urls")),
    path("docarchive/", include("docarchive.urls")),
    path("adminlog/", include("adminlog.urls")),
    # أرشيف القرارات داخل نفس المنظومة
    path("archive/", include("docmanag.urls")),
    path("archive/", include("managers.urls")),
    path("archive/hr/", include("hr_decisions.urls")),
    path("archive/api/v1/", include("api.urls")),
]

# ملاحظة: لا يوجد مسار عام لـ /media/. مرفقات القرارات تُقدَّم عبر /archive/file/<id>/ بعد التحقق من الدخول والصلاحية.

if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.BASE_DIR / "static")
