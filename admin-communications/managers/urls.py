from django.urls import path, re_path
from managers.views import *
app_name= 'managers'
urlpatterns = [                                              
    
    path('search', lookups_search, name='lookups_search'),
    path('emp_data/<int:id>', emp_data, name='emp_data'),
    path('detils/<int:id>/<int:type_id>', detils, name='detils'),
    path('detils_update/<int:id>/<int:empid>', detils_update, name='detils_update'),  
    path('destroy/<int:id>', destroy, name='destroy')
    ]


    