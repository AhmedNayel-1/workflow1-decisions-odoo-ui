"""موظفون وهميون فقط (40) لقسم «الموظفون داخل القرار» على المعاينة. لا بيانات حقيقية."""
import random
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from . import seed_demo as sd


class Command(BaseCommand):
    help = "يضيف 40 موظفاً وهمياً إلى v_search إن كان فارغاً من قطاعي 1 و2 (آمن للتكرار)."

    def handle(self, *args, **options):
        from docmanag.models import VSearch
        if VSearch.objects.filter(sector__in=[1, 2]).exists():
            self.stdout.write("قائمة الموظفين غير فارغة، لا تغيير.")
            return
        rnd = random.Random(7)
        now = timezone.now()
        for i in range(40):
            g, gname = rnd.choice(sd.GRADES)
            f, fname = rnd.choice(sd.FIELDS)
            d, dname = rnd.choice(sd.DEPTS)
            s, _ = rnd.choice(sd.SECTORS)
            VSearch.objects.create(
                id=1001 + i, empname="%s %s (تجريبي)" % (rnd.choice(sd.FIRST), rnd.choice(sd.LAST)),
                jobname="أخصائي %s" % fname, mgal=fname, drga=gname, departments=dname,
                sector=s, num_drga=g, num_mgal=f, deparments_code=d, kind=1, ordee_desc=i + 1,
                kind_text="عامل", date1=now - timedelta(days=rnd.randint(300, 3000)),
                last_drga=now - timedelta(days=rnd.randint(30, 700)))
        self.stdout.write("تمت إضافة 40 موظفاً وهمياً.")
