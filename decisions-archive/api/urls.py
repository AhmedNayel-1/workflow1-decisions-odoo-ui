from django.urls import path

from . import views


app_name = "api"

urlpatterns = [
    path("health/", views.health, name="health"),
    path("auth/login/", views.login_api, name="login"),
    path("auth/logout/", views.logout_api, name="logout"),
    path("auth/me/", views.current_user, name="current_user"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("decisions/create/", views.create_decision, name="create_decision"),
    path("decisions/", views.decisions, name="decisions"),
    path("decisions/mine/", views.my_decisions, name="my_decisions"),
    path("decisions/<int:detail_id>/", views.decision_detail, name="decision_detail"),
    path("employees/search/", views.employee_search, name="employee_search"),
    path("employees/<int:employee_id>/", views.employee_detail, name="employee_detail"),
]
