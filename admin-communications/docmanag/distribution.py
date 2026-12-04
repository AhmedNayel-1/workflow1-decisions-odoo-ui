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
        ids = set(ids) | _unit_wide_scope(user)
        return ids
    except Exception:
        return set()


def _unit_wide_scope(user):
    """المدير العام والمشرف وسكرتارية أي جهة: كل موظفي جهتهم ووحداتها الفرعية (كل الأقسام بموظفيها)."""
    from django.contrib.auth import get_user_model
    from accounts.models import UserRoleAssignment
    own = getattr(user, "current_unit", None)
    if own is None:
        return set()
    if not UserRoleAssignment.objects.filter(user=user, is_active=True,
                                             role__code__in=["GENERAL_MANAGER", "SECRETARIAT", "SUPERVISOR"]).exists():
        return set()
    unit_ids = own.get_descendant_ids() | {own.id}
    return set(get_user_model().objects.filter(is_active=True, employee__current_unit_id__in=unit_ids)
               .exclude(id=user.id).values_list("id", flat=True))


def scope_tree(users):
    """شجرة: وحدة (قسم) > موظفوها ووحداتها الفرعية. users: قائمة مستخدمين ضمن النطاق."""
    from organization.models import OrgUnit
    by_unit = {}
    for u in users:
        emp = getattr(u, "employee", None)
        uid = emp.current_unit_id if emp else None
        by_unit.setdefault(uid, []).append(u)
    units = {}
    frontier = [k for k in by_unit if k]
    while frontier:
        found = OrgUnit.objects.filter(id__in=[i for i in frontier if i not in units])
        frontier = []
        for o in found:
            units[o.id] = o
            if o.parent_id and o.parent_id not in units:
                frontier.append(o.parent_id)
    kids = {}
    for o in units.values():
        kids.setdefault(o.parent_id if o.parent_id in units else None, []).append(o.id)

    def node(uid):
        o = units[uid]
        return {"id": o.id, "name": o.name,
                "users": [{"id": str(x.pk), "name": x.first_name or x.username}
                          for x in sorted(by_unit.get(uid, []), key=lambda x: x.first_name or x.username)],
                "children": [node(c) for c in sorted(kids.get(uid, []), key=lambda i: units[i].name)]}
    roots = [node(i) for i in sorted(kids.get(None, []), key=lambda i: units[i].name)]
    while len(roots) == 1 and not roots[0]["users"] and roots[0]["children"]:
        roots = roots[0]["children"]
    loose = by_unit.get(None, [])
    if loose:
        roots.append({"name": "بدون قسم", "users": [{"id": str(x.pk), "name": x.first_name or x.username} for x in loose], "children": []})
    return roots


def favorite_ids(user):
    from .models import ExecutorFavorite
    return list(ExecutorFavorite.objects.filter(owner=user).values_list("target_id", flat=True))


def _unit_user_ids(tree):
    """unit id -> كل ids المستخدمين ضمن نطاقه في الشجرة (مع الوحدات الفرعية)."""
    out = {}

    def walk(n):
        ids = [u["id"] for u in n["users"]]
        for c in n["children"]:
            ids += walk(c)
        if n.get("id"):
            out[n["id"]] = ids
        return ids
    for r in tree:
        walk(r)
    return out


def groups_data(user, tree=()):
    """المجموعة = الأعضاء المحفوظون + الحالي من موظفي الأقسام المحفوظة كاملة (يدخل الجديد تلقائياً)."""
    from .models import ExecutorGroup
    um = _unit_user_ids(tree)
    res = []
    for g in ExecutorGroup.objects.filter(owner=user).order_by("name"):
        ids = [str(i) for i in g.members.values_list("id", flat=True)]
        for uid in g.units.values_list("id", flat=True):
            for x in um.get(uid, []):
                if x not in ids:
                    ids.append(x)
        res.append({"id": g.id, "name": g.name, "ids": ids})
    return res


def form_context(user, users_list):
    scope = executor_scope_ids(user)
    users = list(users_list)
    for p in users:
        p.in_scope = p.pk in scope
    in_scope = [p for p in users if p.in_scope]
    tree = scope_tree(in_scope)
    from core.models import ConfidentialityLevel
    from . import numbering
    _k, _y = numbering.current()
    from . import classification as _cl
    return {"classification_choices": _cl.choices(), "classification_default": _cl.default_id(), "numbering_current_label": numbering.label(_y, _k), "conf_levels": list(ConfidentialityLevel.objects.filter(is_active=True).order_by("rank", "id")),
            "users_list": users, "executor_favs": favorite_ids(user), "scope_count": len(scope),
            "scope_tree": tree, "executor_groups": groups_data(user, tree)}
