"""استحقاق مواضيع العرض محسوب من تاريخ تسجيلها، فلا يسبقه أبدًا.

محصورة بمواضيع العرض الخمسة على قاعدة المعاينة فقط — انظر demo_subjects في
subjects/demo_timeline.py. أي موضوع آخر لا يُمسّ.
"""
from django.db import migrations


def forwards(apps, schema_editor):
    from subjects.demo_timeline import fix_demo_due_dates

    fix_demo_due_dates()


class Migration(migrations.Migration):

    dependencies = [
        ("subjects", "0016_align_suspension_times"),
    ]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
