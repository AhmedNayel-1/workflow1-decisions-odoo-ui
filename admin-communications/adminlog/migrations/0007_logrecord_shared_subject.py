"""السجل الإداري يبقى جدول معالجة على الموضوع المشترك.

- LogRecord: صف واحد لكل موضوع (مفتاحه رقم الموضوع)، فيه حقول المعالجة الخاصة بالسجل:
  التصنيف وتاريخ البدء. حقول الموضوع نفسه (العنوان، القطاع، الوحدة، المسؤول، المنشئ) مكانها
  subjects.Subject، والحالة الحالية والمسؤول الحالي والاستحقاق تُشتق من آخر إجراء.
- LogAction و LogReferral بقوا مربوطين بسجل المعالجة بدل جدول موضوع مستقل.
- الحقول المشتقة المخزّنة (current_state، last_action_date، current_holder، due_date) اتشالت.
"""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("adminlog", "0006_wipe_adminlog_rows"),
        ("subjects", "0018_subject_nullable_sector_unit"),
    ]

    operations = [
        migrations.CreateModel(
            name="LogRecord",
            fields=[
                ("subject", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, primary_key=True,
                                                 related_name="adminlog_record", serialize=False,
                                                 to="subjects.subject", verbose_name="الموضوع")),
                ("start_date", models.DateField(verbose_name="تاريخ البدء")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("classification", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+",
                                                     to="adminlog.subjectclass", verbose_name="التصنيف")),
            ],
            options={
                "verbose_name": "سجل إداري",
                "verbose_name_plural": "السجل الإداري",
                "ordering": ["-subject_id"],
            },
        ),
        migrations.RemoveIndex(model_name="logreferral", name="adminlog_lo_subject_78e458_idx"),
        migrations.RemoveField(model_name="logaction", name="subject"),
        migrations.RemoveField(model_name="logreferral", name="subject"),
        migrations.AddField(
            model_name="logaction",
            name="record",
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="actions",
                                    to="adminlog.logrecord", verbose_name="السجل"),
        ),
        migrations.AddField(
            model_name="logreferral",
            name="record",
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="referrals",
                                    to="adminlog.logrecord", verbose_name="الموضوع"),
        ),
        migrations.DeleteModel(name="LogSubject"),
        migrations.AddIndex(
            model_name="logreferral",
            index=models.Index(fields=["record", "created_at"], name="adminlog_lo_record__d56903_idx"),
        ),
    ]
