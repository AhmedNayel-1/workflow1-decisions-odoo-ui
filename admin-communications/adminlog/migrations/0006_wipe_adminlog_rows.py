"""مسح صفوف السجل الإداري القديمة قبل توحيد جدول الموضوعات.

قرار أحمد (11 ديسمبر 2026): بيانات المعاينة وهمية ويجوز مسحها وإعادة زرعها،
فبذرة نظيفة متسقة أفضل من ترحيل بيانات مؤقتة. الجدول الجديد LogRecord بيشاور على
subjects.Subject، والصفوف القديمة مالهاش موضوع مشترك تقابلها.
"""
from django.db import migrations


def wipe(apps, schema_editor):
    LogFile = apps.get_model("adminlog", "LogFile")
    LogReferralRecipient = apps.get_model("adminlog", "LogReferralRecipient")
    LogReferral = apps.get_model("adminlog", "LogReferral")
    LogAction = apps.get_model("adminlog", "LogAction")
    LogSubject = apps.get_model("adminlog", "LogSubject")
    LogFile.objects.all().delete()
    LogReferralRecipient.objects.all().delete()
    LogReferral.objects.all().delete()
    LogAction.objects.all().delete()
    LogSubject.objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [("adminlog", "0005_alter_logreferral_target_user_logreferralrecipient")]
    operations = [migrations.RunPython(wipe, migrations.RunPython.noop)]
