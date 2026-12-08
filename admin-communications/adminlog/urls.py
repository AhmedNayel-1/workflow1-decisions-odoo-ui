from django.urls import path

from . import views

app_name = "adminlog"
urlpatterns = [
    path("", views.browse, name="browse"),
    path("new/", views.new, name="new"),
    path("inbox/", views.referral_inbox, name="inbox"),
    path("referral/<int:pk>/receive/", views.referral_receive, name="referral_receive"),
    path("referral/<int:pk>/respond/", views.referral_respond, name="referral_respond"),
    path("referral/<int:pk>/return/", views.referral_return, name="referral_return"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/refer/", views.referral_add, name="referral_add"),
    path("<int:pk>/action/add/", views.action_add, name="action_add"),
    path("action/<int:pk>/edit/", views.action_edit, name="action_edit"),
    path("file/<int:pk>/", views.serve_file, name="file"),
]
