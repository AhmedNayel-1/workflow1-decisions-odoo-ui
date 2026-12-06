from django.urls import path

from . import views

app_name = "adminlog"
urlpatterns = [
    path("", views.browse, name="browse"),
    path("new/", views.new, name="new"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/action/add/", views.action_add, name="action_add"),
    path("action/<int:pk>/edit/", views.action_edit, name="action_edit"),
    path("file/<int:pk>/", views.serve_file, name="file"),
]
