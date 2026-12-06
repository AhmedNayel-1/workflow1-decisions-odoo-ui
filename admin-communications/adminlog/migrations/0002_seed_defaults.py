from django.db import migrations

# قيم افتراضية مبدئية (تخمين) في الجداول الجديدة فقط؛ تُعدَّل أو تُضاف من لوحة الإدارة (/django-admin/adminlog/).
CLASSES = ["طلب", "إجازة", "نقل", "تسوية", "شكوى", "عقود"]
TYPES = ["تسجيل", "استفسار", "متابعة", "رد", "إغلاق"]
STATES = [("جديد", "blue"), ("تحت الإجراء", "amber"), ("معلق", "red"), ("تم", "green")]


def seed(apps, schema_editor):
    SC, AT, ST = (apps.get_model("adminlog", n) for n in ("SubjectClass", "ActionType", "State"))
    if not SC.objects.exists():
        for i, n in enumerate(CLASSES):
            SC.objects.create(name=n, sort=(i + 1) * 10)
    if not AT.objects.exists():
        for i, n in enumerate(TYPES):
            AT.objects.create(name=n, sort=(i + 1) * 10)
    if not ST.objects.exists():
        for i, (n, t) in enumerate(STATES):
            ST.objects.create(name=n, tone=t, sort=(i + 1) * 10)


class Migration(migrations.Migration):
    dependencies = [("adminlog", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
