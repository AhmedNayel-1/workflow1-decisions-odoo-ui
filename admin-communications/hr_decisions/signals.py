# # hr_decisions/signals.py
# import json
# from django.db.models.signals import post_save
# from django.dispatch import receiver
# from django.utils import timezone
# from datetime import timedelta
# from .models import HRExecution, CurrentEmployeeStatus, EmployeeStatusHistory

# @receiver(post_save, sender=HRExecution)
# def auto_update_employee_status(sender, instance, created, **kwargs):
#     if not created:
#         return  # نشتغل بس لما يتسجل قرار جديد

#     # جلب أو إنشاء حالة الموظف الحالية
#     emp_status, _ = CurrentEmployeeStatus.objects.get_or_create(
#         Emptid=instance.emp_id,
#         defaults={'Emp_Name': f"موظف {instance.emp_id}"}
#     )

#     # حفظ القيم القديمة قبل التغيير (للتاريخ)
#     old_values = {
#         'department': emp_status.current_department or '',
#         'job': emp_status.current_job_title or '',
#         'grade': emp_status.current_grade or '',
#         'status': emp_status.current_status or 'بالخدمة',
#     }

#     # === تحديث الحقول الحالية من القرار الجديد ===
#     if getattr(instance, 'new_department', None):
#         emp_status.current_department = instance.new_department
#     if getattr(instance, 'new_job_title', None):
#         emp_status.current_job_title = instance.new_job_title
#     if getattr(instance, 'new_grade', None):
#         emp_status.current_grade = instance.new_grade

#     # === تحديث الحالة بناءً على نوع القرار ===
#     decision = instance.decision_type or ""
#     if 'إجازة بدون مرتب' in decision:
#         emp_status.current_status = 'إجازة بدون مرتب'
#         emp_status.status_start_date = instance.actual_start_date
#     elif instance.link_type == 'RETURN' or 'عودة' in decision:
#         emp_status.current_status = 'بالخدمة'
#         emp_status.status_start_date = instance.actual_start_date or timezone.now().date()
#     elif 'إيقاف' in decision:
#         emp_status.current_status = 'إيقاف عن العمل'
#     elif 'إعارة' in decision:
#         emp_status.current_status = 'إعارة'
#     elif 'تجنيد' in decision:
#         emp_status.current_status = 'تجنيد'
#     elif 'فصل' in decision or 'إنهاء خدمة' in decision:
#         emp_status.current_status = 'فصل'

#     emp_status.last_execution = instance
#     emp_status.last_updated = timezone.now()
#     emp_status.save()

#     # === قطع القرار القديم تلقائيًا لو فيه ربط (عودة أو قطع) ===
#     if instance.related_previous and instance.actual_start_date:
#         try:
#             old_exec = HRExecution.objects.get(id=instance.related_previous_id)
#             old_exec.effective_end_date = instance.actual_start_date - timedelta(days=1)
#             old_exec.save(update_fields=['effective_end_date'])
#         except:
#             pass

#     # === كتابة التغيير في جدول التاريخ ===
#     changed = []
#     if old_values['department'] != (emp_status.current_department or ''): changed.append('department')
#     if old_values['job'] != (emp_status.current_job_title or ''): changed.append('job')
#     if old_values['grade'] != (emp_status.current_grade or ''): changed.append('grade')
#     if old_values['status'] != emp_status.current_status: changed.append('status')

#     if changed:
#         EmployeeStatusHistory.objects.create(
#             emp=emp_status,
#             execution=instance,
#             changed_fields=json.dumps(changed, ensure_ascii=False),
#             old_values=json.dumps(old_values, ensure_ascii=False),
#             new_values=json.dumps({
#                 'department': emp_status.current_department or '',
#                 'job': emp_status.current_job_title or '',
#                 'grade': emp_status.current_grade or '',
#                 'status': emp_status.current_status,
#             }, ensure_ascii=False),
#             changed_by=instance.executed_by
#         )


# hr_decisions/signals.py  ← النسخة الصحيحة النهائية (مش هتمسح أي بيانات أبدًا)
import json
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone
from datetime import timedelta
from .models import HRExecution, CurrentEmployeeStatus, EmployeeStatusHistory

@receiver(post_save, sender=HRExecution)
def auto_update_employee_status(sender, instance, created, **kwargs):
    if not created:
        return

    try:
        emp_status = CurrentEmployeeStatus.objects.get(Emptid=instance.emp_id)
    except CurrentEmployeeStatus.DoesNotExist:
        return

    old_values = {
        'department': emp_status.current_department or '',
        'job': emp_status.current_job_title or '',
        'grade': emp_status.current_grade or '',
        'status': emp_status.current_status or 'بالخدمة',
    }

    # تحديث الحقول
    if getattr(instance, 'new_department', None):
        emp_status.current_department = instance.new_department
    if getattr(instance, 'new_job_title', None):
        emp_status.current_job_title = instance.new_job_title
    if getattr(instance, 'new_grade', None):
        emp_status.current_grade = instance.new_grade

    decision = instance.decision_type or ""
    if 'إجازة بدون مرتب' in decision:
        emp_status.current_status = 'إجازة بدون مرتب'
        emp_status.status_start_date = instance.actual_start_date
    elif instance.link_type in ['RETURN', 'CUT'] or any(x in decision for x in ['عودة', 'رجوع', 'استئناف']):
        emp_status.current_status = 'بالخدمة'
        emp_status.status_start_date = instance.actual_start_date or timezone.now().date()
    elif 'إيقاف' in decision:
        emp_status.current_status = 'إيقاف عن العمل'
    elif 'إعارة' in decision:
        emp_status.current_status = 'إعارة'
    elif 'فصل' in decision or 'إنهاء خدمة' in decision:
        emp_status.current_status = 'فصل'

    emp_status.last_execution = instance
    emp_status.last_updated = timezone.now()

    # أهم سطرين في الكود كله
    emp_status.responsible_user_id = instance.executed_by.id if instance.executed_by else None
    emp_status.last_modified_by_id = instance.executed_by.id if instance.executed_by else None

    # الحفظ مع كل الحقول المحدثة (التصليح الوحيد!)
    emp_status.save(update_fields=[
        'current_department', 'current_job_title', 'current_grade',
        'current_status', 'status_start_date', 'last_execution', 'last_updated',
        'responsible_user_id', 'last_modified_by_id'   # أضفناهم هنا
    ])

    # باقي الكود (قطع القديم + التاريخ) → ممتاز زي ما هو
    if instance.related_previous and instance.actual_start_date:
        try:
            old_exec = HRExecution.objects.get(id=instance.related_previous_id)
            old_exec.effective_end_date = instance.actual_start_date - timedelta(days=1)
            old_exec.save(update_fields=['effective_end_date'])
        except:
            pass

    changed = []
    if old_values['department'] != (emp_status.current_department or ''): changed.append('department')
    if old_values['job'] != (emp_status.current_job_title or ''): changed.append('job')
    if old_values['grade'] != (emp_status.current_grade or ''): changed.append('grade')
    if old_values['status'] != emp_status.current_status: changed.append('status')

    if changed:
        EmployeeStatusHistory.objects.create(
            emp=emp_status,
            execution=instance,
            changed_fields=json.dumps(changed, ensure_ascii=False),
            old_values=json.dumps(old_values, ensure_ascii=False),
            new_values=json.dumps({
                'department': emp_status.current_department or '',
                'job': emp_status.current_job_title or '',
                'grade': emp_status.current_grade or '',
                'status': emp_status.current_status,
            }, ensure_ascii=False),
            changed_by=instance.executed_by
        )