"""سنة ترقيم القرار: ميلادية أو مالية. بداية السنة المالية إعداد واحد: settings.FISCAL_YEAR_START_MONTH (افتراضي 7 = أول يوليو)."""
from django.conf import settings

CALENDAR, FISCAL = 1, 2


def fiscal_start_month():
    m = int(getattr(settings, "FISCAL_YEAR_START_MONTH", 7) or 7)
    return m if 1 <= m <= 12 else 7


def year_for(d, kind):
    """السنة المشتقة من تاريخ القرار حسب النوع. المالية = سنة بدايتها (يوليو 2026 -> 2026 وتُعرض 2026/2027)."""
    if kind == FISCAL:
        return d.year if d.month >= fiscal_start_month() else d.year - 1
    return d.year


def label(year, kind):
    if year is None:
        return ""
    if kind == FISCAL and fiscal_start_month() != 1:
        return "%s/%s" % (year, year + 1)
    return str(year)
