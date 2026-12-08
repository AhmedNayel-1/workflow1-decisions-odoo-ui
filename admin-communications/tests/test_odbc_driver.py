"""درايفر ODBC لـ SQL Server: حل الاسم مقابل المثبت فعلاً بدل IM002 من عمق Django."""
import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from config import odbc_driver

APP_DIR = Path(__file__).resolve().parent.parent
SQL17 = "ODBC Driver 17 for SQL Server"
SQL18 = "ODBC Driver 18 for SQL Server"
SQL13 = "ODBC Driver 13 for SQL Server"
NATIVE11 = "SQL Server Native Client 11.0"
LEGACY = "SQL Server"


class ResolveDriverTests(SimpleTestCase):
    """وحدة الحل نفسها: بدون pyodbc حقيقي (القائمة تُمرَّر صراحة)."""

    def test_installed_driver_is_used_unchanged_without_warning(self):
        with self.assertNoLogs(odbc_driver.logger, level="WARNING"):
            chosen = odbc_driver.resolve_driver(SQL17, installed=[SQL17, NATIVE11])
        self.assertEqual(chosen, SQL17)

    def test_configured_spelling_kept_when_it_is_installed(self):
        # الاسم المضبوط يُعاد كما هو (لا يُستبدل بهجاء pyodbc) عندما يكون مثبتاً.
        chosen = odbc_driver.resolve_driver(
            "{odbc driver 17 for sql server}", installed=[SQL17]
        )
        self.assertEqual(chosen, "{odbc driver 17 for sql server}")

    def test_missing_driver_falls_back_to_17_and_warns_once(self):
        with self.assertLogs(odbc_driver.logger, level="WARNING") as captured:
            chosen = odbc_driver.resolve_driver(SQL13, installed=[SQL17, NATIVE11, LEGACY])
        self.assertEqual(chosen, SQL17)
        self.assertEqual(len(captured.records), 1)
        line = captured.records[0].getMessage()
        self.assertIn(SQL13, line)   # الاسم المضبوط
        self.assertIn(SQL17, line)   # الاسم المستخدم
        self.assertNotIn("\n", line)  # سطر واحد

    def test_newest_installed_driver_wins(self):
        chosen = odbc_driver.resolve_driver(SQL13, installed=[SQL17, SQL18])
        self.assertEqual(chosen, SQL18)

    def test_native_client_used_when_it_is_the_only_one(self):
        chosen = odbc_driver.resolve_driver(SQL13, installed=[NATIVE11])
        self.assertEqual(chosen, NATIVE11)

    def test_legacy_sql_server_driver_is_last_resort(self):
        chosen = odbc_driver.resolve_driver(SQL13, installed=[LEGACY])
        self.assertEqual(chosen, LEGACY)

    def test_matching_ignores_case_and_spacing(self):
        chosen = odbc_driver.resolve_driver("odbc driver 17 for  sql server", installed=[SQL17])
        self.assertEqual(chosen, "odbc driver 17 for  sql server")

    def test_no_driver_at_all_raises_clear_error(self):
        with self.assertRaises(odbc_driver.OdbcDriverError) as ctx:
            odbc_driver.resolve_driver(SQL13, installed=[])
        message = str(ctx.exception)
        self.assertIn(SQL13, message)                      # الاسم الناقص
        self.assertIn(odbc_driver.DOWNLOAD_URL, message)   # من أين يُحمَّل
        self.assertIn(SQL17, message)                      # البدائل المطلوبة
        self.assertNotIn("IM002", message)

    def test_missing_pyodbc_gives_actionable_error(self):
        with mock.patch.dict(sys.modules, {"pyodbc": None}):
            with self.assertRaises(odbc_driver.OdbcDriverError) as ctx:
                odbc_driver.resolve_driver(SQL17)
        self.assertIn("requirements-sqlserver.txt", str(ctx.exception))

    def test_from_environment_reads_override(self):
        with mock.patch.dict(os.environ, {"DB_ODBC_DRIVER": SQL18}):
            chosen = odbc_driver.from_environment("DB_ODBC_DRIVER", installed=[SQL18, SQL17])
        self.assertEqual(chosen, SQL18)

    def test_from_environment_defaults_to_17_when_unset(self):
        env = {k: v for k, v in os.environ.items() if k != "DB_ODBC_DRIVER"}
        with mock.patch.dict(os.environ, env, clear=True):
            chosen = odbc_driver.from_environment("DB_ODBC_DRIVER", installed=[SQL17])
        self.assertEqual(chosen, SQL17)


class SettingsWiringTests(SimpleTestCase):
    """الإعدادات نفسها: تشغيل منفصل حتى لا تتلوّث إعدادات بقية الاختبارات."""

    def run_settings(self, fake_drivers, env_extra, pyodbc_body=None):
        """يشغّل استيراد config.settings في عملية منفصلة مع pyodbc وهمي."""
        tmp = tempfile.mkdtemp()
        body = pyodbc_body or (
            "def drivers():\n    return %r\n" % (fake_drivers,)
        )
        Path(tmp, "pyodbc.py").write_text(textwrap.dedent(body), encoding="utf-8")

        env = {k: v for k, v in os.environ.items() if not k.startswith(("DB_", "REPORTS_DB_"))}
        env.pop("DATABASE_URL", None)
        env["PYTHONPATH"] = os.pathsep.join([tmp, str(APP_DIR)])
        env["DJANGO_DEBUG"] = "True"
        env.update(env_extra)

        code = (
            "import config.settings as s\n"
            "d = s.DATABASES['default']\n"
            "print('DRIVER=' + str(d.get('OPTIONS', {}).get('driver', '')))\n"
            "print('NAME=' + str(d['NAME']))\n"
            "print('HOST=' + str(d.get('HOST', '')))\n"
            "print('PORT=' + str(d.get('PORT', '')))\n"
            "print('USER=' + str(d.get('USER', '')))\n"
            "print('ENGINE=' + d['ENGINE'])\n"
        )
        return subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(APP_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )

    @staticmethod
    def value(stdout, key):
        for line in stdout.splitlines():
            if line.startswith(key + "="):
                return line.split("=", 1)[1]
        raise AssertionError(f"{key} غير موجود في الخرج: {stdout!r}")

    def test_missing_configured_driver_falls_back_with_one_warning(self):
        result = self.run_settings(
            [SQL17, NATIVE11, LEGACY],
            {
                "DB_ENGINE": "mssql",
                "DB_ODBC_DRIVER": SQL13,
                "DB_NAME": "reseved_post",
                "DB_HOST": "10.16.1.2",
                "DB_PORT": "1433",
                "DB_USER": "sa",
            },
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.value(result.stdout, "DRIVER"), SQL17)
        # بقية إعدادات الاتصال لا تتغير إطلاقاً.
        self.assertEqual(self.value(result.stdout, "NAME"), "reseved_post")
        self.assertEqual(self.value(result.stdout, "HOST"), "10.16.1.2")
        self.assertEqual(self.value(result.stdout, "PORT"), "1433")
        self.assertEqual(self.value(result.stdout, "USER"), "sa")
        warnings = [ln for ln in result.stderr.splitlines() if ln.strip()]
        self.assertEqual(len(warnings), 1, result.stderr)
        self.assertIn(SQL13, warnings[0])
        self.assertIn(SQL17, warnings[0])

    def test_installed_driver_leaves_settings_untouched(self):
        result = self.run_settings(
            [SQL17, NATIVE11],
            {"DB_ENGINE": "mssql", "DB_ODBC_DRIVER": SQL17},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.value(result.stdout, "DRIVER"), SQL17)
        self.assertEqual(result.stderr.strip(), "")

    def test_no_driver_installed_fails_with_clear_message_not_im002(self):
        result = self.run_settings(
            [],
            {"DB_ENGINE": "mssql", "DB_ODBC_DRIVER": SQL13},
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(SQL13, result.stderr)
        self.assertIn(odbc_driver.DOWNLOAD_URL, result.stderr)
        self.assertNotIn("IM002", result.stderr)

    def test_sqlite_run_never_imports_pyodbc(self):
        # تشغيل على SQLite لا يلمس إعدادات الدرايفر: pyodbc الوهمي هنا يفشل عند الاستيراد.
        result = self.run_settings(
            [],
            {},
            pyodbc_body="raise RuntimeError('pyodbc should not be imported on sqlite')\n",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.value(result.stdout, "ENGINE"), "django.db.backends.sqlite3")
