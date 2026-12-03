"""نطاق توزيع المنفذين في الأرشيف: نفس قواعد التوجيه للأسفل في الاتصالات الإدارية."""


def executor_scope_ids(user):
    """معرّفات المستخدمين الذين يحق لهذا المستخدم توزيع القرار عليهم (ضمن نطاقه)."""
    try:
        from accounts.services import PermissionService
        from core.models import ConfidentialityLevel
        from subjects.models import Subject
        own = getattr(user, "current_unit", None)
        sector = own.sector if own is not None else None
        if sector is None:
            from organization.models import Sector
            sector = Sector.objects.filter(is_active=True).first()
        conf = ConfidentialityLevel.objects.filter(is_active=True).order_by("rank").first()
        if sector is None or conf is None:
            return set()
        probe = Subject(sector=sector, confidentiality=conf, org_unit=own,
                        origin_type=Subject.OriginType.INTERNAL)
        ids, _units, _root = PermissionService.get_incoming_routing_scope(user, probe)
        ids = set(ids)
        if not ids:
            ids = _secretariat_unit_scope(user)
        return ids
    except Exception:
        return set()


def _secretariat_unit_scope(user):
    """سكرتارية القسم بلا تفويض: موظفو قسمها (ووحداته الفرعية) النشطون، مثل مشرف القسم."""
    from django.contrib.auth import get_user_model
    from accounts.models import UserRoleAssignment
    own = getattr(user, "current_unit", None)
    if own is None:
        return set()
    if not UserRoleAssignment.objects.filter(user=user, is_active=True, role__code="SECRETARIAT").exists():
        return set()
    unit_ids = own.get_descendant_ids() | {own.id}
    return set(get_user_model().objects.filter(is_active=True, employee__current_unit_id__in=unit_ids)
               .exclude(id=user.id).values_list("id", flat=True))


def favorite_ids(user):
    from .models import ExecutorFavorite
    return list(ExecutorFavorite.objects.filter(owner=user).values_list("target_id", flat=True))


def form_context(user, users_list):
    scope = executor_scope_ids(user)
    users = list(users_list)
    for p in users:
        p.in_scope = p.pk in scope
    return {"users_list": users, "executor_favs": favorite_ids(user), "scope_count": len(scope)}
