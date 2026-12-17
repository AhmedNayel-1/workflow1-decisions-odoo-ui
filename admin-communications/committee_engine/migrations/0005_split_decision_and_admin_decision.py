"""فصل قرار اللجنة عن القرار الإداري.

- صورة القرار أصبحت تخص قرار اللجنة (decision_image بدل admin_decision_image).
- القرار الإداري له مرفقه وملاحظته، ويُسجَّل بشكل مستقل وقد لا يصدر.
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("committee_engine", "0004_alter_committeeaccess_level"),
    ]

    operations = [
        migrations.RenameField(
            model_name="sessiontopic",
            old_name="admin_decision_image",
            new_name="decision_image",
        ),
        migrations.AlterField(
            model_name="sessiontopic",
            name="decision_image",
            field=models.FileField(
                blank=True,
                help_text="اختياري: صورة من قرار اللجنة الموقَّع.",
                null=True,
                upload_to="committee_decisions/%Y/%m/",
                verbose_name="صورة القرار",
            ),
        ),
        migrations.AddField(
            model_name="sessiontopic",
            name="admin_decision_file",
            field=models.FileField(
                blank=True,
                help_text="اختياري: ملف القرار الإداري الصادر بناءً على قرار اللجنة.",
                null=True,
                upload_to="committee_admin_decisions/%Y/%m/",
                verbose_name="مرفق القرار الإداري",
            ),
        ),
        migrations.AddField(
            model_name="sessiontopic",
            name="admin_decision_note",
            field=models.CharField(
                blank=True, max_length=255, verbose_name="ملاحظة القرار الإداري"
            ),
        ),
    ]
