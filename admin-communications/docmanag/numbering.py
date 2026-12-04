"""سنة ترقيم القرار: إعداد واحد عام (ميلادية أو مالية + قيمة السنة) يغيّره المسؤول فقط من الإدارة."""
CALENDAR, FISCAL = 1, 2


def label(year, kind):
    if year is None:
        return ""
    if kind == FISCAL:
        return "%s/%s" % (year, year + 1)
    return str(year)


def current():
    """(النوع، السنة) من الإعداد الحالي؛ أول مرة: ميلادية بسنة اليوم."""
    from datetime import date
    from .models import NumberingSetting
    obj, _ = NumberingSetting.objects.get_or_create(pk=1, defaults={"kind": CALENDAR, "year": date.today().year})
    return obj.kind, obj.year
