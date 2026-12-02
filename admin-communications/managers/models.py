from django.db import models
from docmanag.models import HellpAll
# Create your models here.

class DepartHelp(models.Model):
    id = models.IntegerField(primary_key=True)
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
        db_table = 'depart_help'

    def __str__(self):
          return str(self.help_name) 

class DragaHelp(models.Model):
        id = models.IntegerField(primary_key=True)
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
            db_table = 'draga_help'

        def __str__(self):
          return str(self.help_name_2)    

class MagalHelp(models.Model):
        id = models.IntegerField(primary_key=True)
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
            db_table = 'magal_help'         
        def __str__(self):
          return str(self.help_name) 

class types(models.Model):
    type_name=models.CharField( max_length=50)

    def __str__(self):
        return str(self.type_name)



class d_managers(models.Model):
     desc=models.CharField( max_length=50)
     d_date=models.DateField()
     d_type=models.ForeignKey('types', on_delete=models.CASCADE,blank=True, null=True)
     m_id=models.IntegerField(blank=True, null=True)


     def __str__(self):
        return str(self.desc)



class magal(models.Model):
    id=models.IntegerField(primary_key=True)
    magal_name=models.CharField( max_length=50)


    def __str__(self):
        return str(self.magal_name)



GENDER_CHOICES = (
    (1, ("ذكر")),
    (2, ("انثى"))
)
class m_managers(models.Model):
    emp_id=models.IntegerField(primary_key=True)
    name=models.CharField(max_length=2000,blank=True, null=True)
    # gender=models.IntegerField(choices=GENDER_CHOICES, default=1)               
    # bearthdate=models.DateField(blank=True, null=True)
    # end_jop=models.DateField(blank=True, null=True)
    # National_ID=models.IntegerField(blank=True, null=True)
    # job_date=models.DateField(blank=True, null=True)
    # job_titel=models.CharField(max_length=50)
    # magal=models.ForeignKey("MagalHelp",related_name='helpmagal' ,on_delete=models.CASCADE,blank=True, null=True)
    # draga=models.ForeignKey("DragaHelp", related_name='helpdraga',on_delete=models.CASCADE,unique=True,blank=True, null=True)
    # department=models.ForeignKey("DepartHelp", related_name='helpdept',on_delete=models.CASCADE,unique=True,db_column='dep_code', null=True)
    # qu=models.CharField(max_length=50,blank=True, null=True)
    # qu_from=models.CharField(max_length=50,blank=True, null=True)
    # qu_date=models.DateField( auto_now=False, auto_now_add=False,blank=True, null=True)
    # email=models.CharField( max_length=50,blank=True, null=True)
    # tel1=models.IntegerField(blank=True, null=True)
    # tel2=models.IntegerField(blank=True, null=True)
    # fax=models.IntegerField(blank=True, null=True)
    # mob1=models.IntegerField(blank=True, null=True)
    # mob2=models.IntegerField(blank=True, null=True)
    # de_managers=models.ForeignKey('d_managers',on_delete=models.CASCADE,blank=True, null=True)
    # #de_managers=models.ManyToManyField('d_managers',blank=True, null=True)
    


    def __str__(self):
        return str(self.name)



class ReportSecret2021(models.Model):
    gha = models.CharField(max_length=200, blank=True, null=True)
    gha_or = models.DecimalField(max_digits=18, decimal_places=2, blank=True, null=True)
    mg = models.CharField(max_length=200, blank=True, null=True)
    mg_or = models.DecimalField(max_digits=18, decimal_places=2, blank=True, null=True)
    dr = models.CharField(max_length=200, blank=True, null=True)
    dr_or = models.DecimalField(max_digits=18, decimal_places=2, blank=True, null=True)
    note = models.TextField(blank=True, null=True)
    takder = models.CharField(max_length=200, blank=True, null=True)
    v_bouns = models.FloatField(blank=True, null=True)
    emptid = models.BigIntegerField(db_column='Emptid')  # Field name made lowercase.
    empname = models.CharField(max_length=50, blank=True, null=True)
    num_mgal = models.IntegerField(db_column='Num_Mgal', blank=True, null=True)  # Field name made lowercase.
    num_drga = models.IntegerField(blank=True, null=True)
    ordee_desc = models.IntegerField(blank=True, null=True)
    id_order = models.IntegerField()
    file_no = models.IntegerField(db_column='FILE_NO', blank=True, null=True)  # Field name made lowercase.

    class Meta:
        managed = False  # Created from a view. Don't remove.
        db_table = 'report_secret_2021'        