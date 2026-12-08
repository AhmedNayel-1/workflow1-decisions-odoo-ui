"""حل اسم درايفر ODBC لـ SQL Server مقابل الدرايفرات المثبتة فعلاً على الجهاز.

عندما لا يطابق الاسم المضبوط في OPTIONS أي درايفر مثبت، يرفع pyodbc الخطأ:

    InterfaceError: ('IM002', '[IM002] [Microsoft][ODBC Driver Manager]
    Data source name not found and no default driver specified')

ويصل للمستخدم كتتبّع طويل من داخل Django (mssql/base.py) بلا سبب واضح.
هذا الملف يتحقق من الاسم قبل بناء الاتصال:

* الاسم المضبوط مثبت : يُستخدم كما هو دون أي تغيير أو تنبيه.
* غير مثبت : يُستخدم أول درايفر SQL Server مثبت حسب ترتيب ``FALLBACK_DRIVERS``
  مع سطر تنبيه واحد يذكر الاسم المضبوط والاسم المستخدم.
* لا يوجد أي درايفر : رسالة عربية واحدة تحدد الاسم الناقص ورابط التحميل،
  بدل IM002 من عمق Django.
"""
from __future__ import annotations

import logging
import os

logger = logging.getLogger(__name__)

# الاسم الافتراضي عندما لا يُضبط الدرايفر في البيئة.
DEFAULT_DRIVER = "ODBC Driver 17 for SQL Server"

# ترتيب البدائل: الأحدث أولاً، ثم الأقدم، ثم الدرايفر القديم العام.
FALLBACK_DRIVERS = (
    "ODBC Driver 18 for SQL Server",
    "ODBC Driver 17 for SQL Server",
    "ODBC Driver 13 for SQL Server",
    "SQL Server Native Client 11.0",
    "SQL Server",
)

# رابط التحميل الرسمي من مايكروسوفت، يُذكر في رسالة الخطأ.
DOWNLOAD_URL = (
    "https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server"
)

# الحزمة التي تجلب pyodbc (وربط Django بـ SQL Server).
PIP_HINT = "pip install -r requirements-sqlserver.txt"


class OdbcDriverError(RuntimeError):
    """لا يوجد درايفر ODBC صالح لـ SQL Server على هذا الجهاز."""


def _normalize(name: str) -> str:
    """توحيد الاسم للمقارنة: بلا أقواس معقوفة، وبلا فروق حالة أو مسافات زائدة."""
    return " ".join(str(name or "").replace("{", " ").replace("}", " ").split()).casefold()


def installed_drivers() -> list[str]:
    """أسماء درايفرات ODBC التي يراها pyodbc على هذا الجهاز."""
    try:
        import pyodbc  # type: ignore
    except ImportError as exc:
        raise OdbcDriverError(
            "لم يبدأ تشغيل المنظومة: حزمة pyodbc غير مثبتة، ولا يمكن قراءة درايفرات ODBC المثبتة.\n"
            f"ثبّتها بأمر: {PIP_HINT}"
        ) from exc
    try:
        return [str(name) for name in pyodbc.drivers()]
    except Exception:  # أي فشل في القراءة يُعامل كقائمة فارغة، والرسالة التالية أوضح
        return []


def resolve_driver(
    configured: str,
    *,
    label: str = "DB_ODBC_DRIVER",
    installed: list[str] | None = None,
) -> str:
    """يرجع اسم درايفر صالحاً للاستخدام، أو يرفع OdbcDriverError برسالة واضحة.

    ``installed`` يُمرَّر في الاختبارات فقط؛ في التشغيل العادي تُقرأ القائمة من pyodbc.
    """
    available = installed_drivers() if installed is None else [str(n) for n in installed]
    configured = str(configured or "").strip() or DEFAULT_DRIVER

    by_normalized = {_normalize(name): name for name in available if str(name).strip()}
    if _normalize(configured) in by_normalized:
        # مثبت كما هو مضبوط: لا تغيير ولا تنبيه.
        return configured

    for candidate in FALLBACK_DRIVERS:
        chosen = by_normalized.get(_normalize(candidate))
        if chosen:
            logger.warning(
                '[تنبيه] الدرايفر المضبوط في %s ("%s") غير مثبت على هذا الجهاز؛ '
                'سيُستخدم "%s" بدلاً منه.',
                label,
                configured,
                chosen,
            )
            return chosen

    raise OdbcDriverError(
        "لم يبدأ تشغيل المنظومة: لا يوجد أي درايفر ODBC لـ SQL Server مثبت على هذا الجهاز.\n"
        f'الاسم المضبوط في {label}: "{configured}"\n'
        "الأسماء التي يبحث عنها التطبيق بالترتيب: "
        + "، ".join(f'"{name}"' for name in FALLBACK_DRIVERS)
        + "\n"
        f"ثبّت أحدها من: {DOWNLOAD_URL}\n"
        "ثم أعد تشغيل الخادم."
    )


def from_environment(
    variable: str = "DB_ODBC_DRIVER",
    *,
    installed: list[str] | None = None,
) -> str:
    """يقرأ اسم الدرايفر من متغير البيئة (مع الافتراضي) ثم يحلّه مقابل المثبت."""
    return resolve_driver(
        os.environ.get(variable, DEFAULT_DRIVER),
        label=variable,
        installed=installed,
    )
