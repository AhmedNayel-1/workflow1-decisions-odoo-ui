from django.forms import ModelForm,CheckboxInput,DateInput
from .models import OrdersPost ,HellpAll,EmpReservers
#from django import forms
# Create the form class.
# 
class OrdersPostForm(ModelForm):
    #  def __init__(self,company,*args,**kwargs):
    #     super (OrdersPostForm,self ).__init__(*args,**kwargs) # populates the post
    #     self.fields['id_help'].queryset = HellpAll.objects.filter(catogry=39).order_by('help_name')
     class Meta:
         model = OrdersPost
         #fields = "__all__"
         fields=['order_code','order_date','do_order_from_date','id_help','order_note_1','efect_tarkea','efect_tqarer','efect_alwat','eskat_moda','efect_1','efect_2']
         labels = {
            'order_code': (''),
            'order_date': (''),
            'do_order_from_date': (''),
            'order_note_1': (''),
            'efect_tarkea': (''),
            'efect_tqarer': (''),
            'efect_alwat': (''),
            'eskat_moda': (''),
            'efect_1': (''),
            'efect_2': (''),
            'id_help': (''),
            
        }
         widgets = {
            'order_date': DateInput(attrs={'type': 'date'}),
            'do_order_from_date': DateInput(attrs={'type': 'date'}),
            'efect_tarkea' : CheckboxInput(attrs={'class': 'required checkbox form-control'}),   
            'efect_tqarer' : CheckboxInput(attrs={'class': 'required checkbox form-control'}),
            'efect_alwat' : CheckboxInput(attrs={'class': 'required checkbox form-control'}),
            'eskat_moda' : CheckboxInput(attrs={'class': 'required checkbox form-control'}),
            'efect_1' : CheckboxInput(attrs={'class': 'required checkbox form-control'}),
            'efect_2' : CheckboxInput(attrs={'class': 'required checkbox form-control'}),
        }

class EmpReserversForm(ModelForm):
    #  def __init__(self,company,*args,**kwargs):
    #     super (OrdersPostForm,self ).__init__(*args,**kwargs) # populates the post
    #     self.fields['id_help'].queryset = HellpAll.objects.filter(catogry=39).order_by('help_name')
     class Meta:
         model = EmpReservers
         fields=['reserver_name']
         #fields=['order_code','order_date','do_order_from_date','id_help','order_note_1','efect_tarkea','efect_tqarer','efect_alwat','eskat_moda','efect_1','efect_2']
        #  labels = {
        #     'order_code': (''),
        #     'order_date': (''),
        #     'do_order_from_date': (''),
        #     'order_note_1': (''),
        #     'efect_tarkea': (''),
        #     'efect_tqarer': (''),
        #     'efect_alwat': (''),
        #     'eskat_moda': (''),
        #     'efect_1': (''),
        #     'efect_2': (''),
        #     'id_help': (''),
            
        # }
        #  widgets = {
        #     'order_date': DateInput(attrs={'type': 'date'}),
        #     'do_order_from_date': DateInput(attrs={'type': 'date'}),
        #     'efect_tarkea' : CheckboxInput(attrs={'class': 'required checkbox form-control'}),   
        #     'efect_tqarer' : CheckboxInput(attrs={'class': 'required checkbox form-control'}),
        #     'efect_alwat' : CheckboxInput(attrs={'class': 'required checkbox form-control'}),
        #     'eskat_moda' : CheckboxInput(attrs={'class': 'required checkbox form-control'}),
        #     'efect_1' : CheckboxInput(attrs={'class': 'required checkbox form-control'}),
        #     'efect_2' : CheckboxInput(attrs={'class': 'required checkbox form-control'}),
        # }


from django import forms
# from .models import Employee

# class EmployeeSearchForm(forms.ModelForm):
#     class Meta:
#         model = Employee
#         fields = ['search_term']

#     def __init__(self, *args, **kwargs):
#         super().__init__(*args, **kwargs)
#         self.fields['search_term'].label = 'اسم الموظف أو رقم العامل'




# class UploadImageForm(forms.ModelForm):
#     class Meta:
#         model = None
#         fields = ['image']

#     def __init__(self, *args, **kwargs):
#         super().__init__(*args, **kwargs)
#         self.fields['image'].widget = forms.ClearableFileInput(attrs={'multiple': True})
