import django_filters
from django_filters import DateRangeFilter,DateFilter
from .models import*
from django import forms
# CHOICES = (
#     (0, 'NE'),
#     (1, 'E'),
# )

class EventsFilter(django_filters.FilterSet):
   
    #order_code = django_filters.CharFilter(field_name='efect_tarkea', lookup_expr='iexact')
    #  efect_tarkea = django_filters.BooleanFilter(field_name='efect_tarkea', lookup_expr='iexact',  widget=forms.CheckboxInput)
    #  efect_tqarer = django_filters.BooleanFilter(field_name='efect_tqarer', lookup_expr='iexact',  widget=forms.CheckboxInput)
    #  efect_alwat = django_filters.BooleanFilter(field_name='efect_alwat',lookup_expr='iexact',  widget=forms.CheckboxInput)
    #  eskat_moda = django_filters.BooleanFilter(field_name='eskat_moda', lookup_expr='iexact',  widget=forms.CheckboxInput)
    
    # id_help = django_filters.ModelChoiceFilter(
    #     field_name='id_help', 
    #     #lookup_expr='isnull',
    #     null_label='كل القرارات',
    #     queryset=HellpAll.objects.filter(catogry=39),
    # )  
    start_date = DateFilter(field_name='order_date',lookup_expr=('gt'),widget=forms.DateInput(attrs={'type': 'date'}))
    end_date = DateFilter(field_name='order_date',lookup_expr=('lt'),widget=forms.DateInput(attrs={'type': 'date',"format": "dd/mm/yyyy","autoclose": True}))
    date_range = DateRangeFilter(field_name='order_date')
    #year = DateFilter(field_name='order_date',lookup_expr='icontains')
    year = django_filters.NumberFilter(field_name='order_date', lookup_expr='year',label='Year Joined')
    reserved_date= DateFilter(field_name='order_date', lookup_expr='icontains',widget=forms.DateInput(attrs={'type': 'date'}))                                                    
    def __init__(self, *args, **kwargs):
        super(EventsFilter, self).__init__(*args, **kwargs) 
        self.filters['order_code'].label = 'رقم القرار'
        #self.filters['order_kind'].label = 'نوع القرار'
        self.filters['efect_tarkea'].label = 'ترقيه'
        self.filters['efect_tqarer'].label = 'تقارير'
        self.filters['efect_alwat'].label = 'علاوات'
        self.filters['eskat_moda'].label = 'اسقاط المدد'
        self.filters['start_date'].label = 'من تاريخ'
        self.filters['end_date'].label = 'حتى تارخ'
        self.filters['date_range'].label = 'خلال فتره'
        self.filters['year'].label = 'سنه القرار'
        self.filters['order_kind'].label = 'نوع القرار'
        self.filters['reserved_date'].label = 'تاريخ الادخال'


        
    class Meta:
        model = OrdersPost
        fields = [ 'order_code','efect_tarkea','efect_tqarer','efect_alwat','eskat_moda','order_date','order_kind','reserved_date']
        widgets = {
            'order_date': forms.DateInput(),
        }


# from django.contrib.auth.models import User
# import django_filters

# class UserFilter(django_filters.FilterSet):       
#     username = django_filters.CharFilter(lookup_expr='icontains')
#     first_name = django_filters.CharFilter(lookup_expr='icontains')
#     last_name = django_filters.CharFilter(lookup_expr='icontains')
#     year_joined = django_filters.NumberFilter(field_name='date_joined', lookup_expr='year',label='Year Joined')
#     year_joined__gt = django_filters.NumberFilter(field_name='date_joined', lookup_expr='year__gt',label='Year Joined Greater Than')
#     year_joined__lt = django_filters.NumberFilter(field_name='date_joined', lookup_expr='year__lt',label='Year Joined Less Than')
#     date_range = django_filters.DateRangeFilter(field_name='date_joined')
#     start_date = django_filters.DateFilter(field_name='date_joined',lookup_expr='lt',label='Date joined is before (mm/dd/yyyy):')
#     end_date = django_filters.DateFilter(field_name='date_joined',lookup_expr='gt',label='Date joined is after (mm/dd/yyyy):')
#     class Meta:
#         model = User
#         fields = ['username', 'first_name', 'last_name', ] 

class Empqrarat_Filter(django_filters.FilterSet):
    

    emp_name = django_filters.CharFilter(field_name='emp_name',lookup_expr='icontains')
                                                  
    def __init__(self, *args, **kwargs):
        super(Empqrarat_Filter, self).__init__(*args, **kwargs) 
        self.filters['emptid'].label = 'رقم العامل'
        self.filters['emp_name'].label = 'الاسم'
        

        
    class Meta:
        model = Empqrarat
        fields = [ 'emptid','emp_name']
        