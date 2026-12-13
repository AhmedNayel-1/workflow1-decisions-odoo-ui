"""تصنيف السجل بقى نوع المعاملة: توحيد صفوف السجل الموجودة على أنواع المعاملات الحقيقية.

القرار (13 ديسمبر 2026، بكلامه: «ما تخلى خانات التسجيل فى السجل الادارى زى الاتصالات الادارية
والمتابعه»): خانات السجل بقت نفس خانات الاتصالات، والتصنيف بقى نوع المعاملة نفسه. الترحيل
ده بيوفّق الصفوف القديمة:

- موضوع اتصالات/متابعة: صف تصنيفه بيطابق اسم نوع معاملته، فمافيش صف بيفضل «غير مصنّف».
- موضوع سجل قديم (نوع معاملته الداخلي «سجل إداري»): لو اسم تصنيفه ليه نوع معاملة بنفس المعنى
  بيتحوّل لنوع المعاملة ده (نقل ← طلب نقل موظف، شكوى ← شكوى موظف)، وغير كده بيفضل زي ما هو
  لحد ما يتعدّل من الشاشة، عشان ما نضيفش أنواع معاملات من عندنا.
"""
from django.db import migrations

# تصنيفات السجل القديمة اللي ليها نوع معاملة حقيقي بنفس المعنى
NAME_MAP = {
    "نقل": "طلب نقل موظف",
    "شكوى": "شكوى موظف",
}


def forwards(apps, schema_editor):
    LogRecord = apps.get_model("adminlog", "LogRecord")
    SubjectClass = apps.get_model("adminlog", "SubjectClass")
    TransactionType = apps.get_model("core", "TransactionType")

    for record in LogRecord.objects.select_related("subject", "classification").iterator():
        subject = record.subject
        tx = subject.transaction_type
        if tx is not None and tx.code != "ADMIN_LOG":
            # موضوع اتصالات: التصنيف بيتبع نوع المعاملة
            cls = SubjectClass.objects.filter(name=tx.name).first()
            if cls is None:
                cls = SubjectClass.objects.create(name=tx.name, sort=500, is_active=True)
            if record.classification_id != cls.pk:
                record.classification_id = cls.pk
                record.save(update_fields=["classification"])
            continue
        # موضوع سجل قديم: نحوّل لنوع معاملة حقيقي لو الاسم ليه مقابل
        mapped = NAME_MAP.get(record.classification.name if record.classification_id else "")
        if mapped:
            real = TransactionType.objects.filter(name=mapped).first()
            if real is not None:
                subject.transaction_type = real
                subject.save(update_fields=["transaction_type"])


class Migration(migrations.Migration):
    dependencies = [
        ("adminlog", "0009_auto_register_comms_subjects"),
        ("core", "0001_initial"),
    ]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
