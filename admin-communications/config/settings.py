"""
إعدادات Django لمنظومة السكرتارية والمراسلات والأرشفة والدورة المستندية.
"""
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

_DEV_SECRET_KEY = "dev-only-insecure-key-replace-in-env-file-before-production"
_PLACEHOLDER_KEYS = {"", _DEV_SECRET_KEY, "replace-with-a-unique-random-key"}
DEBUG = os.environ.get("DJANGO_DEBUG", "False").lower() in ("1", "true", "yes")
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "").strip()
if SECRET_KEY in _PLACEHOLDER_KEYS:
    # خارج وضع التطوير لا يُسمح بمفتاح افتراضي معروف (إغلاق آمن). الاختبارات الآلية مستثناة.
    if not DEBUG and "test" not in sys.argv:
        # رسالة عربية واضحة بدل تتبّع بايثون: أول ما يواجهه المسؤول هو هذا الملف.
        print(
            "\n" + "=" * 72 + "\n"
            "لم تبدأ المنظومة: ملف الإعدادات غير موجود أو المفتاح السري غير مضبوط.\n"
            "المطلوب ملف باسم .env في هذا المسار:\n"
            "  %s\n"
            "ضع فيه سطرا مثل:\n"
            "  DJANGO_SECRET_KEY=<مفتاح سري طويل وعشوائي>\n"
            "ويمكنك نسخ النموذج .env.example باسم .env ثم تعديل القيم،\n"
            "أو التشغيل للتجربة فقط بمتغير DJANGO_DEBUG=True.\n" % (BASE_DIR / ".env")
            + "=" * 72 + "\n",
            file=sys.stderr,
        )
        raise SystemExit(1)
    SECRET_KEY = _DEV_SECRET_KEY
# المبدّل لا يعمل أبداً خارج DEBUG، حتى لو ضُبط المتغير صراحة (تحقق متعدد الطبقات).
ENABLE_DEV_ACCOUNT_SWITCHER = DEBUG and os.environ.get("ENABLE_DEV_ACCOUNT_SWITCHER", "True").lower() in ("1", "true", "yes")
# مبدّل حسابات العرض (للمعاينة التجريبية فقط): يُفعَّل صراحة بـ DEMO_ACCOUNT_SWITCHER=1، ويقتصر على حسابات العرض
# المذكورة في DEMO_SWITCH_USERNAMES (لا يظهر ولا يعمل لأي حساب آخر). مغلق افتراضياً.
# نص شريط الإرشاد أعلى شاشة التطبيقات (مكان واحد للتعديل؛ يمكن تغييره من متغير البيئة APPS_NOTICE_TEXT، ويُخفى إن كان فارغاً)
APPS_NOTICE_TEXT = os.environ.get("APPS_NOTICE_TEXT", "اختر التطبيق الذي تريد العمل عليه. لكل تطبيق قوائمه الخاصة داخله.")
DEMO_ACCOUNT_SWITCHER = os.environ.get("DEMO_ACCOUNT_SWITCHER", "").lower() in ("1", "true", "yes")
# القيمة الافتراضية "*" = كل المستخدمين (قرار أحمد)، وتبقى مقيّدة بالمعاينة فقط عبر DEMO_ACCOUNT_SWITCHER.
DEMO_SWITCH_USERNAMES = tuple(
    x.strip() for x in os.environ.get(
        "DEMO_SWITCH_USERNAMES", "*").split(",") if x.strip())
if DEMO_ACCOUNT_SWITCHER and not ENABLE_DEV_ACCOUNT_SWITCHER:
    ENABLE_DEV_ACCOUNT_SWITCHER = True

ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
    if h.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # تطبيقات المنظومة (Modular Monolith)
    "core",
    "organization",
    "accounts",
    "subjects",
    "documents",
    "workflow",
    "committees",
    "committee_engine",
    "decisions",
    "audit",
    "notifications",
    "reports",
    "chat",
    "followup",
    "docarchive",
    "adminlog",
    # أرشيف القرارات (مدمج داخل نفس المنظومة: دخول ومستخدمون وقاعدة بيانات واحدة)
    "docmanag",
    "managers",
    "api",
    "hr_decisions.apps.HrDecisionsConfig",
    "crispy_forms",
    "crispy_bootstrap4",
    "django_filters",
]

CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap4"
CRISPY_TEMPLATE_PACK = "bootstrap4"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "core.startup.StartupGateMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "core.modules.ModuleAccessMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.system_context",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# إعداد قاعدة البيانات (SQLite للتطوير المحلي / SQL Server للإنتاج)
DB_ENGINE = os.environ.get("DB_ENGINE", "sqlite").lower()

# ===== الوضع المحلي الآمن: APP_DB=sqlite =====
# يشغّل نسخة محلية على ملف SQLite بجانب التطبيق، بلا أي اتصال بقاعدة SQL Server المشتركة.
# المتغير يتجاوز كل ما هو مضبوط في .env لقاعدة البيانات، ولا يغيّر أي إعداد آخر.
# عند عدم ضبط APP_DB يبقى السلوك كما هو تماماً (السيرفر لا يتأثر).
APP_DB = os.environ.get("APP_DB", "").strip().lower()
LOCAL_SQLITE_MODE = APP_DB == "sqlite"
if LOCAL_SQLITE_MODE:
    DB_ENGINE = "sqlite"
    # ملف محلي منفصل بجانب التطبيق (لا يلمس قواعد التطوير الأخرى ولا قاعدة الخادم).
    os.environ["SQLITE_PATH"] = os.environ.get("APP_DB_PATH", "local.sqlite3")

_database_url = os.environ.get("DATABASE_URL", "").strip()
if LOCAL_SQLITE_MODE:
    # في الوضع المحلي نتجاهل DATABASE_URL صراحةً حتى لا يذهب التشغيل إلى قاعدة خارجية.
    _database_url = ""

if _database_url:
    # PostgreSQL عبر DATABASE_URL (مثلا قاعدة Render). مثال: postgresql://user:pass@host:5432/dbname
    from urllib.parse import urlparse, unquote

    _u = urlparse(_database_url)
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": unquote(_u.path.lstrip("/")),
            "USER": unquote(_u.username or ""),
            "PASSWORD": unquote(_u.password or ""),
            "HOST": _u.hostname or "",
            "PORT": str(_u.port or 5432),
            "CONN_MAX_AGE": 60,
            "OPTIONS": {"sslmode": os.environ.get("DB_SSLMODE", "require")},
        }
    }
elif DB_ENGINE == "mssql":
    from config.odbc_driver import from_environment as _resolve_odbc_driver

    DATABASES = {
        "default": {
            "ENGINE": "mssql",
            "NAME": os.environ.get("DB_NAME", "CorrespondenceDB"),
            "USER": os.environ.get("DB_USER", ""),
            "PASSWORD": os.environ.get("DB_PASSWORD", ""),
            "HOST": os.environ.get("DB_HOST", "localhost"),
            "PORT": os.environ.get("DB_PORT", "1433"),
            "OPTIONS": {
                # اسم الدرايفر يُقرأ من البيئة (DB_ODBC_DRIVER) ثم يُحلّ مقابل
                # الدرايفرات المثبتة فعلاً: الاسم المضبوط إن كان مثبتاً، وإلا
                # أول بديل متاح مع سطر تنبيه، وإلا رسالة واضحة بدل IM002.
                "driver": _resolve_odbc_driver("DB_ODBC_DRIVER"),
                "extra_params": "TrustServerCertificate=yes;",
            },
        }
    }
else:
    sqlite_path = os.environ.get("SQLITE_PATH", "db.sqlite3")
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": (Path(sqlite_path) if Path(sqlite_path).is_absolute() else BASE_DIR / sqlite_path),
            "OPTIONS": {
                "timeout": 20,
            },
        }
    }

# قاعدة بيانات التقارير الدورية (SQL Server الخاص بالشركة).
# بيانات الدخول تُقرأ من البيئة فقط ولا تُحفظ في المستودع.
REPORTS_DB_ENGINE = os.environ.get("REPORTS_DB_ENGINE", "").strip().lower()
if LOCAL_SQLITE_MODE:
    # الوضع المحلي لا يتصل بأي SQL Server: قاعدة التقارير تبقى غير مهيأة (SQLite محلي).
    REPORTS_DB_ENGINE = ""

if REPORTS_DB_ENGINE == "mssql":
    from config.odbc_driver import OdbcDriverError
    from config.odbc_driver import from_environment as _resolve_odbc_driver

    try:
        _reports_driver = _resolve_odbc_driver("REPORTS_DB_ODBC_DRIVER")
    except OdbcDriverError as _reports_driver_error:
        # قاعدة التقارير اختيارية: نقص الدرايفر لا يمنع تشغيل المنظومة،
        # ويظهر أثره عند الاتصال بها فقط. الرسالة تشرح السبب فوراً.
        print(_reports_driver_error, file=sys.stderr)
        _reports_driver = os.environ.get("REPORTS_DB_ODBC_DRIVER", "ODBC Driver 17 for SQL Server")

    DATABASES["reports"] = {
        "ENGINE": "mssql",
        "NAME": os.environ.get("REPORTS_DB_NAME", ""),
        "USER": os.environ.get("REPORTS_DB_USER", ""),
        "PASSWORD": os.environ.get("REPORTS_DB_PASSWORD", ""),
        "HOST": os.environ.get("REPORTS_DB_HOST", ""),
        "PORT": os.environ.get("REPORTS_DB_PORT", "1433"),
        "OPTIONS": {
            "driver": _reports_driver,
            "extra_params": os.environ.get("REPORTS_DB_EXTRA_PARAMS", "TrustServerCertificate=yes;"),
        },
    }
else:
    # غير مهيأة على هذا الجهاز: يبقى الاسم موجوداً حتى لا تتعطل الصفحات، وتظهر شاشة "قاعدة البيانات غير متاحة".
    DATABASES["reports"] = {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": str(BASE_DIR / "reports_not_configured.sqlite3"),
    }

AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "core:apps"
LOGOUT_REDIRECT_URL = "accounts:login"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "ar"
TIME_ZONE = "Africa/Cairo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]

# ملفات مرفوعة (مرفقات أرشيف القرارات وغيرها)
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# خدمة المسح المحلية (scanner_bridge): عنوانها كما يراه متصفح المستخدم.
# الافتراضي: نفس جهاز المستخدم. لو الاسكانر على جهاز السيرفر، ضع عنوانه هنا
# واضبط SCANNER_BRIDGE_TOKEN في الخدمة وفي البيئة.
SCANNER_BRIDGE_URL = os.environ.get("SCANNER_BRIDGE_URL", "http://127.0.0.1:8767")
SCANNER_BRIDGE_TOKEN = os.environ.get("SCANNER_BRIDGE_TOKEN", "")

# ملف رفيق المسح الذي يقدّمه التطبيق للتحميل من صفحة القرارات.
# ضع الملف في media/downloads/scanner_app.exe أو اضبط المسار في البيئة.
SCANNER_APP_PATH = os.environ.get("SCANNER_APP_PATH", str(BASE_DIR / "media" / "downloads" / "scanner_app.exe"))
STATIC_ROOT = BASE_DIR / "staticfiles"

# Render preview deploy: CSRF origins from env (comma separated), default Render domain
CSRF_TRUSTED_ORIGINS = [
    o.strip()
    for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if o.strip()
]
if not CSRF_TRUSTED_ORIGINS:
    CSRF_TRUSTED_ORIGINS = ["https://*.onrender.com"]

# عند النشر خلف وسيط ينهي TLS (مثل Render): فعّل عبر DJANGO_BEHIND_TLS_PROXY=True
if os.environ.get("DJANGO_BEHIND_TLS_PROXY", "False").lower() in ("1", "true", "yes"):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

STORAGES = {
    "default": {"BACKEND": "core.dbstorage.DatabaseStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

# خزينة الملفات المعزولة عن مجلدات التطبيق والويب لمنع الوصول المباشر
_vault_env = os.environ.get("SECURE_STORAGE_ROOT", "storage_vault")
SECURE_STORAGE_ROOT = (
    Path(_vault_env) if Path(_vault_env).is_absolute() else (BASE_DIR / _vault_env)
)
SECURE_STORAGE_ROOT.mkdir(parents=True, exist_ok=True)

# شكل اختيار اللجنة في «منح اللجان» بإعدادات المستخدم: OCCURRENCE يعرض رقم الانعقاد وسنته وتاريخه
# مع اسم اللجنة، وTYPE يعرض اسم النوع فقط. المنح نفسه يُخزَّن على اللجنة (النوع) في الحالتين.
COMMITTEE_GRANT_LABEL_SCOPE = os.environ.get("COMMITTEE_GRANT_LABEL_SCOPE", "OCCURRENCE").upper()

MAX_UPLOAD_SIZE_MB = int(os.environ.get("MAX_UPLOAD_SIZE_MB", "25"))
ALLOWED_UPLOAD_EXTENSIONS = {
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".bmp",
    ".svg",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".rtf",
    ".txt",
    ".csv",
    ".tsv",
    ".json",
    ".md",
    ".log",
    ".xml",
    ".yml",
    ".yaml",
    ".mp3",
    ".wav",
    ".ogg",
    ".m4a",
    ".mp4",
    ".webm",
    ".mov",
    ".zip",
    ".rar",
    ".7z",
    ".dwg",
    ".dxf",
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# إعدادات الأمان والجلسات
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = False
SESSION_COOKIE_AGE = 60 * 60 * 8  # 8 ساعات عمل
X_FRAME_OPTIONS = "SAMEORIGIN"
SECURE_CONTENT_TYPE_NOSNIFF = True

if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_BROWSER_XSS_FILTER = True

# --- النشر خلف وكيل HTTPS (Render وغيره) ---
_render_host = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "").strip()
if _render_host and _render_host not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(_render_host)
_csrf_origins = [o.strip() for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]
if _render_host:
    _csrf_origins.append("https://" + _render_host)
if _csrf_origins:
    CSRF_TRUSTED_ORIGINS = _csrf_origins
if os.environ.get("DJANGO_BEHIND_PROXY", "").lower() in ("1", "true", "yes"):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    USE_X_FORWARDED_HOST = True
# جلسات موقّعة في الكوكي: تبقى صالحة بعد إعادة تشغيل الخادم أو تصفير القرص المؤقت
# (يتطلب DJANGO_SECRET_KEY ثابتاً). تُفعّل بالمتغير ليبقى التركيب المحلي كما هو.
if os.environ.get("DJANGO_SIGNED_COOKIE_SESSIONS", "").lower() in ("1", "true", "yes"):
    SESSION_ENGINE = "django.contrib.sessions.backends.signed_cookies"


# بداية السنة المالية (شهر 1-12). الافتراضي يوليو. تُستخدم في «سنة الترقيم» للقرارات.
FISCAL_YEAR_START_MONTH = int(os.environ.get('FISCAL_YEAR_START_MONTH', '7'))


# خلفية صفحة الدخول: قيمة عامة يديرها مسؤول النظام عبر متغير البيئة LOGIN_BACKGROUND
# الافتراضي «تدرّج العلامة» (brand). الفاضى أو غير المعروف يرجع لنفس الافتراضى.
# القيم المقبولة: plum | charcoal | brand | watermark | split | glass
# الشكل الفاتح الأصلى للمعاينة فقط عبر ?bg=light
LOGIN_BACKGROUND = os.environ.get("LOGIN_BACKGROUND", "brand").strip()
