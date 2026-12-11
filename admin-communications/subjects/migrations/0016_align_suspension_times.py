"""مطابقة وقت سجل التعليق مع وقت انتقال الحالة إلى «معلق» في بيانات العرض.

محصورة بمواضيع العرض الخمسة على قاعدة المعاينة فقط — انظر demo_subjects في
subjects/demo_timeline.py. أي موضوع آخر لا يُمسّ.
"""
from django.db import migrations


def forwards(apps, schema_editor):
    from subjects.demo_timeline import align_suspension_times

    align_suspension_times()


class Migration(migrations.Migration):

    dependencies = [
        ("subjects", "0015_spread_demo_stage_times"),
    ]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
