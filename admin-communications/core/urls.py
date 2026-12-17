from django.urls import path
from . import views
from . import unified_search
from .startup import healthz

app_name = "core"

urlpatterns = [
    path("healthz", healthz, name="healthz"),
    path("", views.dashboard, name="dashboard"),
    path("apps/", views.apps_home, name="apps"),
    path("apps/background/", views.apps_background_save, name="apps_background"),
    path("archive-search/", unified_search.old_archive_search, name="archive_search"),
    path("guide/", views.user_guide_view, name="user_guide"),
    path("db-admin/", views.database_admin_view, name="db_admin"),
    path("search/", unified_search.unified_search, name="search"),
    path("administration/", views.admin_home, name="admin_home"),
    path("settings/", views.system_settings, name="settings"),
]
