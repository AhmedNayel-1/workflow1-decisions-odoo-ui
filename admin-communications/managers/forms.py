from django.forms import ModelForm,CheckboxInput,DateInput
from .models import m_managers,d_managers
from docmanag.models import HellpAll
#from django import forms

 
class m_managersForm(ModelForm):
    #  def __init__(self,company,*args,**kwargs):
    #     super (OrdersPostForm,self ).__init__(*args,**kwargs) # populates the post
    #     self.fields['id_help'].queryset = HellpAll.objects.filter(catogry=39).order_by('help_name')
     class Meta:
         model = m_managers
         fields = "__all__"
        #fields=['order_code','order_date','do_order_from_date','order_note_1','efect_tarkea','efect_tqarer','efect_alwat','eskat_moda','efect_1','efect_2']
         labels = {
            'name': ('الاسم'),
            'gender': ('النوع'),
            'bearthdate': ('تاريخ الميلاد'),
            'National_ID': ('الرقم القومى'),
            'job_date': ('تاريخ التعيين'),
            'magal': ('المجموعه الوظيفيه'),
            'qu': ('الموهل الدراسى'),
            'qu_from': ('الجامعه'),
            'qu_date': ('تاريخ المؤهل'),
            'email': ('الايميل'),
            'tel1': ('تليفون1'),
            'tel2': ('تليفون2'),
            'fax': ('فاكس'),
            'mob1': ('الموبايل1'),
            'mob2': ('الموبايل2'),
            'de_managers': ('تفاصيل'),
         }
        
         widgets = {
            'bearthdate': DateInput(attrs={'type': 'date'}),
            'job_date': DateInput(attrs={'type': 'date'}),
            }             

         def __init__(self, *args, **kwargs):
            super(m_managersForm, self).__init__(*args, **kwargs)
            self.fields['magal'].queryset = HellpAll.objects.filter(catogry=11)


            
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


class d_managersForm(ModelForm):
    
     class Meta:
         model = d_managers
         #fields = "__all__"       
         fields=['desc','d_date']
         widgets = {
            'd_date': DateInput(attrs={'type': 'date'}),
            
            }  