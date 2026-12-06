"""نطاق توزيع المنفذين في الأرشيف: نفس قواعد التوجيه للأسفل في الاتصالات الإدارية."""


def _acting_unit_ids(user):
    """وحدات المستخدم الفعلية: من سجل الموظف، أو من إسنادات أدواره إن لم يكن له سجل موظف."""
    from accounts.models import UserRoleAssignment
    ids = set()
    own = getattr(user, "current_unit", None)
    if own is not None:
        ids.add(own.id)
    ids |= set(UserRoleAssignment.objects.filter(user=user, is_active=True, org_unit__isnull=False)
               .values_list("org_unit_id", flat=True))
    return ids


def _acting_unit(user):
    """الوحدة التي يُحسب عليها نطاق المستخدم: وحدة الموظف، وإلا وحدة إسناد الدور."""
    own = getattr(user, "current_unit", None)
    if own is not None:
        return own
    from organization.models import OrgUnit
    ids = _acting_unit_ids(user)
    if not ids:
        return None
    return OrgUnit.objects.filter(id__in=ids).order_by("id").first()


def _unit_and_descendants(unit_ids):
    from organization.models import OrgUnit
    out = set()
    for u in OrgUnit.objects.filter(id__in=list(unit_ids)):
        out |= set(u.get_descendant_ids()) | {u.id}
    return out


def _users_of_units(unit_ids):
    """المستخدمون النشطون المرتبطون بوحدات: بسجل الموظف أو بإسناد دور على الوحدة."""
    from django.contrib.auth import get_user_model
    from accounts.models import UserRoleAssignment
    if not unit_ids:
        return set()
    User = get_user_model()
    ids = set(User.objects.filter(is_active=True, employee__current_unit_id__in=list(unit_ids))
              .values_list("id", flat=True))
    ids |= set(UserRoleAssignment.objects.filter(is_active=True, org_unit_id__in=list(unit_ids))
               .values_list("user_id", flat=True))
    return ids


def executor_scope_ids(user):
    """معرّفات المستخدمين الذين يحق لهذا المستخدم توزيع القرار عليهم (ضمن نطاقه)."""
    try:
        from accounts.services import PermissionService
        from core.models import ConfidentialityLevel
        from subjects.models import Subject
        own = _acting_unit(user)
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
    """المدير العام والمشرف وسكرتارية أي جهة: كل مستخدمي جهتهم ووحداتها الفرعية (كل الأقسام بموظفيها)."""
    from accounts.models import UserRoleAssignment
    units = _acting_unit_ids(user)
    if not units:
        return set()
    if not UserRoleAssignment.objects.filter(user=user, is_active=True,
                                             role__code__in=["GENERAL_MANAGER", "SECRETARIAT", "SUPERVISOR"]).exists():
        return set()
    return _users_of_units(_unit_and_descendants(units)) - {user.id}


def scope_tree(users):
    """شجرة: وحدة (قسم) > موظفوها ووحداتها الفرعية. users: قائمة مستخدمين ضمن النطاق."""
    from organization.models import OrgUnit
    by_unit = {}
    for u in users:
        emp = getattr(u, "employee", None)
        uid = emp.current_unit_id if emp else None
        if uid is None:
            uid = (u.role_assignments.filter(is_active=True, org_unit__isnull=False)
                   .values_list("org_unit_id", flat=True).first())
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
                "users": [{"id": str(x.pk), "name": x.get_full_name() or x.username}
                          for x in sorted(by_unit.get(uid, []), key=lambda x: x.get_full_name() or x.username)],
                "children": [node(c) for c in sorted(kids.get(uid, []), key=lambda i: units[i].name)]}
    roots = [node(i) for i in sorted(kids.get(None, []), key=lambda i: units[i].name)]
    while len(roots) == 1 and not roots[0]["users"] and roots[0]["children"]:
        roots = roots[0]["children"]
    loose = by_unit.get(None, [])
    if loose:
        roots.append({"name": "بدون قسم", "users": [{"id": str(x.pk), "name": x.get_full_name() or x.username} for x in loose], "children": []})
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
    tree_all = scope_tree([p for p in users if getattr(p, "is_active", True)])
    unit = _acting_unit(user)
    scope_people = _users_of_units(_unit_and_descendants(_acting_unit_ids(user))) - {user.id}
    return {"tree_all": tree_all, "all_scope_label": (unit.name if unit is not None else ""),
            "all_scope_count": len(scope_people), "classification_choices": _cl.choices(), "classification_default": _cl.default_id(), "numbering_current_label": numbering.label(_y, _k), "conf_levels": list(ConfidentialityLevel.objects.filter(is_active=True).order_by("rank", "id")),
            "users_list": users, "executor_favs": favorite_ids(user), "scope_count": len(scope),
            "scope_tree": tree, "executor_groups": groups_data(user, tree)}
