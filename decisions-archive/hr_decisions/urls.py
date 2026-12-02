from django.urls import path
from . import views

app_name = 'hr_decisions'   # ← السطر ده بس

urlpatterns = [
    path('execute/<int:detail_id>/', views.execute, name='execute'),
    path('hr_execute/<int:detail_id>/<int:empid>/<int:user_id>/',views.execute_single_decision,name='execute_single_decision'),
    path('dashboard/', views.hr_dashboard, name='hr_dashboard'),
    path('budget-report/', views.monthly_budget_report, name='monthly_budget_report'),
    

    path('performance/', views.employee_performance_report, name='performance_report'),


    path('reports/order', views.hr_order_report_view, name='hr_order_report'),
    
    path('performance-report/settings/', views.report_settings_view, name='report_settings'),

    path('reports/performance_report_editable', views.performance_report_editable, name='performance_report_editable'),

    path('top-management-report/', views.top_management_performance_report, name='top_management_report'),

    path('top-management-report_editable/', views.top_management_performance_editable, name='top_management_report_editable'),

    path('parallel-scores/', views.parallel_score_entry_view, name='parallel_scores'),


    path('parallel-score-report/', views.parallel_score_report_view, name='parallel_score_report'),



]


