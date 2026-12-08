# -*- coding: utf-8 -*-
"""الوضع المحلي APP_DB=sqlite (اختياري فقط) وإصلاح سجل الترحيلات غير المتسق.

المطلوب إثباته:
1) بدون APP_DB لا يتغيّر أي إعداد: قاعدة الخادم تبقى كما هي مضبوطة في البيئة.
2) APP_DB=sqlite اختياري بالكامل: يحوّل كل قاعدة البيانات إلى ملف محلي بجانب التطبيق،
   ويتجاهل إعدادات SQL Server و DATABASE_URL معاً.
3) الفحص المسبق الذي يستدعيه المشغّل: صامت في التشغيل العادي، سطر عربي واحد عند تعذّر
   الوصول إلى SQL Server، وخطوات إصلاح مرتّبة عند سجل ترحيلات غير متسق — بلا تتبّع بايثون.
4) أمر fix_migration_history: معاينة بلا كتابة، ثم إصلاح فعلي للسجل فقط، مع رفض التنفيذ
   على قاعدة لا يوحي اسمها بأنها نسخة اختبار.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from django.test import SimpleTestCase

BASE_DIR = Path(__file__).resolve().parent.parent
PREFLIGHT = BASE_DIR / "scripts" / "db_preflight.py"

MSSQL_ENV = {
    "DB_ENGINE": "mssql",
    "DB_NAME": "reseved_post_TEST",
    "DB_USER": "sa",
    "DB_PASSWORD": "not-a-real-password",
    "DB_HOST": "10.16.1.2",
    "DB_PORT": "1433",
    "DB_ODBC_DRIVER": "ODBC Driver 17 for SQL Server",
}

_SETTINGS_PROBE = (
    "import json, sys; sys.path.insert(0, '.');"
    "import config.settings as s;"
    "print(json.dumps({"
    "'engine': s.DATABASES['default']['ENGINE'],"
    "'name': str(s.DATABASES['default'].get('NAME') or ''),"
    "'local': s.LOCAL_SQLITE_MODE,"
    "'reports': s.DATABASES['reports']['ENGINE'],"
    "'driver': (s.DATABASES['default'].get('OPTIONS') or {}).get('driver', ''),"
    "}))"
)

_GUIDANCE_PROBE = (
    "import os, sys; sys.path.insert(0, '.'); sys.path.insert(0, 'scripts');"
    "os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings');"
    "import django; django.setup();"
    "from django.db import connections;"
    "import db_preflight as p;"
    "rc = p._repair_guidance(connections['default'], '10.16.1.2', 'reseved_post_TEST',"
    " 'Migration admin.0001_initial is applied before its dependency accounts.0001_initial');"
    "print('rc=%s' % rc)"
)

_STRANGER_SETTINGS = '''\
import os
SECRET_KEY = "x"
DEBUG = True
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
]
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": os.environ["STRANGER_DB"]}}
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
'''


def _clean_env(**overrides):
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("DB_")
        and key not in ("APP_DB", "APP_DB_PATH", "DATABASE_URL", "STRANGER_DB", "DJANGO_SETTINGS_MODULE")
    }
    env.setdefault("DJANGO_DEBUG", "True")
    env.setdefault("DJANGO_SECRET_KEY", "test-only-key-0123456789abcdef")
    env.update(overrides)
    return env


def _python(args, env):
    return subprocess.run(
        [sys.executable, *args],
        cwd=str(BASE_DIR),
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )


def _make_stranger_db(db_path):
    """قاعدة تطبيق Django آخر يستخدم auth.User: admin.0001 مسجّل بلا accounts.0001."""
    workdir = Path(tempfile.mkdtemp())
    (workdir / "stranger_settings.py").write_text(_STRANGER_SETTINGS, encoding="utf-8")
    env = _clean_env(STRANGER_DB=str(db_path))
    env["PYTHONPATH"] = str(workdir)
    env["DJANGO_SETTINGS_MODULE"] = "stranger_settings"
    result = _python(["-m", "django", "migrate", "--skip-checks", "--noinput"], env)
    assert result.returncode == 0, result.stdout + result.stderr
    return db_path


def _admin_rows(db_path):
    import sqlite3

    conn = sqlite3.connect(str(db_path))
    try:
        return sorted(r[0] for r in conn.execute("SELECT name FROM django_migrations WHERE app='admin'"))
    finally:
        conn.close()


class LocalSqliteModeTests(SimpleTestCase):
    def test_default_engine_unchanged_without_app_db(self):
        result = _python(["-c", _SETTINGS_PROBE], _clean_env(**MSSQL_ENV))
        if "pyodbc" in result.stderr:
            # جهاز بلا pyodbc: إعدادات mssql نفسها تتوقف قبل بناء DATABASES، وهذا سلوك
            # إصلاح الدرايفر المستقل؛ لا علاقة له بالوضع المحلي.
            self.skipTest("pyodbc غير مثبّت في هذه البيئة")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(data["engine"], "mssql")
        self.assertFalse(data["local"])
        self.assertEqual(data["driver"], "ODBC Driver 17 for SQL Server")

    def test_app_db_sqlite_is_opt_in(self):
        result = _python(["-c", _SETTINGS_PROBE], _clean_env(APP_DB="sqlite", **MSSQL_ENV))
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(data["engine"], "django.db.backends.sqlite3")
        self.assertTrue(data["local"])
        self.assertTrue(data["name"].endswith("local.sqlite3"), data["name"])
        self.assertEqual(data["reports"], "django.db.backends.sqlite3")

    def test_app_db_path_override(self):
        target = Path(tempfile.mkdtemp()) / "custom-local.sqlite3"
        result = _python(
            ["-c", _SETTINGS_PROBE],
            _clean_env(APP_DB="sqlite", APP_DB_PATH=str(target), **MSSQL_ENV),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(data["name"], str(target))

    def test_app_db_sqlite_ignores_database_url(self):
        result = _python(
            ["-c", _SETTINGS_PROBE],
            _clean_env(
                APP_DB="sqlite",
                DATABASE_URL="postgresql://user:pass@example.invalid:5432/dbname",
                **MSSQL_ENV,
            ),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(data["engine"], "django.db.backends.sqlite3")


class PreflightTests(SimpleTestCase):
    def test_quiet_when_local_mode_is_set(self):
        result = _python([str(PREFLIGHT)], _clean_env(APP_DB="sqlite", **MSSQL_ENV))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("APP_DB=sqlite", result.stdout)

    def test_quiet_for_plain_sqlite_run(self):
        result = _python([str(PREFLIGHT)], _clean_env(DB_ENGINE="sqlite"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "")

    def test_unreachable_sql_server_is_one_arabic_line(self):
        result = _python([str(PREFLIGHT)], _clean_env(**MSSQL_ENV))
        self.assertEqual(result.returncode, 4, result.stdout + result.stderr)
        output = (result.stdout + result.stderr).strip()
        self.assertNotIn("Traceback", output)
        lines = [line for line in output.splitlines() if line.strip()]
        self.assertEqual(len(lines), 1, output)
        self.assertIn("لم يُجرَ أي تعديل", lines[0])

    def test_inconsistent_history_prints_ordered_repair_steps(self):
        db_path = _make_stranger_db(Path(tempfile.mkdtemp()) / "test_broken.sqlite3")
        env = _clean_env(DB_ENGINE="sqlite", SQLITE_PATH=str(db_path))
        result = _python(["-c", _GUIDANCE_PROBE], env)
        self.assertEqual(result.returncode, 0, result.stderr)
        output = result.stdout
        self.assertIn("rc=3", output)
        self.assertNotIn("Traceback", output)
        self.assertIn("fix_migration_history --apply", output)
        self.assertIn("migrate --fake-initial --noinput", output)
        self.assertIn("BACKUP DATABASE", output)
        self.assertIn("لم يُجرَ أي تعديل", output)


class FixMigrationHistoryTests(SimpleTestCase):
    def test_dry_run_writes_nothing(self):
        db_path = _make_stranger_db(Path(tempfile.mkdtemp()) / "test_dryrun.sqlite3")
        before = _admin_rows(db_path)
        env = _clean_env(DB_ENGINE="sqlite", SQLITE_PATH=str(db_path))
        result = _python(["manage.py", "fix_migration_history"], env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("معاينة فقط", result.stdout)
        self.assertIn("admin.0001_initial", result.stdout)
        self.assertEqual(_admin_rows(db_path), before)

    def test_apply_then_fake_initial_repairs_history(self):
        db_path = _make_stranger_db(Path(tempfile.mkdtemp()) / "test_repair.sqlite3")
        env = _clean_env(DB_ENGINE="sqlite", SQLITE_PATH=str(db_path))

        applied = _python(["manage.py", "fix_migration_history", "--apply"], env)
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        self.assertIn("أُصلح السجل", applied.stdout)
        self.assertEqual(_admin_rows(db_path), [])

        migrated = _python(["manage.py", "migrate", "--fake-initial", "--noinput"], env)
        self.assertEqual(migrated.returncode, 0, migrated.stdout + migrated.stderr)

        checked = _python(["manage.py", "migrate", "--check"], env)
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        self.assertEqual(len(_admin_rows(db_path)), 3)

    def test_apply_refuses_a_database_not_named_as_a_test_copy(self):
        db_path = _make_stranger_db(Path(tempfile.mkdtemp()) / "reseved_post.sqlite3")
        before = _admin_rows(db_path)
        env = _clean_env(DB_ENGINE="sqlite", SQLITE_PATH=str(db_path))
        result = _python(["manage.py", "fix_migration_history", "--apply"], env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("نسخة اختبار", result.stdout + result.stderr)
        self.assertEqual(_admin_rows(db_path), before)

    def test_records_missing_accounts_chain_when_schema_exists(self):
        db_path = Path(tempfile.mkdtemp()) / "test_ours.sqlite3"
        env = _clean_env(DB_ENGINE="sqlite", SQLITE_PATH=str(db_path))
        migrated = _python(["manage.py", "migrate", "--noinput"], env)
        self.assertEqual(migrated.returncode, 0, migrated.stdout + migrated.stderr)

        strip = (
            "import sqlite3, sys;"
            "c = sqlite3.connect(sys.argv[1]);"
            "c.execute(\"DELETE FROM django_migrations WHERE app='accounts'\");"
            "c.commit(); c.close()"
        )
        self.assertEqual(_python(["-c", strip, str(db_path)], env).returncode, 0)

        applied = _python(["manage.py", "fix_migration_history", "--apply"], env)
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        self.assertIn("6 تسجيل", applied.stdout)

        checked = _python(["manage.py", "migrate", "--check"], env)
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
