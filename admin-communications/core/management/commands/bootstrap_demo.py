import os

from django.core.management import call_command
from django.core.management.base import BaseCommand

from accounts.models import User


class Command(BaseCommand):
    help = "يُنشئ بيانات العرض التجريبية إن كانت قاعدة البيانات فارغة (آمن للتكرار)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reseed",
            action="store_true",
            help="أعد زرع بيانات الأرشيف التجريبية من الصفر (يمسحها أولاً) — للعروض فقط.",
        )

    def handle(self, *args, **options):
        if User.objects.filter(username="an").exists() and User.objects.filter(username="hr_head").exists():
            self.stdout.write("البيانات التجريبية موجودة.")
        else:
            call_command("seed_demo_data")
        call_command("seed_org_excel")
        call_command("seed_org_step2")
        # لجان تجريبية ثابتة: أنواع وانعقادات وموضوعات وقرارات ومرفق صغير (آمن للتكرار)
        call_command("seed_committee_demo")
        # بيانات أرشيف القرارات التجريبية (وهمية بالكامل، تُعاد عند كل تشغيل على SQLite)
        if os.environ.get("REAL_DATA") == "1":
            # وضع البيانات الحقيقية: لا نزرع مستخدمي الأرشيف الوهميين لأنهم يتعارضون مع الأرقام الحقيقية.
            self.stdout.write("REAL_DATA=1: تم تخطي بيانات الأرشيف التجريبية.")
            # موظفون وهميون فقط ليعمل قسم «الموظفون داخل القرار» على المعاينة
            call_command("seed_fake_employees")
            call_command("seed_adminlog_demo")
            return
        if options.get("reseed") or os.environ.get("FORCE_DEMO_RESEED", "").lower() in ("1", "true", "yes"):
            self.stdout.write("إعادة زرع بيانات الأرشيف التجريبية (reseed).")
            call_command("seed_demo", force=True)
        else:
            call_command("seed_demo")
        # بيانات السجل الإداري: موضوعات بقصة وتواريخ متباعدة (آمن للتكرار)
        call_command("seed_adminlog_demo")
