"""تهيئة ما يحتاجه السجل الإداري في الجدول المشترك.

موضوع السجل الإداري بقى صف في subjects.Subject، والجدول المشترك بيشترط نوع معاملة. نوع معاملة
السجل غير مفعّل عشان ما يظهرش في قوائم الاتصالات الإدارية. درجات السرية والأولوية بتتزرع
مع بيانات النظام زي ما كانت (seed_demo_data)، والسجل بياخد أقل درجة منها. آمن للتكرار.
"""
from django.db import migrations


def seed(apps, schema_editor):
    TransactionType = apps.get_model("core", "TransactionType")

    TransactionType.objects.get_or_create(
        code="ADMIN_LOG",
        defaults={
            "name": "سجل إداري",
            "is_active": False,
            "requires_committee": False,
            "requires_decision": False,
            "requires_execution_proof": False,
        },
    )


class Migration(migrations.Migration):
    dependencies = [
        ("adminlog", "0007_logrecord_shared_subject"),
        ("core", "0001_initial"),
    ]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
