"""توزيع أوقات مراحل المواضيع التجريبية حتى تُقرأ مدد المراحل من وقت دخولها.

محصورة بمواضيع العرض الخمسة على قاعدة المعاينة فقط — الشرط في subjects/demo_timeline.py
(demo_subjects): لا تعمل إلا إذا كان DEMO_ACCOUNT_SWITCHER مفعّلًا، وعلى أرقام المواضيع
INT-\d{4}-0000[1-5] وحدها. أي قاعدة بيانات أخرى تُطبَّق عليها الترحيلات لا تتأثر.
"""
from django.db import migrations


def forwards(apps, schema_editor):
    from subjects.demo_timeline import spread_demo_stage_times

    spread_demo_stage_times()


class Migration(migrations.Migration):

    dependencies = [
        ("subjects", "0014_subject_number_len70"),
        ("audit", "0001_initial"),
    ]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
