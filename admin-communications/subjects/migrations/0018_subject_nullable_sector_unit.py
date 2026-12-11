"""القطاع والوحدة في الموضوع المشترك بقوا اختياريين على مستوى الجدول.

شاشات الاتصالات الإدارية والمتابعة الإدارية بتشترطهما كما هي، والسجل الإداري ما كانش
بيشترطهما. الشرط يفضل في شاشة كل تطبيق، والجدول المشترك بيستقبل الحالتين.
"""
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [("subjects", "0017_demo_due_after_registration")]

    operations = [
        migrations.AlterField(
            model_name="subject",
            name="sector",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                    to="organization.sector", verbose_name="القطاع المختص"),
        ),
        migrations.AlterField(
            model_name="subject",
            name="org_unit",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                    to="organization.orgunit", verbose_name="الوحدة التنظيمية المعنية"),
        ),
    ]
