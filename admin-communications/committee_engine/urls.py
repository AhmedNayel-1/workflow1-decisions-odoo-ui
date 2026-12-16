from django.urls import path

from . import views

app_name = "committee_engine"

urlpatterns = [
    path("", views.committee_list, name="committee_list"),
    path("sessions/", views.session_list, name="session_list"),
    path("sessions/<int:session_id>/", views.session_detail, name="session_detail"),
    path("sessions/<int:session_id>/print/", views.session_print, name="session_print"),
    path("import/", views.topic_import, name="topic_import"),
    path("topics/", views.topic_list, name="topic_list"),
    path("topics/<int:topic_id>/", views.topic_detail, name="topic_detail"),
    path("topics/<int:topic_id>/decision-image/", views.admin_decision_image,
         name="admin_decision_image"),
    path("<int:committee_id>/", views.committee_detail, name="committee_detail"),
]
