"""توزيع أوقات مراحل المواضيع التجريبية حتى تُقرأ مدد المراحل من وقت دخولها."""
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
