from django.db import models
from django.contrib.auth.models import User
import json


class HRExecution(models.Model):
    order_detail_id = models.BigIntegerField(db_index=True)
    emp_id = models.BigIntegerField(db_index=True)
    executed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    executed_at = models.DateTimeField(auto_now_add=True)

    # النوع الرئيسي للقرار (نص حر من الدالة/من order_post بالظبط)
    decision_type = models.CharField(
        max_length=150,
        db_index=True,
        help_text="نوع القرار الرئيسي منسوخ تلقائيًا من النظام (نقل، إجازة، جزاء، إعارة...)"
    )

    # النوع الفرعي أو التفاصيل الدقيقة (اختياري)
    decision_subtype = models.CharField(max_length=250, blank=True, db_index=True)

    # باقي الحقول زي ما اتفقنا (ثابتة ومُحسنة)
    actual_start_date = models.DateField(null=True, blank=True)
    actual_end_date = models.DateField(null=True, blank=True)

    old_grade = models.CharField(max_length=100, blank=True)
    new_grade = models.CharField(max_length=100, blank=True)
    old_department = models.CharField(max_length=300, blank=True)
    new_department = models.CharField(max_length=300, blank=True)
    old_job_title = models.CharField(max_length=300, blank=True)
    new_job_title = models.CharField(max_length=300, blank=True)

    duration_months = models.PositiveIntegerField(null=True, blank=True)
    seconded_to = models.CharField(max_length=400, blank=True)

    leave_type = models.CharField(max_length=200, blank=True)
    salary_percentage = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)

    penalty_days = models.PositiveSmallIntegerField(null=True, blank=True)
    penalty_type = models.CharField(max_length=150, blank=True)

    termination_date = models.DateField(null=True, blank=True)
    termination_reason = models.CharField(max_length=400, blank=True)

    linked_order_detail = models.BigIntegerField(null=True, blank=True)

    execution_extra = models.TextField(default='{}', blank=True)  # JSON كـ string
    effective_end_date = models.DateField(
                        "تاريخ النهاية الفعلي",
                        null=True, blank=True,
                        help_text="يُحدث تلقائيًا عند العودة أو القطع",
                    )

    budget_impact_value = models.SmallIntegerField(
                        "تأثير على الميزانية العددية",
                        choices=[(1, "+1"), (0, "0"), (-1, "-1")],
                        default=0,
                        db_index=True,
                    )

    link_type = models.CharField(
                    "نوع الربط",
                    max_length=20,
                    choices=[
                        ("CUT", "قطع"),
                        ("RETURN", "عودة"),
                        ("CANCEL", "إلغاء"),
                        ("REDUCE", "تخفيض"),
                        ("MODIFY", "تعديل"),
                    ],
                    blank=True,
                    null=True,
                )

    execution_notes = models.TextField(
                    "ملاحظات التنفيذ",
                    blank=True,
                )

    # وده الأهم: الحقل الصحيح للربط
    related_previous = models.ForeignKey(
                'self',
                on_delete=models.SET_NULL,
                null=True,
                blank=True,
                related_name='subsequent_decisions',
                db_column='related_previous_execution',   # نفس العمود القديم
                db_constraint=False,                      # لا constraint → آمن مع البيانات القديمة
            )

    created_by_id = models.PositiveIntegerField(null=True, blank=True, verbose_name="كود منفذ القرار")        
    def __str__(self):
        return f"{self.decision_type} - {self.decision_subtype or ''} - {self.emp_id}"

    class Meta:
        db_table = 'hr_execution'
        indexes = [
            models.Index(fields=['emp_id', '-executed_at']),
            models.Index(fields=['decision_type']),
            models.Index(fields=['decision_type', 'decision_subtype']),
            models.Index(fields=['actual_start_date']),
            models.Index(fields=['new_grade']),
            models.Index(fields=['new_department']),
        ]
        ordering = ['-executed_at']




# hr_decisions/models.py

class CurrentEmployeeStatus(models.Model):
    # === كل الحقول الموجودة أصلًا في الجدول القديم (بالترتيب نفسه) ===
    Id_Auto = models.AutoField(primary_key=True, verbose_name="معرف تلقائي")
    Id_Budget = models.IntegerField(null=True, blank=True, verbose_name="ميزانية")
    Emptid = models.BigIntegerField(unique=True, db_index=True, verbose_name="كود الموظف")
    Emp_Name = models.CharField(max_length=200, null=True, blank=True, verbose_name="اسم الموظف")
    BIRTHDATE = models.DateTimeField(null=True, blank=True, verbose_name="تاريخ الميلاد")
    Job_Name = models.CharField(max_length=300, null=True, blank=True, verbose_name="الوظيفة")
    kind = models.IntegerField(null=True, blank=True)
    Ordee_Desc = models.IntegerField(null=True, blank=True)
    kind_Text = models.CharField(max_length=200, null=True, blank=True)
    Num_Drga = models.IntegerField(null=True, blank=True)
    Num_Drga_Text = models.CharField(max_length=200, null=True, blank=True, verbose_name="الدرجة")
    Num_Mgal = models.IntegerField(null=True, blank=True)
    Num_Mgal_Text = models.CharField(max_length=200, null=True, blank=True)
    Department = models.IntegerField(null=True, blank=True)
    Department_Text = models.CharField(max_length=300, null=True, blank=True, verbose_name="اسم الجهة")
    Sector = models.IntegerField(null=True, blank=True)
    Sector_Text = models.CharField(max_length=100, null=True, blank=True, verbose_name="القطاع")
    Id_Stus = models.IntegerField(null=True, blank=True)
    Stuts_Text = models.CharField(max_length=150, null=True, blank=True, verbose_name="الحالة القديمة")
    CODE_SARF = models.IntegerField(null=True, blank=True)
    Graduate_after_tswya = models.CharField(max_length=200, null=True, blank=True)
    FILE_NO = models.IntegerField(null=True, blank=True)
    esdar_mrkz = models.CharField(max_length=50, null=True, blank=True)
    esdar_city = models.IntegerField(null=True, blank=True)
    rel = models.IntegerField(null=True, blank=True)
    BIRTH_mrkz = models.CharField(max_length=50, null=True, blank=True)
    esdar_date = models.DateTimeField(null=True, blank=True)
    file_no2 = models.CharField(max_length=50, null=True, blank=True)
    BIRTH_city = models.IntegerField(null=True, blank=True)
    date_job = models.DateTimeField(null=True, blank=True, verbose_name="تاريخ التعيين")
    date1 = models.DateTimeField(null=True, blank=True)
    date2 = models.DateTimeField(null=True, blank=True)
    date3 = models.DateTimeField(null=True, blank=True)
    date4 = models.DateTimeField(null=True, blank=True)
    date7 = models.DateTimeField(null=True, blank=True)
    last_drga = models.DateTimeField(null=True, blank=True)
    Graduate_kind = models.CharField(max_length=200, null=True, blank=True)
    Expr1 = models.IntegerField(null=True, blank=True)
    Mobile2 = models.CharField(max_length=11, null=True, blank=True)
    genre = models.CharField(max_length=200, null=True, blank=True)
    qwmee = models.CharField(max_length=14, null=True, blank=True)
    ddd = models.DateTimeField(null=True, blank=True)
    Graduate_Name = models.CharField(max_length=150, null=True, blank=True)
    Graduate_Date = models.DateTimeField(null=True, blank=True)
    adress = models.CharField(max_length=605, null=True, blank=True)
    Mrkz = models.CharField(max_length=50, null=True, blank=True)
    AdressCityText = models.CharField(max_length=200, null=True, blank=True)
    TAQDER = models.IntegerField(null=True, blank=True)
    BirthCityId = models.IntegerField(null=True, blank=True)
    EzdarCityId = models.CharField(max_length=200, null=True, blank=True)
    Id_AdressCity = models.IntegerField(null=True, blank=True)
    takder = models.CharField(max_length=200, null=True, blank=True)
    Graduate = models.CharField(max_length=200, null=True, blank=True)
    date_tswia = models.DateTimeField(null=True, blank=True)

    # === الحقول الجديدة اللي هنتحكم فيها من القرارات ===
    current_department = models.CharField(max_length=300, blank=True, null=True, verbose_name="الجهة الحالية (محدثة)")
    current_job_title = models.CharField(max_length=300, blank=True, null=True, verbose_name="الوظيفة الحالية (محدثة)")
    current_grade = models.CharField(max_length=100, blank=True, null=True, verbose_name="الدرجة الحالية (محدثة)")
    
    current_status = models.CharField(
        max_length=50,
        default="بالعمل",
        verbose_name="الحالة الحالية"
    )
    
    status_start_date = models.DateField(null=True, blank=True, verbose_name="تاريخ بدء الحالة الحالية")
    last_execution = models.ForeignKey('HRExecution', null=True, blank=True, on_delete=models.SET_NULL, related_name='last_for_employee')
    last_updated = models.DateTimeField(auto_now=True, verbose_name="آخر تحديث")
    responsible_user_id = models.PositiveIntegerField(null=True, blank=True, verbose_name="كود المستخدم المسؤول")
    last_modified_by_id = models.PositiveIntegerField(null=True, blank=True, verbose_name="كود آخر مستخدم عدّل")
    class Meta:
        db_table = 'current_employee_status'
        verbose_name = "حالة الموظف الحالية"
        verbose_name_plural = "حالة الموظفين الحالية"

    def __str__(self):
        return f"{self.Emptid} - {self.Emp_Name or 'غير معروف'} - {self.current_status}"



# بدل JSONField هنستخدم TextField + json.dumps/json.loads

import json
from django.db import models

class EmployeeStatusHistory(models.Model):
    emp = models.ForeignKey(
        CurrentEmployeeStatus,
        on_delete=models.CASCADE,
        related_name='history',
        verbose_name="الموظف"
    )
    execution = models.ForeignKey(
        HRExecution,
        on_delete=models.PROTECT,
        related_name='history_entries',
        verbose_name="القرار المسبب"
    )

    # بدل JSONField → TextField
    changed_fields = models.TextField(default='[]', blank=True)
    old_values = models.TextField(default='{}', blank=True)
    new_values = models.TextField(default='{}', blank=True)

    changed_at = models.DateTimeField(auto_now_add=True)
    changed_by = models.ForeignKey(
        User,
        null=True, blank=True,
        on_delete=models.SET_NULL,
        verbose_name="تم التغيير بواسطة"
    )

    class Meta:
        db_table = 'employee_status_history'
        ordering = ['-changed_at']
        indexes = [
            models.Index(fields=['emp']),
            models.Index(fields=['changed_at']),
        ]

    def __str__(self):
        return f"{self.emp.Emptid} - {self.changed_at.date()}"

    # دوال مساعدة عشان نستخدمها في السيجنال
    def get_changed_fields(self):
        return json.loads(self.changed_fields or '[]')

    def get_old_values(self):
        return json.loads(self.old_values or '{}')

    def get_new_values(self):
        return json.loads(self.new_values or '{}')


# models.py
from django.db import models
import uuid

class AllOrdersHrExecution(models.Model):
    order_id = models.IntegerField()
    order_code = models.IntegerField(blank=True, null=True)
    order_date = models.DateTimeField(blank=True, null=True)
    order_kind_id = models.IntegerField(blank=True, null=True)
    do_order_from_date = models.DateTimeField(blank=True, null=True)
    order_note_1 = models.TextField(blank=True, null=True)
    order_note_2 = models.CharField(max_length=1000, blank=True, null=True)
    efect_tarkea = models.IntegerField(blank=True, null=True)
    efect_tqarer = models.IntegerField(blank=True, null=True)
    efect_alwat = models.IntegerField(blank=True, null=True)
    eskat_moda = models.IntegerField(blank=True, null=True)
    efect_1 = models.IntegerField(blank=True, null=True)
    efect_2 = models.IntegerField(blank=True, null=True)
    efect_3 = models.IntegerField(blank=True, null=True)
    id_help = models.IntegerField(blank=True, null=True)
    sector = models.IntegerField(blank=True, null=True)
    myfiles = models.CharField(max_length=100, blank=True, null=True)
    reserved_date = models.DateTimeField(blank=True, null=True)
    idorder_details = models.IntegerField(db_column='Idorder_details', blank=True, null=True)  # Field name made lowercase.
    order_header_id = models.IntegerField(blank=True, null=True)
    code_order = models.CharField(db_column='Code_Order', max_length=50, blank=True, null=True)  # Field name made lowercase.
    date_order = models.DateTimeField(db_column='Date_Order', blank=True, null=True)  # Field name made lowercase.
    emptid = models.BigIntegerField(db_column='Emptid', blank=True, null=True)  # Field name made lowercase.
    emp_name = models.CharField(db_column='Emp_Name', max_length=50, blank=True, null=True)  # Field name made lowercase.
    job_name = models.CharField(db_column='Job_Name', max_length=150, blank=True, null=True)  # Field name made lowercase.
    num_drga = models.IntegerField(db_column='Num_Drga', blank=True, null=True)  # Field name made lowercase.
    num_drga_text = models.CharField(db_column='Num_Drga_Text', max_length=200, blank=True, null=True)  # Field name made lowercase.
    num_mgal = models.IntegerField(db_column='Num_Mgal', blank=True, null=True)  # Field name made lowercase.
    num_mgal_text = models.CharField(db_column='Num_Mgal_Text', max_length=200, blank=True, null=True)  # Field name made lowercase.
    department = models.IntegerField(db_column='Department', blank=True, null=True)  # Field name made lowercase.
    department_text = models.CharField(db_column='Department_Text', max_length=200, blank=True, null=True)  # Field name made lowercase.
    expr1 = models.IntegerField(db_column='Expr1', blank=True, null=True)  # Field name made lowercase.
    sector_text = models.CharField(db_column='Sector_Text', max_length=50, blank=True, null=True)  # Field name made lowercase.
    id_stus = models.IntegerField(db_column='Id_Stus', blank=True, null=True)  # Field name made lowercase.
    stuts_text = models.CharField(db_column='Stuts_Text', max_length=50, blank=True, null=True)  # Field name made lowercase.
    note = models.CharField(db_column='Note', max_length=350, blank=True, null=True)  # Field name made lowercase.
    dateenter = models.DateTimeField(db_column='DateEnter', blank=True, null=True)  # Field name made lowercase.
    audit_1 = models.IntegerField(db_column='Audit_1', blank=True, null=True)  # Field name made lowercase.
    audit_2 = models.IntegerField(db_column='Audit_2', blank=True, null=True)  # Field name made lowercase.
    date_start = models.DateTimeField(db_column='Date_Start', blank=True, null=True)  # Field name made lowercase.
    date_end = models.DateTimeField(db_column='Date_End', blank=True, null=True)  # Field name made lowercase.
    date1 = models.DateTimeField(blank=True, null=True)
    last_drga = models.DateTimeField(blank=True, null=True)
    responsible_user_id = models.IntegerField(blank=True, null=True)
    order_detail_id = models.BigIntegerField(blank=True, null=True)
    emp_id = models.BigIntegerField(blank=True, null=True)
    decision_type = models.CharField(max_length=150, blank=True, null=True)
    decision_subtype = models.CharField(max_length=250, blank=True, null=True)
    actual_start_date = models.DateField(blank=True, null=True)
    actual_end_date = models.DateField(blank=True, null=True)
    execution_extra = models.TextField(blank=True, null=True)
    old_grade = models.CharField(max_length=100, blank=True, null=True)
    new_grade = models.CharField(max_length=100, blank=True, null=True)
    old_department = models.CharField(max_length=300, blank=True, null=True)
    new_department = models.CharField(max_length=300, blank=True, null=True)
    penalty_days = models.SmallIntegerField(blank=True, null=True)
    linked_order_detail = models.BigIntegerField(blank=True, null=True)
    executed_by_id = models.IntegerField(blank=True, null=True)
    duration_months = models.IntegerField(blank=True, null=True)
    leave_type = models.CharField(max_length=200, blank=True, null=True)
    new_job_title = models.CharField(max_length=300, blank=True, null=True)
    old_job_title = models.CharField(max_length=300, blank=True, null=True)
    penalty_type = models.CharField(max_length=150, blank=True, null=True)
    salary_percentage = models.DecimalField(max_digits=5, decimal_places=2, blank=True, null=True)
    seconded_to = models.CharField(max_length=400, blank=True, null=True)
    termination_date = models.DateField(blank=True, null=True)
    termination_reason = models.CharField(max_length=400, blank=True, null=True)
    budget_impact_value = models.SmallIntegerField(blank=True, null=True)
    effective_end_date = models.DateField(blank=True, null=True)
    execution_notes = models.TextField(blank=True, null=True)
    link_type = models.CharField(max_length=20, blank=True, null=True)
    related_previous_execution = models.IntegerField(blank=True, null=True)
    created_by_id = models.IntegerField(blank=True, null=True)
    executed_at = models.DateTimeField(blank=True, null=True)
    help_name = models.CharField(max_length=200, blank=True, null=True)
    responsible_user_name = models.CharField(max_length=30, blank=True, null=True)
    responsible_user_real_id = models.IntegerField(blank=True, null=True)
    he_executed_id = models.IntegerField(db_column='he.executed_id', blank=True, null=True)  # Field renamed to remove unsuitable characters.
    
    uuid_pk = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    class Meta:
        managed = False  # Created from a view. Don't remove.
        db_table = 'all_orders_hr_execution'




class AllOrdersHrExecutionEmp(models.Model):
    uuid_pk = models.UUIDField(
    primary_key=True,
    default=uuid.uuid4,
    editable=False
    )
    id_auto = models.IntegerField(db_column='Id_Auto')  # Field name made lowercase.
    id_budget = models.IntegerField(db_column='Id_Budget', blank=True, null=True)  # Field name made lowercase.
    emptid = models.BigIntegerField(db_column='Emptid')  # Field name made lowercase.
    emp_name = models.CharField(db_column='Emp_Name', max_length=200, blank=True, null=True)  # Field name made lowercase.
    birthdate = models.DateTimeField(db_column='BIRTHDATE', blank=True, null=True)  # Field name made lowercase.
    job_name = models.CharField(db_column='Job_Name', max_length=300, blank=True, null=True)  # Field name made lowercase.
    kind = models.IntegerField(blank=True, null=True)
    ordee_desc = models.IntegerField(db_column='Ordee_Desc', blank=True, null=True)  # Field name made lowercase.
    kind_text = models.CharField(db_column='kind_Text', max_length=200, blank=True, null=True)  # Field name made lowercase.
    num_drga = models.IntegerField(db_column='Num_Drga', blank=True, null=True)  # Field name made lowercase.
    num_drga_text = models.CharField(db_column='Num_Drga_Text', max_length=200, blank=True, null=True)  # Field name made lowercase.
    num_mgal = models.IntegerField(db_column='Num_Mgal', blank=True, null=True)  # Field name made lowercase.
    num_mgal_text = models.CharField(db_column='Num_Mgal_Text', max_length=200, blank=True, null=True)  # Field name made lowercase.
    department = models.IntegerField(db_column='Department', blank=True, null=True)  # Field name made lowercase.
    department_text = models.CharField(db_column='Department_Text', max_length=300, blank=True, null=True)  # Field name made lowercase.
    ces_sector = models.IntegerField(db_column='CES_Sector', blank=True, null=True)  # Field name made lowercase.
    sector_text = models.CharField(db_column='Sector_Text', max_length=100, blank=True, null=True)  # Field name made lowercase.
    id_stus = models.IntegerField(db_column='Id_Stus', blank=True, null=True)  # Field name made lowercase.
    stuts_text = models.CharField(db_column='Stuts_Text', max_length=150, blank=True, null=True)  # Field name made lowercase.
    code_sarf = models.IntegerField(db_column='CODE_SARF', blank=True, null=True)  # Field name made lowercase.
    graduate_after_tswya = models.CharField(db_column='Graduate_after_tswya', max_length=200, blank=True, null=True)  # Field name made lowercase.
    file_no = models.IntegerField(db_column='FILE_NO', blank=True, null=True)  # Field name made lowercase.
    esdar_mrkz = models.CharField(max_length=50, blank=True, null=True)
    esdar_city = models.IntegerField(blank=True, null=True)
    rel = models.IntegerField(blank=True, null=True)
    birth_mrkz = models.CharField(db_column='BIRTH_mrkz', max_length=50, blank=True, null=True)  # Field name made lowercase.
    esdar_date = models.DateTimeField(blank=True, null=True)
    file_no2 = models.CharField(max_length=50, blank=True, null=True)
    birth_city = models.IntegerField(db_column='BIRTH_city', blank=True, null=True)  # Field name made lowercase.
    date_job = models.DateTimeField(blank=True, null=True)
    date1 = models.DateTimeField(blank=True, null=True)
    date2 = models.DateTimeField(blank=True, null=True)
    date3 = models.DateTimeField(blank=True, null=True)
    date4 = models.DateTimeField(blank=True, null=True)
    date7 = models.DateTimeField(blank=True, null=True)
    ces_last_drga = models.DateTimeField(db_column='CES_last_drga', blank=True, null=True)  # Field name made lowercase.
    graduate_kind = models.CharField(db_column='Graduate_kind', max_length=200, blank=True, null=True)  # Field name made lowercase.
    expr1 = models.IntegerField(db_column='Expr1', blank=True, null=True)  # Field name made lowercase.
    mobile2 = models.CharField(db_column='Mobile2', max_length=11, blank=True, null=True)  # Field name made lowercase.
    genre = models.CharField(max_length=200, blank=True, null=True)
    qwmee = models.CharField(max_length=14, blank=True, null=True)
    ddd = models.DateTimeField(blank=True, null=True)
    graduate_name = models.CharField(db_column='Graduate_Name', max_length=150, blank=True, null=True)  # Field name made lowercase.
    graduate_date = models.DateTimeField(db_column='Graduate_Date', blank=True, null=True)  # Field name made lowercase.
    adress = models.CharField(max_length=605, blank=True, null=True)
    mrkz = models.CharField(db_column='Mrkz', max_length=50, blank=True, null=True)  # Field name made lowercase.
    adresscitytext = models.CharField(db_column='AdressCityText', max_length=200, blank=True, null=True)  # Field name made lowercase.
    taqder = models.IntegerField(db_column='TAQDER', blank=True, null=True)  # Field name made lowercase.
    birthcityid = models.IntegerField(db_column='BirthCityId', blank=True, null=True)  # Field name made lowercase.
    ezdarcityid = models.CharField(db_column='EzdarCityId', max_length=200, blank=True, null=True)  # Field name made lowercase.
    id_adresscity = models.IntegerField(db_column='Id_AdressCity', blank=True, null=True)  # Field name made lowercase.
    takder = models.CharField(max_length=200, blank=True, null=True)
    graduate = models.CharField(db_column='Graduate', max_length=200, blank=True, null=True)  # Field name made lowercase.
    date_tswia = models.DateTimeField(blank=True, null=True)
    current_department = models.CharField(max_length=300, blank=True, null=True)
    current_job_title = models.CharField(max_length=300, blank=True, null=True)
    current_grade = models.CharField(max_length=100, blank=True, null=True)
    current_status = models.CharField(max_length=50)
    status_start_date = models.DateField(blank=True, null=True)
    last_updated = models.DateTimeField()
    last_execution_id = models.IntegerField(blank=True, null=True)
    last_modified_by_id = models.IntegerField(blank=True, null=True)
    ces_responsible_user_id = models.IntegerField(db_column='CES_responsible_user_id', blank=True, null=True)  # Field name made lowercase.
    order_id = models.IntegerField(blank=True, null=True)
    order_code = models.IntegerField(blank=True, null=True)
    order_date = models.DateTimeField(blank=True, null=True)
    order_kind_id = models.IntegerField(blank=True, null=True)
    do_order_from_date = models.DateTimeField(blank=True, null=True)
    order_note_1 = models.TextField(blank=True, null=True)
    order_note_2 = models.CharField(max_length=1000, blank=True, null=True)
    efect_tarkea = models.IntegerField(blank=True, null=True)
    efect_tqarer = models.IntegerField(blank=True, null=True)
    efect_alwat = models.IntegerField(blank=True, null=True)
    eskat_moda = models.IntegerField(blank=True, null=True)
    efect_1 = models.IntegerField(blank=True, null=True)
    efect_2 = models.IntegerField(blank=True, null=True)
    efect_3 = models.IntegerField(blank=True, null=True)
    id_help = models.IntegerField(blank=True, null=True)
    ord_sector = models.IntegerField(db_column='ORD_sector', blank=True, null=True)  # Field name made lowercase.
    myfiles = models.CharField(max_length=100, blank=True, null=True)
    reserved_date = models.DateTimeField(blank=True, null=True)
    idorder_details = models.IntegerField(db_column='Idorder_details', blank=True, null=True)  # Field name made lowercase.
    order_header_id = models.IntegerField(blank=True, null=True)
    code_order = models.CharField(db_column='Code_Order', max_length=50, blank=True, null=True)  # Field name made lowercase.
    date_order = models.DateTimeField(db_column='Date_Order', blank=True, null=True)  # Field name made lowercase.
    note = models.CharField(db_column='Note', max_length=350, blank=True, null=True)  # Field name made lowercase.
    dateenter = models.DateTimeField(db_column='DateEnter', blank=True, null=True)  # Field name made lowercase.
    audit_1 = models.IntegerField(db_column='Audit_1', blank=True, null=True)  # Field name made lowercase.
    audit_2 = models.IntegerField(db_column='Audit_2', blank=True, null=True)  # Field name made lowercase.
    date_start = models.DateTimeField(db_column='Date_Start', blank=True, null=True)  # Field name made lowercase.
    date_end = models.DateTimeField(db_column='Date_End', blank=True, null=True)  # Field name made lowercase.
    order_date1 = models.DateTimeField(blank=True, null=True)
    order_last_drga = models.DateTimeField(blank=True, null=True)
    responsible_user_id_order = models.IntegerField(blank=True, null=True)
    order_detail_id = models.BigIntegerField(blank=True, null=True)
    decision_type = models.CharField(max_length=150, blank=True, null=True)
    decision_subtype = models.CharField(max_length=250, blank=True, null=True)
    actual_start_date = models.DateField(blank=True, null=True)
    actual_end_date = models.DateField(blank=True, null=True)
    execution_extra = models.TextField(blank=True, null=True)
    old_grade = models.CharField(max_length=100, blank=True, null=True)
    new_grade = models.CharField(max_length=100, blank=True, null=True)
    old_department = models.CharField(max_length=300, blank=True, null=True)
    new_department = models.CharField(max_length=300, blank=True, null=True)
    penalty_days = models.SmallIntegerField(blank=True, null=True)
    linked_order_detail = models.BigIntegerField(blank=True, null=True)
    executed_by_id = models.IntegerField(blank=True, null=True)
    duration_months = models.IntegerField(blank=True, null=True)
    leave_type = models.CharField(max_length=200, blank=True, null=True)
    new_job_title = models.CharField(max_length=300, blank=True, null=True)
    old_job_title = models.CharField(max_length=300, blank=True, null=True)
    penalty_type = models.CharField(max_length=150, blank=True, null=True)
    salary_percentage = models.DecimalField(max_digits=5, decimal_places=2, blank=True, null=True)
    seconded_to = models.CharField(max_length=400, blank=True, null=True)
    termination_date = models.DateField(blank=True, null=True)
    termination_reason = models.CharField(max_length=400, blank=True, null=True)
    budget_impact_value = models.SmallIntegerField(blank=True, null=True)
    effective_end_date = models.DateField(blank=True, null=True)
    execution_notes = models.TextField(blank=True, null=True)
    link_type = models.CharField(max_length=20, blank=True, null=True)
    related_previous_execution = models.IntegerField(blank=True, null=True)
    created_by_id = models.IntegerField(blank=True, null=True)
    executed_at = models.DateTimeField(blank=True, null=True)
    help_name = models.CharField(max_length=200, blank=True, null=True)
    responsible_user_name = models.CharField(max_length=30, blank=True, null=True)
    responsible_user_real_id = models.IntegerField(blank=True, null=True)
    he_executed_id = models.IntegerField(db_column='he.executed_id', blank=True, null=True)  # Field renamed to remove unsuitable characters.

    class Meta:
        managed = False  # Created from a view. Don't remove.
        db_table = 'vw_CurrentEmployeeStatus_WithLastOrder'

    def __str__(self):
        return self.emp_name or str(self.emptid)
    

#================================جدول اعدادات قرارات التقارير الدوريه=====================================


class ReportSetting(models.Model):
    order_id = models.IntegerField(primary_key=True, verbose_name="رقم القرار")
    order_year = models.IntegerField(verbose_name="سنة التقرير")
    is_active = models.BooleanField(default=False, verbose_name="القرار النشط افتراضياً")
    
    # الحقول الجديدة المطلوبة
    chairman = models.CharField(max_length=255, null=True, blank=True, verbose_name="رئيس مجلس الإدارة")
    person1 = models.CharField(max_length=255, null=True, blank=True, verbose_name="الشخص الأول (مثلاً مقرر أو مفوض)")
    person2 = models.CharField(max_length=255, null=True, blank=True, verbose_name="الشخص الثاني")
    
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ الإضافة")

    def save(self, *args, **kwargs):
        if self.is_active:
            ReportSetting.objects.exclude(pk=self.pk).update(is_active=False)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"قرار رقم: {self.order_id} عام {self.order_year}"

    class Meta:
        db_table = 'ReportOrders'
        verbose_name = 'إعدادات قرار التقرير'
        verbose_name_plural = 'إعدادات قرارات التقارير'