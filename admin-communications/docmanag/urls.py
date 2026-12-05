from django.contrib.auth.decorators import login_required
from django.urls import path, re_path
from docmanag.views import *
from core import unified_search as _us
from django.conf.urls.static import static
from django.conf import settings
app_name= 'docmanag'
from .files import archive_file, archive_file_page, order_preview
urlpatterns = [                                              
    
    path('test', home, name='test'),
    path('detils/<int:id>', all_detils, name="get_qrar_detils"),
    path('edit_order_note/<int:id>/', edit_order_note, name='edit_order_note'),
    path('event/', event, name="order-event"),
    path('order/<int:id>', EventCreateView_new, name='order_entry'),
    path('numbering-settings/', numbering_settings, name='numbering_settings'),
    path('executor-favorite/<int:user_id>', executor_favorite_toggle, name='executor_favorite'),
    path('executor-group/save', executor_group_save, name='executor_group_save'),
    path('executor-group/<int:group_id>/delete', executor_group_delete, name='executor_group_delete'),
    path('order2/<int:id>', EventCreateView_new_2, name='order_entry2'),
    path('api/employees/', employee_search, name='employee_search'),


    path('search-orders/', search_orders, name='search_orders'),
    path('get-qrar-details/<int:id>/', get_qrar_details_ajax, name='get_qrar_details_ajax'),
    path('search/', login_required(_us.unified_search), name='archive_search_page'),
    path('ordersearch/', _us.old_orders_page, name='orders_page'),
    path('order/details/<int:id>/', order_details, name='order_details'),



    path('datafilter', _us.old_datafilter, name='data_filter'),
    path('empfilter', _us.old_empfilter, name='empfilter'),

    path('done/<int:id>/', done, name='done'),
    path('all_orders_user', qrar_for_users, name='all_orders_user'),
    path('qrarnotdone', qrar_for_users_notdone, name='notdone'),
    path('qrardone', qrar_for_users_done, name='qrardone'),

    path('', test, name='test'),
    path('lookups_search/', _us.old_lookups_search, name='lookups_search'),   
    path('up_file/', up_file, name='up_file'),
    path('all_orders', all_orders, name='all_orders'),
    path('delivery_report', delivery_report, name='delivery_report'),
    path('delet/<int:id>', destroy, name='delet'),
    path('delet_resever/<int:id>/<int:user_re_id>', remove_resever, name='delet_resever'),
    path('Reserver_add/<int:id>', Reservers_add, name='Reservers_add'),
    path('edit/<int:id>', my_view, name='edit'),
    path('detils_user/<int:id>', detils_user, name='detils_user'),

    

 



    path('file/<int:pk>/', archive_file, name='archive_file'),
    path('file/<int:pk>/page/', archive_file_page, name='archive_file_page'),
    path('order/preview/<int:order_id>/', order_preview, name='order_preview'),
    path('date_calc/', date_calc, name='date_calc')
    
]



