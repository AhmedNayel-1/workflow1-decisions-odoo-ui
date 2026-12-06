from django.urls import path

from . import views

app_name = "docarchive"
urlpatterns = [
    path("", views.browse, name="browse"),
    path("new/", views.new, name="new"),
    path("file/<int:pk>/", views.serve_file, name="file"),
    path("<int:pk>/log/", views.access_log, name="log"),
    path("<int:pk>/print/", views.print_page, name="print"),
]
