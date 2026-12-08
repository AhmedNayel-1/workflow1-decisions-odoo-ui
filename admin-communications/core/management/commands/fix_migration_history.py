# -*- coding: utf-8 -*-
"""إصلاح سجل الترحيلات غير المتسق (InconsistentMigrationHistory) على نسخة اختبار فقط.

Django يرفض أي `migrate` — حتى `migrate --fake` — حين يحمل جدول django_migrations
ترحيلاً مسجّلاً قبل أحد اعتماداته، مثل:
    Migration admin.0001_initial is applied before its dependency accounts.0001_initial

هذا الأمر يصلح السجل وحده، بلا أي تغيير في المخطط:
- بلا خيارات: معاينة فقط (dry-run)، لا كتابة إطلاقاً.
- --apply: يكتب في جدول django_migrations فقط (تسجيل أو إزالة تسجيل)، ثم يتوقف.
  لا يشغّل migrate ولا fake، ولا يمسّ أي جدول آخر.

حمايتان مقصودتان:
1) --apply مرفوض إذا لم يكن اسم قاعدة البيانات موحيًا بأنها نسخة اختبار (لا يحتوي test)،
   إلا مع --force. القاعدة المشتركة reseved_post لا تُعدّل من نسخة محلية.
2) لا يخمّن: يفحص أولاً هل مخطط تطبيقنا موجود (جدول accounts_user)، ثم:
   أ) المخطط ليس مخططنا: يُزيل تسجيل التطبيقات التي سُجّلت قبل اعتمادها (admin)،
      فيعيدها `migrate --fake-initial` بعد ذلك بلا تكرار إنشاء الجداول.
   ب) المخطط هو مخططنا والسجل ناقص: يسجّل سلسلة accounts الناقصة كمطبّقة بلا تنفيذ،
      بعد التأكد من وجود جداولها فعلاً.
"""
from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connections, transaction
from django.db.migrations.loader import MigrationLoader
from django.db.migrations.recorder import MigrationRecorder


def _fmt(migration):
    return "%s.%s" % (migration[0], migration[1])


def _history_gaps(loader):
    """كل ترحيل مسجّل قبل أحد اعتماداته (نفس منطق Django في check_consistent_history)."""
    applied = loader.applied_migrations
    gaps = []
    for migration in applied:
        if migration not in loader.graph.nodes:
            continue
        for parent in loader.graph.node_map[migration].parents:
            if parent in applied:
                continue
            replaced = loader.replacements.get(parent)
            if replaced and all(m in applied for m in replaced.replaces):
                continue
            gaps.append((migration, parent))
    return gaps


def _app_migrations(loader, app_label):
    return sorted(name for (app, name) in loader.graph.nodes if app == app_label)


def _app_tables_present(app_label, tables):
    """هل كل جداول نماذج هذا التطبيق موجودة فعلاً في القاعدة؟"""
    for model in apps.get_app_config(app_label).get_models():
        if model._meta.db_table not in tables:
            return False, model._meta.db_table
    return True, ""


class Command(BaseCommand):
    help = (
        "معاينة أو تنفيذ إصلاح سجل الترحيلات غير المتسق على نسخة اختبار، "
        "بلا أي تغيير في المخطط وبلا تشغيل migrate."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply",
            action="store_true",
            help="نفّذ التعديل على جدول django_migrations (بدون هذا الخيار: معاينة فقط).",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="اسمح بالتنفيذ على قاعدة لا يوحي اسمها بأنها نسخة اختبار.",
        )
        parser.add_argument(
            "--database",
            default="default",
            help="اسم القاعدة في DATABASES (الافتراضي: default).",
        )

    def handle(self, *args, **options):
        alias = options["database"]
        if alias not in connections:
            raise CommandError("قاعدة البيانات «%s» غير معرّفة في الإعدادات." % alias)
        connection = connections[alias]
        settings_dict = connection.settings_dict
        db_name = str(settings_dict.get("NAME") or "")
        db_host = str(settings_dict.get("HOST") or "محلي")
        looks_like_test = "test" in db_name.lower()

        self.stdout.write(
            "[فحص] قاعدة البيانات: %s على %s (محرّك: %s)"
            % (db_name or "؟", db_host, settings_dict.get("ENGINE", "؟"))
        )

        recorder = MigrationRecorder(connection)
        loader = MigrationLoader(connection, ignore_no_migrations=True)
        gaps = _history_gaps(loader)
        if not gaps:
            self.stdout.write(self.style.SUCCESS("[سليم] سجل الترحيلات متسق: لا حاجة لأي إصلاح."))
            return

        applied = loader.applied_migrations
        premature_apps = sorted({migration[0] for migration, _ in gaps})
        missing_apps = sorted({parent[0] for _, parent in gaps})
        for migration, parent in gaps[:10]:
            self.stdout.write(
                self.style.WARNING("[خلل] %s مسجّل قبل اعتماده %s" % (_fmt(migration), _fmt(parent)))
            )

        tables = set(connection.introspection.table_names())
        user_table = apps.get_model(settings.AUTH_USER_MODEL)._meta.db_table
        ours = user_table in tables

        to_unrecord = []
        to_record = []
        follow_up = ""

        if not ours:
            self.stdout.write(
                "[تشخيص] جدول «%s» غير موجود: مخطط القاعدة ليس مخطط هذا التطبيق "
                "(يبدو قاعدة تطبيق آخر يستخدم auth.User)." % user_table
            )
            for app_label in premature_apps:
                for name in _app_migrations(loader, app_label):
                    if (app_label, name) in applied:
                        to_unrecord.append((app_label, name))
            follow_up = "python manage.py migrate --fake-initial --noinput"
        else:
            self.stdout.write(
                "[تشخيص] جدول «%s» موجود: المخطط هو مخطط تطبيقنا، والنقص في السجل فقط." % user_table
            )
            for app_label in missing_apps:
                present, missing_table = _app_tables_present(app_label, tables)
                if not present:
                    raise CommandError(
                        "جدول «%s» من التطبيق «%s» غير موجود، فلا يصح تسجيل ترحيلاته كمنفَّذة. "
                        "راجع المخطط يدوياً قبل أي إصلاح." % (missing_table, app_label)
                    )
                for name in _app_migrations(loader, app_label):
                    if (app_label, name) not in applied:
                        to_record.append((app_label, name))
            follow_up = "python manage.py migrate --noinput"

        if not to_unrecord and not to_record:
            raise CommandError("لم أجد إصلاحاً آمناً لهذا الخلل؛ راجع السجل يدوياً.")

        if to_unrecord:
            self.stdout.write("[خطة] إزالة تسجيل %d ترحيلاً (بلا مساس بأي جدول):" % len(to_unrecord))
            for app_label, name in to_unrecord:
                self.stdout.write("  - %s.%s" % (app_label, name))
        if to_record:
            self.stdout.write("[خطة] تسجيل %d ترحيلاً كمنفَّذ (جداولها موجودة أصلاً):" % len(to_record))
            for app_label, name in to_record:
                self.stdout.write("  - %s.%s" % (app_label, name))

        self.stdout.write("[بعدها] %s" % follow_up)
        self.stdout.write("[تحقّق] python manage.py migrate --check")
        self.stdout.write(
            "[تراجع] من النسخة الاحتياطية للقاعدة، أو بإرجاع الصفوف يدوياً في django_migrations."
        )

        if not options["apply"]:
            self.stdout.write(
                self.style.NOTICE(
                    "هذه معاينة فقط، لم يُكتب شيء. للتنفيذ: "
                    "python manage.py fix_migration_history --apply"
                )
            )
            return

        if not looks_like_test and not options["force"]:
            raise CommandError(
                "اسم القاعدة «%s» لا يوحي بأنها نسخة اختبار. الإصلاح يكتب في سجل الترحيلات، "
                "فلا أنفّذه على قاعدة مشتركة. إن كانت نسخة اختبار فعلاً فأضف --force." % db_name
            )

        with transaction.atomic(using=alias):
            for app_label, name in to_unrecord:
                recorder.record_unapplied(app_label, name)
            for app_label, name in to_record:
                recorder.record_applied(app_label, name)

        self.stdout.write(
            self.style.SUCCESS(
                "[تم] أُصلح السجل: %d إزالة تسجيل، %d تسجيل. لم يُنفَّذ أي ترحيل ولم يتغيّر أي جدول."
                % (len(to_unrecord), len(to_record))
            )
        )
        self.stdout.write("[التالي] %s" % follow_up)
