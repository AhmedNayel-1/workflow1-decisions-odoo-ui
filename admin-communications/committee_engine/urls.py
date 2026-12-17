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
    path("topics/<int:topic_id>/decision-image/", views.decision_image,
         name="decision_image"),
    path("topics/<int:topic_id>/admin-decision-file/", views.admin_decision_file,
         name="admin_decision_file"),
    path("topics/<int:topic_id>/attachments/upload/", views.topic_attachment_upload,
         name="topic_attachment_upload"),
    path("attachments/<int:link_id>/download/", views.topic_attachment_download,
         name="topic_attachment_download"),
    path("attachments/<int:link_id>/remove/", views.topic_attachment_remove,
         name="topic_attachment_remove"),
    path("<int:committee_id>/", views.committee_detail, name="committee_detail"),
]
