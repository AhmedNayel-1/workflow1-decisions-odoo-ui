# -*- coding: utf-8 -*-
"""فحص مسبق لقاعدة البيانات قبل أي ترحيل (migrate).

الغرض: ألا يرى المسؤول تتبّع Django طويلاً. حين تكون قاعدة SQL Server المضبوطة
غير متاحة أو سجل ترحيلاتها غير متسق، يطبع هذا السكربت بالعربية سبب العطل
والخطوات المرتّبة لإصلاحه على نسخة الاختبار.

مبادئ ثابتة:
- لا يكتب شيئاً في قاعدة البيانات. كل خطواته قراءة فقط: جرد الدرايفرات المثبّتة،
  محاولة اتصال، وقراءة جدول django_migrations عبر فاحص Django نفسه.
- رموز الخروج: 0 = ابدأ التشغيل كما هو مضبوط، 3 = سجل ترحيلات غير متسق،
  4 = درايفر أو اتصال غير متاح.

الاستخدام من المشغّل (run_server.bat):
    python scripts\\db_preflight.py
"""
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# ترتيب الدرايفرات المعروفة على Windows، من الأحدث إلى الأقدم.
KNOWN_DRIVERS = (
    "ODBC Driver 18 for SQL Server",
    "ODBC Driver 17 for SQL Server",
    "ODBC Driver 13 for SQL Server",
    "ODBC Driver 11 for SQL Server",
    "SQL Server Native Client 11.0",
    "SQL Server",
)

EXIT_INCONSISTENT_HISTORY = 3
EXIT_SHARED_DB_UNREACHABLE = 4

UNTOUCHED = "لم يُجرَ أي تعديل على قاعدة البيانات المشتركة."


def _load_env() -> None:
    """تحميل .env كما تفعل الإعدادات، دون تجاوز متغيرات البيئة المضبوطة مسبقاً."""
    env_file = BASE_DIR / ".env"
    if not env_file.is_file():
        return
    try:
        from dotenv import load_dotenv  # type: ignore

        load_dotenv(env_file)
        return
    except Exception:
        pass
    # بديل بسيط بلا حزم خارجية: KEY=VALUE مع تجاهل التعليقات والاقتباسات.
    try:
        for raw in env_file.read_text(encoding="utf-8-sig").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except OSError:
        return


def _one_line(message: str) -> str:
    """سطر واحد دائماً: لا أسطر جديدة ولا مسافات مكرّرة."""
    return " ".join(str(message).replace("\r", " ").replace("\n", " ").split())


def _problem(message: str, code: int = EXIT_SHARED_DB_UNREACHABLE) -> int:
    print(_one_line(message), flush=True)
    return code


def _pick_driver(configured: str, installed: list) -> str:
    """أول درايفر متاح فعلياً: المضبوط أولاً ثم القائمة المعروفة."""
    wanted = [configured] if configured else []
    wanted.extend(KNOWN_DRIVERS)
    by_lower = {name.strip().lower(): name for name in installed}
    for name in wanted:
        hit = by_lower.get(name.strip().lower())
        if hit:
            return hit
    return ""


def _ensure_django() -> None:
    """تهيئة Django مرة واحدة لقراءة سجل الترحيلات (بلا أي كتابة)."""
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    if str(BASE_DIR) not in sys.path:
        sys.path.insert(0, str(BASE_DIR))
    import django
    from django.apps import apps

    if not apps.ready:
        django.setup()


def _repair_guidance(connection, host: str, database: str, detail: str) -> int:
    """شرح الخلل والخطوات المرتّبة لإصلاحه على نسخة الاختبار، بلا أي كتابة."""
    _ensure_django()
    from django.apps import apps
    from django.conf import settings

    tables = set(connection.introspection.table_names())
    user_table = apps.get_model(settings.AUTH_USER_MODEL)._meta.db_table
    ours = user_table in tables
    if ours:
        follow_up = "python manage.py migrate --noinput"
        shape = "المخطط هو مخطط هذا التطبيق، والنقص في سجل الترحيلات فقط."
    else:
        follow_up = "python manage.py migrate --fake-initial --noinput"
        shape = (
            "جدول «%s» غير موجود: القاعدة تحمل مخطط تطبيق آخر (auth.User)، "
            "وسيُنشئ migrate جداول تطبيقنا." % user_table
        )

    lines = [
        "سجل ترحيلات قاعدة SQL Server غير متسق: %s" % _one_line(detail),
        "Django يرفض أي migrate (حتى --fake) قبل إصلاح السجل. %s" % UNTOUCHED,
        "التشخيص: %s" % shape,
        "",
        "الخطوات على نسخة الاختبار «%s» فقط، بالترتيب:" % database,
        " 0) خذ نسخة احتياطية:",
        '    sqlcmd -S %s -U sa -d %s -Q "BACKUP DATABASE %s TO DISK=\'D:\\backup\\%s_before_fix.bak\'"'
        % (host, database, database, database),
        " 1) اعرض الخطة بلا أي كتابة:",
        "    python manage.py fix_migration_history",
        " 2) نفّذ إصلاح السجل (يكتب في جدول django_migrations فقط):",
        "    python manage.py fix_migration_history --apply",
        " 3) طبّق ما بقي من الترحيلات:",
        "    %s" % follow_up,
        " 4) تحقّق:",
        "    python manage.py migrate --check",
        "    python manage.py showmigrations --plan",
        "",
        "التراجع: استعد النسخة الاحتياطية، أو أعِد صفوف django_migrations كما كانت.",
    ]
    print("\n".join(lines), flush=True)
    return EXIT_INCONSISTENT_HISTORY


def _check_mssql(host: str, port: str, database: str) -> int:
    """درايفر مثبّت + اتصال ممكن + سجل ترحيلات متسق، وكلها للقراءة فقط."""
    try:
        import pyodbc  # type: ignore
    except Exception:
        return _problem(
            "حزمة pyodbc غير مثبّتة على هذا الجهاز، فلا يمكن الاتصال بقاعدة SQL Server المضبوطة. "
            + UNTOUCHED
        )

    configured = os.environ.get("DB_ODBC_DRIVER", "").strip()
    installed = [str(d) for d in pyodbc.drivers()]
    driver = _pick_driver(configured, installed)
    if not driver:
        named = configured or "ODBC Driver 17 for SQL Server"
        return _problem(
            "لا يوجد أي درايفر SQL Server مثبّت على هذا الجهاز (المطلوب: «%s»)، "
            "فلا يمكن الاتصال بقاعدة %s على %s. %s" % (named, database, host, UNTOUCHED)
        )

    conn_str = (
        "DRIVER={%s};SERVER=%s,%s;DATABASE=%s;UID=%s;PWD=%s;"
        "TrustServerCertificate=yes;Connection Timeout=5;"
        % (
            driver,
            host,
            port,
            database,
            os.environ.get("DB_USER", ""),
            os.environ.get("DB_PASSWORD", ""),
        )
    )
    try:
        connection = pyodbc.connect(conn_str, timeout=5, autocommit=True)
    except Exception as exc:
        return _problem(
            "تعذّر الاتصال بقاعدة SQL Server «%s» على %s:%s بالدرايفر «%s»: %s. %s"
            % (database, host, port, driver, str(exc)[:180], UNTOUCHED)
        )

    try:
        _ensure_django()
        from django.db.migrations.exceptions import InconsistentMigrationHistory
        from django.db.migrations.loader import MigrationLoader

        try:
            loader = MigrationLoader(connection, ignore_no_migrations=True)
            loader.check_consistent_history(connection)
        except InconsistentMigrationHistory as exc:
            return _repair_guidance(connection, host, database, str(exc))
        except Exception as exc:  # أي فشل آخر في الفحص: لا نعطّل التشغيل العادي.
            return _problem(
                "تعذّر فحص سجل ترحيلات قاعدة SQL Server «%s»: %s. %s"
                % (database, str(exc)[:180], UNTOUCHED)
            )
    finally:
        try:
            connection.close()
        except Exception:
            pass
    return 0


def main() -> int:
    _load_env()

    app_db = os.environ.get("APP_DB", "").strip().lower()
    if app_db == "sqlite":
        print(
            _one_line(
                "الوضع المحلي على SQLite مفعّل (APP_DB=sqlite): لن يتصل التطبيق بقاعدة الخادم المشتركة."
            ),
            flush=True,
        )
        return 0

    engine = os.environ.get("DB_ENGINE", "sqlite").strip().lower()
    if os.environ.get("DATABASE_URL", "").strip() or engine != "mssql":
        # SQLite أو PostgreSQL: لا شيء من SQL Server يُفحص هنا.
        return 0

    host = os.environ.get("DB_HOST", "localhost").strip() or "localhost"
    port = os.environ.get("DB_PORT", "1433").strip() or "1433"
    database = os.environ.get("DB_NAME", "CorrespondenceDB").strip() or "CorrespondenceDB"
    return _check_mssql(host, port, database)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except BaseException as exc:  # لا تتبّع بايثون أمام المستخدم أبداً.
        print(
            _one_line("تعذّر فحص قاعدة البيانات المضبوطة: %s. %s" % (str(exc)[:180], UNTOUCHED)),
            flush=True,
        )
        sys.exit(EXIT_SHARED_DB_UNREACHABLE)
