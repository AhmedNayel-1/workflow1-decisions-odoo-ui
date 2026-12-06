"""بيانات تجريبية وهمية فقط لاختبار أرشيف المستندات: هيكل بخمس طبقات وقطاعين."""
from accounts.models import Role, User, UserRoleAssignment
from organization.models import Employee, OrgUnit, OrgUnitType, Sector

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"

# الدور -> (اسم الوحدة، هل هو مسؤول الوحدة)
ROLES = ["employee", "secretary", "colleague", "section_head", "dept_head", "general_manager", "sector_head", "other_sector", "admin"]


def build():
    sa = Sector.objects.create(code="SA", name="القطاع أ")
    sb = Sector.objects.create(code="SB", name="القطاع ب")
    ty = OrgUnitType.objects.create(code="T", name="نوع", level_order=1)
    mk = lambda code, name, sec, parent=None: OrgUnit.objects.create(code=code, name=name, unit_type=ty, sector=sec, parent=parent)
    hq = mk("HQ", "رئاسة القطاع أ", sa)
    gd = mk("GD", "الإدارة العامة", sa, hq)
    dept = mk("DP", "الإدارة", sa, gd)
    sec = mk("SC", "القسم", sa, dept)
    other = mk("OT", "وحدة القطاع ب", sb)
    units = {"employee": sec, "secretary": sec, "colleague": sec, "section_head": sec, "dept_head": dept,
             "general_manager": gd, "sector_head": hq, "other_sector": other}
    users = {}
    for r, u in units.items():
        emp = Employee.objects.create(employee_number=r, full_name=r, job_title=r, current_unit=u)
        users[r] = User.objects.create_user(username=r, password="pw", employee=emp)
    users["admin"] = User.objects.create_user(username="admin_t", password="pw", is_superuser=True, is_staff=True, is_system_admin=True)
    for unit, r in ((sec, "section_head"), (dept, "dept_head"), (gd, "general_manager"), (hq, "sector_head")):
        unit.manager_employee = users[r].employee
        unit.save()
    # أدوار نظام الاتصالات: المدير العام ورئيس القطاع يحملان «اطلاع على سري للغاية» (التطبيق الجديد لا يعتمد عليها)
    top = Role.objects.create(code="TOPROLE", name="اطلاع شامل", can_view_confidential=True, can_view_top_secret=True)
    for r in ("general_manager", "sector_head"):
        UserRoleAssignment.objects.create(user=users[r], role=top, org_unit=units[r])
    return users, units
