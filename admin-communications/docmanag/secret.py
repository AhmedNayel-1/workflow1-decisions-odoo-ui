"""سرية القرارات: نفس درجات السرية المستخدمة في المراسلات الإدارية (ConfidentialityLevel).

القاعدة (مطابقة لمنطق المراسلات):
- عادي أو بدون درجة: يراه أي مستخدم مسجّل.
- سري (rank 2): المنشئ، المنفذون المستلمون، مسؤول النظام، ومن دوره يحمل «الاطلاع على السري».
- سري للغاية (يمنع الاطلاع الهرمي): المنشئ، المنفذون المستلمون، مسؤول النظام،
  ورئيس مجلس الإدارة / المدير العام (دور يحمل «الاطلاع على السري للغاية»).
"""
from django.db.models import Q


def _is_admin(user):
    return bool(user.is_superuser or getattr(user, "is_system_admin", False))


TOP_SECRET_ROLES = ("CHAIRMAN", "GENERAL_MANAGER")


def _role_flag(user, flag):
    try:
        from accounts.models import UserRoleAssignment
        qs = UserRoleAssignment.objects.filter(user=user, is_active=True, **{"role__" + flag: True})
        if flag == "can_view_top_secret":
            qs = qs.filter(role__code__in=TOP_SECRET_ROLES)
        return qs.exists()
    except Exception:
        return False


def can_view_order(user, order):
    if not user or not user.is_authenticated:
        return False
    lvl = order.confidentiality
    if lvl is None or (lvl.rank or 1) <= 1 and not lvl.overrides_hierarchy:
        return True
    if _is_admin(user) or order.created_by_id == user.id:
        return True
    from .models import EmpReservers
    if EmpReservers.objects.filter(id=order.id, user_re_id=user.id).exists():
        return True
    if lvl.overrides_hierarchy or (lvl.rank or 1) >= 3:
        return _role_flag(user, "can_view_top_secret")
    return _role_flag(user, "can_view_confidential")


def visible_orders(qs, user):
    """يصفّي استعلام القرارات بحيث لا تظهر السرية لغير المصرح لهم."""
    if not user or not user.is_authenticated:
        return qs.none()
    if _is_admin(user):
        return qs
    from .models import EmpReservers
    normal = Q(confidentiality__isnull=True) | (Q(confidentiality__rank__lte=1) & Q(confidentiality__overrides_hierarchy=False))
    mine = Q(created_by_id=user.id) | Q(pk__in=EmpReservers.objects.filter(user_re_id=user.id).values("id"))
    cond = normal | mine
    if _role_flag(user, "can_view_confidential"):
        cond |= Q(confidentiality__rank=2, confidentiality__overrides_hierarchy=False)
    if _role_flag(user, "can_view_top_secret"):
        cond |= Q(confidentiality__rank__gte=2)
    return qs.filter(cond)
