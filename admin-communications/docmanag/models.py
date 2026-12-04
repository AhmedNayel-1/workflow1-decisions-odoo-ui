from django.db import models
from django.db.models import functions as _fn  # noqa
from django.db.models.fields import AutoField
from django.conf import settings
from django.db.models.signals import post_save
import json
# Create your models here.


class HellpAll(models.Model):
    id = models.AutoField(primary_key=True)
    help_name = models.CharField(max_length=200, blank=True, null=True)
    help_name_2 = models.CharField(max_length=200, blank=True, null=True)
    catogry = models.IntegerField(blank=True, null=True)
    oorder = models.DecimalField(max_digits=18, decimal_places=2, blank=True, null=True)
    catogry_type = models.IntegerField(blank=True, null=True)
    dept = models.IntegerField(blank=True, null=True)
    id_help_old = models.IntegerField(blank=True, null=True)
    g = models.IntegerField(blank=True, null=True)
    tax_n = models.DecimalField(db_column='TAX_N', max_digits=2, decimal_places=2, blank=True, null=True)  # Field name made lowercase.
    help_name_3 = models.CharField(max_length=100, blank=True, null=True)
    help_name_4 = models.CharField(max_length=100, blank=True, null=True)
    drugs = models.DecimalField(max_digits=2, decimal_places=2, blank=True, null=True)
    help_name_5 = models.CharField(max_length=100, blank=True, null=True)
    help_name_6 = models.CharField(max_length=100, blank=True, null=True)
    fgroup_g = models.IntegerField(blank=True, null=True)
    id_kind_move = models.IntegerField(db_column='Id_Kind_Move', blank=True, null=True)  # Field name made lowercase.

    class Meta:
        managed = False  # Created from a view. Don't remove.
        db_table = 'hellp_all'
    def __str__(self):
        return str(self.help_name)

class VSearch(models.Model):
    id = models.BigIntegerField(primary_key=True)
    empname = models.CharField(max_length=50, blank=True, null=True)
    jobname = models.CharField(max_length=150, blank=True, null=True)
    mgal = models.CharField(max_length=200, blank=True, null=True)
    drga = models.CharField(max_length=200, blank=True, null=True)
    departments = models.CharField(max_length=200, blank=True, null=True)
    stut_alpha_m = models.FloatField(blank=True, null=True)
    num_drga = models.IntegerField(blank=True, null=True)
    num_mgal = models.IntegerField(db_column='Num_Mgal', blank=True, null=True)  # Field name made lowercase.
    sector = models.IntegerField(blank=True, null=True)
    deparments_code = models.IntegerField(blank=True, null=True)
    kind = models.IntegerField(blank=True, null=True)
    ordee_desc = models.IntegerField(blank=True, null=True)
    kind_text = models.CharField(max_length=200, blank=True, null=True)
    date1= models.DateTimeField(blank=True, null=True)
    last_drga=models.DateTimeField(blank=True, null=True)
    class Meta:
        managed = False  # Created from a view. Don't remove.
        db_table = 'v_search'


class emp_resevers(models.Model):
    RseverName=models.CharField(max_length=50)


class EmpReservers(models.Model):
    reserver_id = models.AutoField(primary_key=True)
    id = models.ForeignKey( 'OrdersPost',  on_delete=models.CASCADE,db_column='Id')   # Field name made lowercase.
    reserver_name = models.CharField(max_length=50, blank=True, null=True)
    #reserver_name = models.ForeignKey( User,  on_delete=models.CASCADE,blank=True, null=True,related_name="resev_name")
    reserver_department = models.CharField(max_length=10, blank=True, null=True)
    reserved_data = models.DateTimeField(blank=True, null=True)
    user_re = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, blank=True, null=True)
    done=models.IntegerField(blank=True, null=True)
    class Meta:
        managed = False
        db_table = 'emp_reservers'
#جدول توزيع المهام 
class DistributionTable(models.Model):
    field = models.CharField(max_length=100)  # المجال
    level = models.CharField(max_length=100)            # الدرجة/الرتبة
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)  # الموظف المسؤول

    def __str__(self):
        return f"{self.field} - Level {self.level} -> {self.user.username}"


class OrderDetails(models.Model):
    idorder_details = models.AutoField(db_column='Idorder_details', primary_key=True)  # Field name made lowercase.
    id = models.ForeignKey( 'OrdersPost',related_name='orderpostr',  on_delete=models.CASCADE,db_column='Id')  # Field name made lowercase.
    code_order = models.CharField(db_column='Code_Order', max_length=50, blank=True, null=True)  # Field name made lowercase.
    date_order = models.DateTimeField(db_column='Date_Order', blank=True, null=True)  # Field name made lowercase.
    #emptid = models.ForeignKey( 'VSearch',  on_delete=models.CASCADE,db_column='Emptid')  # Field name made lowercase.
    emptid = models.IntegerField(db_column='Emptid', blank=True, null=True) 
    emp_name = models.CharField(db_column='Emp_Name', max_length=50, blank=True, null=True)  # Field name made lowercase.
    job_name = models.CharField(db_column='Job_Name', max_length=150, blank=True, null=True)  # Field name made lowercase.
    num_drga = models.IntegerField(db_column='Num_Drga', blank=True, null=True)  # Field name made lowercase.
    num_drga_text = models.CharField(db_column='Num_Drga_Text', max_length=200, blank=True, null=True)  # Field name made lowercase.
    num_mgal = models.IntegerField(db_column='Num_Mgal', blank=True, null=True)  # Field name made lowercase.
    num_mgal_text = models.CharField(db_column='Num_Mgal_Text', max_length=200, blank=True, null=True)  # Field name made lowercase.
    department = models.IntegerField(db_column='Department', blank=True, null=True)  # Field name made lowercase.
    department_text = models.CharField(db_column='Department_Text', max_length=200, blank=True, null=True)  # Field name made lowercase.
    sector = models.IntegerField(db_column='Sector', blank=True, null=True)  # Field name made lowercase.
    sector_text = models.CharField(db_column='Sector_Text', max_length=50, blank=True, null=True)  # Field name made lowercase.
    id_stus = models.IntegerField(db_column='Id_Stus', blank=True, null=True)  # Field name made lowercase.
    stuts_text = models.CharField(db_column='Stuts_Text', max_length=50, blank=True, null=True)  # Field name made lowercase.
    note = models.CharField(db_column='Note', max_length=350, blank=True, null=True)  # Field name made lowercase.
    dateenter = models.DateTimeField(db_column='DateEnter', blank=True, null=True)  # Field name made lowercase.
    audit_1 = models.IntegerField(db_column='Audit_1', blank=True, null=True)  # Field name made lowercase.
    audit_2 = models.IntegerField(db_column='Audit_2', blank=True, null=True)  # Field name made lowercase.
    date_start = models.DateTimeField(db_column='Date_Start', blank=True, null=True)  # Field name made lowercase.
    date_end = models.DateTimeField(db_column='Date_End', blank=True, null=True)  # Field name made lowercase.
    date1 = models.DateTimeField(db_column='date1', blank=True, null=True)
    last_drga = models.DateTimeField(db_column='last_drga', blank=True, null=True)
    responsible_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='responsible_tasks')
    
    class Meta:
        managed = False
        db_table = 'order_details'

class Orderkind(models.Model):
    OrderkindName=models.CharField(max_length=50)
    myfiles = models.FileField(upload_to="")

    def __str__(self):
        return str(self.OrderkindName)


# class QararKinds(models.Model):
#      id = models.AutoField(primary_key=True)
#      old_code= models.IntegerField(blank=True, null=True)
#      catogry = models.IntegerField(blank=True, null=True)
#      help_name = models.CharField(max_length=200, blank=True, null=True) 
#      catogry_name= models.CharField(max_length=200, blank=True, null=True) 
#      fields_config = models.TextField(
#         blank=True,
#         null=True,
#         help_text="JSON مثال: {\"old_grade\": true, \"new_grade\": true, \"penalty_days\": true}"
#     )

#      def __str__(self):
#         return str(self.help_name) or "نوع قرار"

#       # خاصية ذكية ترجّع الـ JSON كـ dict بسهولة
#      @property
#      def required_fields(self):
#         if self.fields_config:
#             try:
#                 return json.loads(self.fields_config)
#             except (json.JSONDecodeError, TypeError):
#                 return {}
#         return {}

#     # عشان لو كتبت dict في الكود يتحول تلقائي لـ string
#      def save(self, *args, **kwargs):
#         if isinstance(self.fields_config, dict):
#             self.fields_config = json.dumps(self.fields_config, ensure_ascii=False)
#         super().save(*args, **kwargs)
     

import json
from django.db import models

import json
from django.db import models

class QararKinds(models.Model):
    id = models.AutoField(primary_key=True)
    old_code = models.IntegerField(blank=True, null=True)
    catogry = models.IntegerField(blank=True, null=True)
    help_name = models.CharField(max_length=200, blank=True, null=True) 
    catogry_name = models.CharField(max_length=200, blank=True, null=True) 
    
    fields_config = models.TextField(blank=True, null=True)
    subtypes_config = models.TextField(blank=True, null=True)

    def __str__(self):
        return str(self.help_name) or "نوع قرار"

    # الحقول المطلوبة
    @property
    def required_fields(self):
        if not self.fields_config:
            return {}
        try:
            raw = json.loads(self.fields_config) if isinstance(self.fields_config, str) else self.fields_config
            result = {}
            for key, config in raw.items():
                if isinstance(config, bool):
                    config = {"required": config}
                elif not isinstance(config, dict):
                    config = {"required": True}
                config['label'] = config.get('label') or key.replace('_', ' ').title()
                if key.startswith('old_'):
                    config['type'] = 'text_readonly'
                result[key] = config
            return result
        except:
            return {}

    # الأنواع الفرعية ← السطر اللي كان ناقصك!
    @property
    def subtypes_list(self):
        if not self.subtypes_config:
            return []
        try:
            data = json.loads(self.subtypes_config) if isinstance(self.subtypes_config, str) else self.subtypes_config
            name = self.help_name.strip() if self.help_name else ""
            return data.get(name, [])
        except:
            return []

    def save(self, *args, **kwargs):
        if isinstance(self.fields_config, (dict, list)):
            self.fields_config = json.dumps(self.fields_config, ensure_ascii=False)
        if isinstance(self.subtypes_config, (dict, list)):
            self.subtypes_config = json.dumps(self.subtypes_config, ensure_ascii=False)
        super().save(*args, **kwargs)


class OrdersPost(models.Model):
    reserved_date = models.DateTimeField(blank=True, null=True)
    order_code = models.IntegerField(blank=True, null=True)
    order_date = models.DateTimeField(blank=True, null=True)
    do_order_from_date = models.DateTimeField(blank=True, null=True)
    #order_kind = models.IntegerField(blank=True, null=True)
    order_kind = models.ForeignKey( 'orderkind',related_name='orderkind', on_delete=models.CASCADE,blank=True, null=True)
    order_note_1 = models.CharField(max_length=1000, blank=True, null=True)
    order_note_2 = models.CharField(max_length=1000, blank=True, null=True)
    efect_tarkea = models.BooleanField(blank=True, null=True)
    efect_tqarer = models.BooleanField(blank=True, null=True)
    efect_alwat = models.BooleanField(blank=True, null=True)
    eskat_moda = models.BooleanField(blank=True, null=True)
    efect_1 = models.BooleanField(blank=True, null=True)
    efect_2 = models.BooleanField(blank=True, null=True)
    efect_3 = models.BooleanField(blank=True, null=True)
    #id_help = models.IntegerField(blank=True, null=True)help_name
    #id_help= models.ForeignKey(HellpAll, db_column='Id_Help',on_delete=models.CASCADE, blank=True, null=True)
    id_help = models.ForeignKey('QararKinds', db_column='Id_Help', on_delete=models.CASCADE, blank=True, null=True)
    sector =models.IntegerField(blank=True, null=True)
    numbering_year = models.IntegerField(blank=True, null=True)
    numbering_kind = models.IntegerField(blank=True, null=True)  # 1 = ميلادية، 2 = مالية، فارغ = ميلادية (قديم)
    confidentiality = models.ForeignKey('core.ConfidentialityLevel', db_column='confidentiality_id', db_constraint=False,
                                        on_delete=models.SET_NULL, blank=True, null=True, related_name='+')
    created_by_id = models.IntegerField(blank=True, null=True)
    #myfiles = models.ForeignKey(HellpAll, db_column='Id_Help',on_delete=models.CASCADE, blank=True, null=True)

    @property
    def classification_label(self):
        from .classification import label
        return label(self)

    class Meta:
        managed = False
        db_table = 'orders_post'

class uploadfile(models.Model):
    files  =  models.FileField(upload_to='documents/')
    #files  =  models.FileField(upload_to=lambda instance, filename: 'documents/images/{0}/{1}'.format(instance.order.order_code, filename))
    order  =  models.ForeignKey('OrdersPost',related_name='file',on_delete=models.CASCADE, blank=True, null=True)
    is_hidden = models.BooleanField(default=False)   # حذف ناعم: الملف يبقى على الخادم ويمكن استعادته
    hidden_at = models.DateTimeField(blank=True, null=True)
    sort_pos = models.IntegerField(blank=True, null=True)   # مكان العرض: الملف البديل يأخذ مكان الملف المحذوف

    class Meta:
        ordering = [_fn.Coalesce('sort_pos', 'id'), 'id']

    def __str__(self):
        return str(self.order) 

class uploadfile_record(models.Model):
    files  =  models.FileField(upload_to='record/')
    #files  =  models.FileField(upload_to=lambda instance, filename: 'documents/images/{0}/{1}'.format(instance.order.order_code, filename))
    emp    =    models.IntegerField(blank=True, null=True)
    
    def __str__(self):
        return str(self.emp)         

class AllAllData(models.Model):
    id = models.IntegerField(primary_key=True)
    order_code = models.IntegerField(blank=True, null=True)
    order_date = models.DateTimeField(blank=True, null=True)
    do_order_from_date = models.DateTimeField(blank=True, null=True)
    order_note_1 = models.CharField(max_length=1000, blank=True, null=True)
    efect_tarkea = models.IntegerField(blank=True, null=True)
    efect_tqarer = models.IntegerField(blank=True, null=True)
    efect_alwat = models.IntegerField(blank=True, null=True)
    eskat_moda = models.IntegerField(blank=True, null=True)
    id_help = models.IntegerField(blank=True, null=True)
    help_name = models.CharField(max_length=200, blank=True, null=True)
    emptid = models.BigIntegerField(db_column='Emptid', blank=True, null=True)  # Field name made lowercase.
    user_re_id = models.IntegerField(blank=True, null=True)
    expr1 = models.IntegerField(db_column='Expr1', blank=True, null=True)  # Field name made lowercase.
    reserver_name = models.CharField(max_length=50, blank=True, null=True)
    first_name = models.CharField(max_length=30)

    class Meta:
        managed = False  # Created from a view. Don't remove.
        db_table = 'all_all_data'   


class OrderPostView(models.Model):
    id = models.IntegerField(primary_key=True)
    reserved_date = models.DateTimeField(blank=True, null=True)
    order_code = models.IntegerField(blank=True, null=True)
    order_date = models.DateTimeField(blank=True, null=True)
    do_order_from_date = models.DateTimeField(blank=True, null=True)
    order_kind = models.IntegerField(blank=True, null=True)
    order_note_1 = models.CharField(max_length=1000, blank=True, null=True)
    order_note_2 = models.CharField(max_length=1000, blank=True, null=True)
    efect_tarkea = models.IntegerField(blank=True, null=True)
    efect_tqarer = models.IntegerField(blank=True, null=True)
    efect_alwat = models.IntegerField(blank=True, null=True)
    eskat_moda = models.IntegerField(blank=True, null=True)
    efect_1 = models.IntegerField(blank=True, null=True)
    efect_2 = models.IntegerField(blank=True, null=True)
    efect_3 = models.IntegerField(blank=True, null=True)
    id_help = models.IntegerField(blank=True, null=True)
    detils = models.IntegerField()
    resev_user = models.IntegerField()

    class Meta:
        managed = False  # Created from a view. Don't remove.
        db_table = 'order_post_view' 



class EmpData(models.Model):
    id_auto = models.AutoField(db_column='Id_Auto',primary_key=True)  # Field name made lowercase.
    id_budget = models.IntegerField(db_column='Id_Budget', blank=True, null=True)  # Field name made lowercase.
    emptid = models.BigIntegerField(db_column='Emptid')  # Field name made lowercase.
    emp_name = models.CharField(db_column='Emp_Name', max_length=50, blank=True, null=True)  # Field name made lowercase.
    job_name = models.CharField(db_column='Job_Name', max_length=150, blank=True, null=True)  # Field name made lowercase.
    kind = models.IntegerField(blank=True, null=True)
    ordee_desc = models.IntegerField(db_column='Ordee_Desc', blank=True, null=True)  # Field name made lowercase.
    kind_text = models.CharField(db_column='kind_Text', max_length=200, blank=True, null=True)  # Field name made lowercase.
    num_drga = models.IntegerField(db_column='Num_Drga', blank=True, null=True)  # Field name made lowercase.
    num_drga_text = models.CharField(db_column='Num_Drga_Text', max_length=200, blank=True, null=True)  # Field name made lowercase.
    num_mgal = models.IntegerField(db_column='Num_Mgal', blank=True, null=True)  # Field name made lowercase.
    num_mgal_text = models.CharField(db_column='Num_Mgal_Text', max_length=200, blank=True, null=True)  # Field name made lowercase.
    department = models.IntegerField(db_column='Department', blank=True, null=True)  # Field name made lowercase.
    department_text = models.CharField(db_column='Department_Text', max_length=200, blank=True, null=True)  # Field name made lowercase.
    sector = models.IntegerField(db_column='Sector', blank=True, null=True)  # Field name made lowercase.
    sector_text = models.CharField(db_column='Sector_Text', max_length=50, blank=True, null=True)  # Field name made lowercase.
    id_stus = models.IntegerField(db_column='Id_Stus', blank=True, null=True)  # Field name made lowercase.
    stuts_text = models.CharField(db_column='Stuts_Text', max_length=150, blank=True, null=True)  # Field name made lowercase.
    expr1 = models.IntegerField(db_column='Expr1', blank=True, null=True)  # Field name made lowercase.

    class Meta:
        managed = False
        db_table = 'emp_data'        


    def add_to_emp(sender,**kwargs):

       created = kwargs['created']
       update_fields = kwargs['update_fields']
       instance = kwargs['instance']
       
       if created or update_fields :

        add_user = EmpData(
            emptid = instance.emptid,
            emp_name = instance.empname,
            job_name = instance.jobname,
            kind = instance.kind,
            ordee_desc = instance.ordee_desc,
            kind_text = instance.kind_text,
            num_drga = instance.num_drga,
            num_drga_text = instance.drga,
            num_mgal = instance.num_mgal,
            num_mgal_text = instance.mgal,
            department = instance.deparments_code,
            department_text = instance.departments,
            sector = instance.sector,
            #sector_text = instance.emptid,
            #id_stus = instance.emptid,
            #stuts_text = instance.emptid,
            #expr1 = instance.emptid,
                        
            
            )
        add_user.save()
    # removed: VSearch is a read-only SQL view, saving it was never valid (signal referenced a missing field)

class Alldataforuser(models.Model):
    order_code = models.IntegerField(blank=True, null=True)
    order_date = models.DateTimeField(blank=True, null=True)
    do_order_from_date = models.DateTimeField(blank=True, null=True)
    order_note_1 = models.CharField(max_length=1000, blank=True, null=True)
    efect_tarkea = models.IntegerField(blank=True, null=True)
    efect_tqarer = models.IntegerField(blank=True, null=True)
    efect_alwat = models.IntegerField(blank=True, null=True)
    eskat_moda = models.IntegerField(blank=True, null=True)
    id_help = models.IntegerField(blank=True, null=True)
    help_name = models.CharField(max_length=200, blank=True, null=True)
    id = models.IntegerField(primary_key=True)
    user_re_id = models.IntegerField(blank=True, null=True)
    expr1 = models.IntegerField(db_column='Expr1', blank=True, null=True)  # Field name made lowercase.
    reserver_name = models.CharField(max_length=50, blank=True, null=True)
    first_name = models.CharField(max_length=30, blank=True, null=True)
    done=models.IntegerField(blank=True, null=True)
    reserved_date=models.DateTimeField(blank=True, null=True)
    class Meta:
        managed = False  # Created from a view. Don't remove.
        db_table = 'AllDataForUser'

class Empqrarat(models.Model):
    id = models.IntegerField(db_column='Id',primary_key=True)
    order_code = models.IntegerField(blank=True, null=True)
    order_date = models.DateTimeField(blank=True, null=True)
    do_order_from_date = models.DateTimeField(blank=True, null=True)
    order_note_1 = models.CharField(max_length=1000, blank=True, null=True)
    efect_tarkea = models.IntegerField(blank=True, null=True)
    efect_tqarer = models.IntegerField(blank=True, null=True)
    efect_alwat = models.IntegerField(blank=True, null=True)
    eskat_moda = models.IntegerField(blank=True, null=True)
    id_help = models.IntegerField(blank=True, null=True)
    help_name = models.CharField(max_length=200, blank=True, null=True)
    emptid = models.BigIntegerField(db_column='Emptid', blank=True, null=True)  # Field name made lowercase.
    emp_name = models.CharField(db_column='Emp_Name', max_length=50, blank=True, null=True)  # Field name made lowercase.
    job_name = models.CharField(db_column='Job_Name', max_length=150, blank=True, null=True)  # Field name made lowercase.
    num_drga_text = models.CharField(db_column='Num_Drga_Text', max_length=200, blank=True, null=True)  # Field name made lowercase.
    num_mgal_text = models.CharField(db_column='Num_Mgal_Text', max_length=200, blank=True, null=True)  # Field name made lowercase.
    department_text = models.CharField(db_column='Department_Text', max_length=200, blank=True, null=True)  # Field name made lowercase.
    sector_text = models.CharField(db_column='Sector_Text', max_length=50, blank=True, null=True)  # Field name made lowercase.
    stuts_text = models.CharField(db_column='Stuts_Text', max_length=50, blank=True, null=True)  # Field name made lowercase.
    last_drga = models.DateTimeField(blank=True, null=True)

    class Meta:
        managed = False  # Created from a view. Don't remove.
        db_table = 'EmpQrarat'



class NotReseved(models.Model):
    id = models.IntegerField(db_column='Id',primary_key=True)  # Field name made lowercase.
    order_code = models.IntegerField(blank=True, null=True)
    emp_resevers = models.IntegerField(blank=True, null=True)  
    order_date = models.DateTimeField(blank=True, null=True)
    order_note_1 = models.CharField(max_length=1000, blank=True, null=True)
    reserver_name = models.CharField(max_length=50, blank=True, null=True)
    user_re_id = models.IntegerField(blank=True, null=True)
    done = models.IntegerField(blank=True, null=True)
    reserved_data = models.DateTimeField(blank=True, null=True)

    class Meta:
        managed = False  # Created from a view. Don't remove.
        db_table = 'Not_reseved'


class CountUsersNotReseved(models.Model):
    id = models.IntegerField(db_column='Id',primary_key=True)
    cou = models.IntegerField(blank=True, null=True)
    first_name = models.CharField(max_length=30)
    

    class Meta:
        managed = False  # Created from a view. Don't remove.
        db_table = 'count_users_not_reseved'







class Employee(models.Model):
    emp_id = models.IntegerField(primary_key=True)
    empname = models.CharField(max_length=50)
    mgal = models.CharField(max_length=50)
    drag = models.CharField(max_length=50)
    jobname = models.CharField(max_length=50)

    def __str__(self):
        return self.empname




class Record(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE)
    image = models.ImageField(upload_to='records/')        


 




class docKinds(models.Model):    
    id = models.AutoField(primary_key=True)
    Doc_help_name = models.CharField(max_length=200, blank=True, null=True) 



class EmpFullData(models.Model):
    id = models.BigIntegerField(primary_key=True)#رقم العامل
    empname = models.CharField(max_length=50, blank=True, null=True)#اسم العامل
    jobname = models.CharField(max_length=150, blank=True, null=True)#الوظيفه
    mgal = models.CharField(max_length=200, blank=True, null=True)#المجال
    drga = models.CharField(max_length=200, blank=True, null=True)#الدرجه
    departments = models.CharField(max_length=200, blank=True, null=True)#الجهه
    num_drga = models.IntegerField(blank=True, null=True)#كود الدرجه
    num_mgal = models.IntegerField(db_column='Num_Mgal', blank=True, null=True)#كود المجال  # Field name made lowercase.
    sector = models.IntegerField(blank=True, null=True)#القطاع
    deparments_code = models.IntegerField(blank=True, null=True)#كود الجهه
    kind = models.IntegerField(blank=True, null=True)#كود النوع
    ordee_desc = models.IntegerField(blank=True, null=True)#ترتيب الاقدميه
    kind_text = models.CharField(max_length=200, blank=True, null=True)#الوع
    last_drga = models.DateTimeField(blank=True, null=True)#تاريخ اخر درجه
    code_sarf = models.IntegerField(db_column='CODE_SARF', blank=True, null=True)#كود الصرف  # Field name made lowercase.
    file_no = models.IntegerField(db_column='FILE_NO', blank=True, null=True)#رقم ملف الخدمه  # Field name made lowercase.
    adge = models.IntegerField(db_column='Adge', blank=True, null=True)#السن  # Field name made lowercase.
    asasi = models.DecimalField(max_digits=38, decimal_places=2, blank=True, null=True)#المرتب الاساسى (الصرف)
    qwmee = models.CharField(max_length=14, blank=True, null=True)#الرقم القومى
    date_job = models.DateTimeField(blank=True, null=True)#تاريخ دخول الخدمه
    date1 = models.DateTimeField(blank=True, null=True)#تاريخ العيين المؤقت
    date2 = models.DateTimeField(blank=True, null=True)#تاريخ التعيين الدائم
    date3 = models.DateTimeField(blank=True, null=True)#تاريخ التجنيد
    date4 = models.DateTimeField(blank=True, null=True)#تاريخ الخبره العمليه
    date7 = models.DateTimeField(blank=True, null=True)
    ddd = models.DateTimeField(blank=True, null=True)#تاريخ المؤهل
    graduate_name = models.CharField(db_column='Graduate_Name', max_length=150, blank=True, null=True)# دراسات المؤهل   # Field name made lowercase.
    graduate_date = models.DateTimeField(db_column='Graduate_Date', blank=True, null=True)#تاريخ المؤهل دراسات  # Field name made lowercase.
    quilty_ssrq = models.IntegerField(db_column='quilty_ssRq', blank=True, null=True)#المؤهل  # Field name made lowercase.
    marita_stusttext = models.CharField(db_column='Marita_StustText', max_length=200, blank=True, null=True) #الحاله الاجتماعيه # Field name made lowercase.
    addres = models.CharField(max_length=605, blank=True, null=True)#العنوان
    graduate_basic = models.CharField(db_column='Graduate_basic', max_length=200, blank=True, null=True)#المؤهل المعين به  # Field name made lowercase.
    q_date = models.DateTimeField(db_column='Q_Date', blank=True, null=True) # تاريخ المؤهل # Field name made lowercase.
    date_tswia = models.DateTimeField(blank=True, null=True) #تاريخ التسويه
    graduate_kind = models.CharField(db_column='Graduate_kind', max_length=200, blank=True, null=True)#المستولى التعليمى  # Field name made lowercase.
    graduate_after_tisweat = models.CharField(db_column='Graduate_after_tisweat', max_length=200, blank=True, null=True) #تاريخ الدرجه بعد تسويه المؤهل # Field name made lowercase.
    mobile2 = models.CharField(db_column='Mobile2', max_length=11, blank=True, null=True)#رقم الموبايل  # Field name made lowercase.
    work_years = models.IntegerField(blank=True, null=True)#عدد سنوات الخدمه 
    stut_alpha_m = models.FloatField(blank=True, null=True)#الحاله فى الصرف
    countdayf = models.CharField(db_column='CountDayF', max_length=150, blank=True, null=True) #اجمالى الاجازات # Field name made lowercase.
    countayamefaf = models.CharField(db_column='CountAyamEfaF', max_length=150, blank=True, null=True)#اجمالى المده من تاريخ اخر درجه  # Field name made lowercase.
    ayamnailf = models.CharField(db_column='AyamNailF', max_length=150, blank=True, null=True)  # Field name made lowercase.
    countday = models.IntegerField(db_column='CountDay', blank=True, null=True)  # Field name made lowercase.
    ayamnail = models.IntegerField(db_column='AyamNail', blank=True, null=True)#صافى المده   # Field name made lowercase.
    agzatall = models.TextField(db_column='AgzatAll', blank=True, null=True)  # Field name made lowercase.
    drga_taqtir_first = models.FloatField(db_column='Drga_Taqtir_First', blank=True, null=True)  # Field name made lowercase.
    taqtir_first = models.CharField(db_column='Taqtir_First', max_length=200, blank=True, null=True)#تقرير1  # Field name made lowercase.
    drga_taqtir_second = models.FloatField(db_column='Drga_Taqtir_Second', blank=True, null=True) # # Field name made lowercase.
    taqtir_second = models.CharField(db_column='Taqtir_Second', max_length=200, blank=True, null=True)# تقرير2 # Field name made lowercase.
    countayamefa = models.IntegerField(db_column='CountAyamEfa', blank=True, null=True)  # Field name made lowercase.
    job_name_to = models.CharField(db_column='Job_Name_To', max_length=150, blank=True, null=True)#الوظيفه المرقى ليها  # Field name made lowercase.
    ordee_descnew = models.IntegerField(db_column='ordee_descNew', blank=True, null=True) #الاقداميه # Field name made lowercase.

    class Meta:
        managed = False  # Created from a view. Don't remove.
        db_table = 'Emp_Full_Data'



from django.db import models
from django.conf import settings


"""
    نموذج يمثل مستند في قسم التسويات.
    
    الخصائص:
        document_type (str): نوع المستند (وارد أو صادر).
        document_category (str): تصنيف المستند (خطاب، مذكرة، لجنة، إلخ).
        document_description (str): وصف تفصيلي للمستند.
        employee_name (str): اسم الموظف المتعلق بالمستند.
        hr_staff (User): موظف الموارد البشرية المسؤول عن المستند.
        department (str): الجهة الوارد منها المستند في حالة الوارد أو الجهة المرسل إليها في حالة الصادر.
        action (str): الإجراء المتخذ على المستند (في انتظار الرد، حفظ، حفظ مع ملاحظات).
        status (str): حالة المستند (مفتوح أو مغلق).
        related_document (Document): مستند ذو صلة، إذا كان موجودًا.
        created_by (User): المستخدم الذي قام بإدخال المستند.
        created_at (datetime): تاريخ ووقت إنشاء المستند.
        updated_at (datetime): تاريخ ووقت آخر تحديث للمستند.
        document_number (str): رقم المستند الفريد.
        document_date (date): تاريخ المستند.
        document_image (ImageField): صورة اختيارية للمستند.
        ==========================================================
        Document: يحتوي الآن على جميع الحقول بما في ذلك تصنيف المستند، رقم المستند، تاريخ المستند، اسم المستند، اسم الموظف، موظف الموارد البشرية، الجهة الوارد منها (يمكن أن تكون فارغة في حالة المستند الصادر)، الإجراء، حالة المستند، والمستند المرتبط إذا وجد.
        حقل source_department يمكن أن يكون فارغًا أو يحتوي على قيمة بناءً على نوع المستند (وارد أو صادر).
        دالة save تقوم بتحديد حالة المستند بناءً على الإجراء المتخذ.
        DocumentFile: يحتوي على الملفات المرتبطة بكل مستند. يمكن أن يكون لكل مستند ملفات متعددة مرتبطة به.
    """

# الخيارات الممكنة لحالة المستند بناءً على الإجراء
STATUS_CHOICES = [
    ('open', 'مفتوح'),
    ('closed', 'مغلق'),
]

# الخيارات الممكنة للإجراء على المستند
ACTION_CHOICES = [
    ('awaiting_response', 'في انتظار رد'),
    ('document_saved', 'حفظ المستند'),
    ('add_notes_and_save', 'إضافة ملاحظات وحفظ'),
]

# نموذج للمستندات
class Document(models.Model):
    DOCUMENT_TYPE_CHOICES = [
        ('incoming', 'وارد'),
        ('outgoing', 'صادر'),
    ]

    # الخيارات الممكنة لحالة المستند بناءً على الإجراء
    STATUS_CHOICES = [
        ('open', 'مفتوح'),
        ('closed', 'مغلق'),
    ]

    # الخيارات الممكنة للإجراء على المستند
    ACTION_CHOICES = [
        ('awaiting_response', 'في انتظار رد'),
        ('document_saved', 'حفظ المستند'),
        ('add_notes_and_save', 'إضافة ملاحظات وحفظ'),
    ]
    
    document_type = models.CharField(max_length=10, choices=DOCUMENT_TYPE_CHOICES, verbose_name="تصنيف المستند")
    document_number = models.CharField(max_length=50, verbose_name="رقم المستند")
    document_date = models.DateField(verbose_name="تاريخ المستند")
    document_name = models.CharField(max_length=255, verbose_name="اسم المستند")
    employee_name = models.CharField(max_length=255, blank=True, null=True ,verbose_name="اسم الموظف")
    hr_staff = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, blank=True, null=True, related_name="archive_documents", verbose_name="موظف الموارد البشرية")
    source_department = models.CharField(max_length=255, verbose_name="الجهة الوارد منها", blank=True, null=True)
    destination_department = models.CharField(max_length=255, verbose_name="الجهه المرسل اليها", blank=True, null=True)
    action = models.CharField(max_length=20, choices=ACTION_CHOICES, verbose_name="الإجراء")
    status = models.CharField(max_length=6, choices=STATUS_CHOICES, verbose_name="حالة المستند")
    related_document = models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL, verbose_name="المستند المرتبط")
    is_new = models.BooleanField(default=True, verbose_name="مستند جديد")
    document_file = models.FileField(upload_to='documents/', blank=True, null=True, verbose_name="ملف المستند")
    def save(self, *args, **kwargs):
        # تحديد حالة المستند بناءً على الإجراء
        if self.action == 'awaiting_response':
            self.status = 'open'
        else:
            self.status = 'closed'
        super(Document, self).save(*args, **kwargs)

    def __str__(self):
        return self.document_name

# نموذج للملفات المرتبطة بالمستند
class DocumentFile(models.Model):
    document = models.ForeignKey(Document, related_name='files', on_delete=models.CASCADE, verbose_name="المستند")
    file = models.FileField(upload_to='documents/', verbose_name="الملف")

    def __str__(self):
        return f"{self.document.document_name} - {self.file.name}"

class DocumentEmployee(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE)

    def __str__(self):
        return self.employee

class DocumentHRStaff(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE)
    hr_staff = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="archive_document_staff")

    def __str__(self):
        return self.hr_staff

class TabTadrg(models.Model):
    id_tadrg = models.AutoField(primary_key=True)
    id_t_606 = models.IntegerField(blank=True, null=True)
    id_emp = models.BigIntegerField(blank=True, null=True)
    date_datarg = models.DateTimeField(blank=True, null=True)
    valuemoratb = models.DecimalField(max_digits=18, decimal_places=2, blank=True, null=True)
    sarary = models.DecimalField(max_digits=18, decimal_places=2, blank=True, null=True)
    valuealwa = models.DecimalField(max_digits=18, decimal_places=2, blank=True, null=True)
    sumalwad = models.DecimalField(max_digits=18, decimal_places=2, blank=True, null=True)
    alwa_year = models.DecimalField(max_digits=18, decimal_places=2, blank=True, null=True)
    description = models.CharField(max_length=50, blank=True, null=True)
    id_alwa = models.IntegerField(blank=True, null=True)
    est = models.IntegerField(blank=True, null=True)
    id_order = models.IntegerField(blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'tab_tadrg'

class HrTabtadrgOnetadrgView(models.Model):
    id_tadrg = models.IntegerField(primary_key=True)
    id_t_606 = models.IntegerField(blank=True, null=True)
    id_emp = models.BigIntegerField(blank=True, null=True)
    date_datarg = models.DateTimeField(blank=True, null=True)
    valuemoratb = models.DecimalField(max_digits=18, decimal_places=2, blank=True, null=True)
    sarary = models.DecimalField(max_digits=18, decimal_places=2, blank=True, null=True)
    valuealwa = models.DecimalField(max_digits=18, decimal_places=2, blank=True, null=True)
    sumalwad = models.DecimalField(max_digits=18, decimal_places=2, blank=True, null=True)
    alwa_year = models.DecimalField(max_digits=18, decimal_places=2, blank=True, null=True)
    description = models.CharField(max_length=50, blank=True, null=True)
    id_alwa = models.IntegerField(blank=True, null=True)
    est = models.IntegerField(blank=True, null=True)
    id_order = models.IntegerField(blank=True, null=True)

    class Meta:
        managed = False  # Created from a view. Don't remove.
        db_table = 'HR_TabTadrg_OneTadrg_view'        





class Department(models.Model):
    Deptl_Code = models.IntegerField(primary_key=True)  # لو ده الـ PK عندك
    Dept_Text = models.CharField(max_length=200, null=True, blank=True)
    oorder = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    Code_Per = models.IntegerField()
    Sector = models.IntegerField(null=True, blank=True)
    Dept_Level = models.IntegerField(null=True, blank=True)
    Lattel_Title = models.CharField(max_length=350, null=True, blank=True)
    NO_Tel = models.CharField(max_length=50, null=True, blank=True)
    Manger_Emptid = models.BigIntegerField(null=True, blank=True)
    Admin_Emptid = models.BigIntegerField(null=True, blank=True)
    Admin_Tel = models.CharField(max_length=50, null=True, blank=True)
    Tel_Mobile = models.CharField(max_length=50, null=True, blank=True)
    Fax = models.CharField(max_length=50, null=True, blank=True)
    Email = models.CharField(max_length=50, null=True, blank=True)
    Date_Greated = models.DateTimeField(null=True, blank=True)
    Note = models.CharField(max_length=500, null=True, blank=True)
    Adress = models.CharField(max_length=500, null=True, blank=True)
    Flag_For_Tsweat = models.IntegerField(null=True, blank=True)

    class Meta:
        managed = False                     # دجانجو مش هيعمل أو يعدل الجدول
        db_table = 'Department'             # اسم الجدول في SQL Server

    def __str__(self):
        return self.Dept_Text or str(self.Dept_Text)



class ExecutorFavorite(models.Model):
    """مفضلة المنفذين: لكل مستخدم قائمته الخاصة من المنفذين المسؤولين عن الاستلام."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="executor_favorites")
    target = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("owner", "target")
        db_table = "archive_executor_favorite"



class ExecutorGroup(models.Model):
    """مجموعة منفذين باسم يختاره المستخدم (تخص صاحبها فقط). الأعضاء مستخدمون يُحفظون وقت الإنشاء."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="executor_groups")
    name = models.CharField(max_length=80)
    members = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="+", blank=True)
    units = models.ManyToManyField("organization.OrgUnit", related_name="+", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("owner", "name")
        db_table = "archive_executor_group"


class OrderEditLog(models.Model):
    """سجل تعديل القرار: من عدّل ومتى، وكل حقل تغير بقيمته قبل وبعد (changes قائمة JSON)."""
    order_id_ref = models.IntegerField(db_index=True)
    editor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    editor_name = models.CharField(max_length=80, blank=True, default="")
    edited_at = models.DateTimeField(auto_now_add=True)
    after_receipt = models.BooleanField(default=False)
    changes = models.JSONField(default=list)

    class Meta:
        db_table = "archive_order_edit_log"
        ordering = ["-edited_at", "-id"]


class NumberingSetting(models.Model):
    """سنة ترقيم القرارات الحالية (صف واحد). تُغيَّر من الإدارة فقط."""
    kind = models.IntegerField("نوع السنة", default=1)  # 1 ميلادية، 2 مالية
    year = models.IntegerField("السنة")
    updated_at = models.DateTimeField(auto_now=True)
    updated_by_id = models.IntegerField(blank=True, null=True)

    class Meta:
        verbose_name = "سنة ترقيم القرارات"
