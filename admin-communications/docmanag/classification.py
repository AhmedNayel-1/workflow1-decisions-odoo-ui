"""تصنيف القرار (إداري / تنفيذي) = العمود القديم orders_post.order_kind_id → الجدول docmanag_orderkind.
لا عمود جديد: نضيف صفّي «إداري» و«تنفيذي» لجدول التصنيفات إن لم يوجدا (آمن للتكرار)."""
NAMES = ("إداري", "تنفيذي")
DEFAULT_NAME = NAMES[0]


def ensure_rows():
    from .models import Orderkind
    out = []
    for n in NAMES:
        o = Orderkind.objects.filter(OrderkindName=n).order_by("id").first()
        if o is None:
            o = Orderkind.objects.create(OrderkindName=n, myfiles="")
        out.append(o)
    return out


def choices():
    """[(id, name)] لإداري وتنفيذي فقط."""
    from .models import Orderkind
    rows = {o.OrderkindName: o for o in Orderkind.objects.filter(OrderkindName__in=NAMES).order_by("-id")}
    if len(rows) < len(NAMES):
        ensure_rows()
        rows = {o.OrderkindName: o for o in Orderkind.objects.filter(OrderkindName__in=NAMES).order_by("-id")}
    return [(rows[n].id, n) for n in NAMES]


def default_id():
    return choices()[0][0]


def parse(raw, current=None):
    """يرجع (Orderkind أو None، صحيح؟). الفارغ مقبول. المسموح: إداري/تنفيذي أو القيمة الحالية للقرار نفسه."""
    from .models import Orderkind
    raw = str(raw or "").strip()
    if not raw:
        return None, True
    if not raw.isdigit():
        return None, False
    o = Orderkind.objects.filter(id=int(raw)).first()
    if o is None:
        return None, False
    if o.OrderkindName in NAMES or (current is not None and o.id == current):
        return o, True
    return None, False


def label(order):
    k = getattr(order, "order_kind", None)
    return k.OrderkindName if k else ""
