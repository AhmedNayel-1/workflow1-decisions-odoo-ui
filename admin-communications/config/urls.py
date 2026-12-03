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
    path("committees/", include("committees.urls")),
    path("decisions/", include("decisions.urls")),
    path("notifications/", include("notifications.urls")),
    path("audit/", include("audit.urls")),
    path("reports/", include("reports.urls")),
    path("chat/", include("chat.urls")),
    path("followup/", include("followup.urls")),
    # أرشيف القرارات داخل نفس المنظومة
    path("archive/", include("docmanag.urls")),
    path("archive/", include("managers.urls")),
    path("archive/hr/", include("hr_decisions.urls")),
    path("archive/api/v1/", include("api.urls")),
]

# خدمة ملفات media المرفوعة (خطة Render المجانية: static() لا يعمل مع DEBUG=False)
from django.urls import re_path
from django.views.static import serve as media_serve

urlpatterns += [
    re_path(r"^media/(?P<path>.*)$", media_serve, {"document_root": settings.MEDIA_ROOT}),
]

if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.BASE_DIR / "static")
