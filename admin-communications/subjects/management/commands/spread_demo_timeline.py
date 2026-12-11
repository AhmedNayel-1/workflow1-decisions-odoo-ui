"""يوزّع أوقات مراحل المواضيع التجريبية بين الإنشاء والآن (يمكن تشغيله يدويًا)."""
from django.core.management.base import BaseCommand

from subjects.demo_timeline import spread_demo_stage_times


class Command(BaseCommand):
    help = "توزيع أوقات انتقالات الحالة على مدة حياة الموضوع حتى تُقرأ مدد المراحل صحيحة."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        report = spread_demo_stage_times(dry_run=options["dry_run"])
        self.stdout.write(f"subjects: {len(report)}")
        for row in report:
            self.stdout.write(f"  {row['subject']} {row['status']} created={row['created']:%Y-%m-%d} transitions={row['transitions']}")
