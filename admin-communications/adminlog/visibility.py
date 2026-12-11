"""من يشوف موضوع السجل الإداري: نفس عزل القطاعات والوحدات المستخدم في الاتصالات الإدارية.

يعتمد على نفس دوال طبقة الصلاحيات (CorrespondenceAccessPolicy): حدود النطاق والأدوار القيادية،
بنفس منطق الخطوتين 6 و7 في can_view_subject (بدون منح/منع صريح لأنها خاصة بموضوعات الاتصالات).

الموضوع بقى في الجدول المشترك (subjects.Subject)، وصف المعالجة (LogRecord) هو اللي بيمسكه،
فكل الشروط بتتقرأ من حقول الموضوع المشترك. النتيجة نفسها قبل التوحيد بالحرف.
"""
from django.db.models import Q

from accounts.permissions_layer import CorrespondenceAccessPolicy as P

from .models import LogRecord

UNIT_ROLES = {"SUPERVISOR", "GENERAL_MANAGER", "SECTOR_DIR_ADMIN", "SECRETARIAT"}


def visible_q(user):
    if not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", False):
        return Q(pk__in=[])
    if user.is_superuser or getattr(user, "is_system_admin", False):
        return Q()
    # طرفا الإحالة يريان الموضوع: المحيل والمحال إليه، بنفس منطق الإحالات في الاتصالات الإدارية.
    # المحال إليه قد يكون شخصاً أو وحدة، فيدخل الموضوع لمستلم الوحدة بنفس قاعدة الاستلام عليها.
    unit = getattr(user, "current_unit", None)
    own = (Q(subject__created_by_id=user.id) | Q(subject__current_owner_id=user.id)
           | Q(referrals__target_user=user) | Q(referrals__referred_by=user)
           | Q(referrals__recipients__target_user=user))
    if unit is not None:
        own |= Q(referrals__recipients__target_unit=unit, referrals__recipients__target_user__isnull=True)
    b = P.get_user_scope_boundaries(user)
    if b["is_org_wide"]:
        return Q()
    sectors = b["allowed_sector_ids"]
    codes = P.get_active_role_codes(user)
    if P.is_manager(user):
        sector_q = Q(subject__sector_id__in=sectors) if sectors else Q()
        if "SECTOR_HEAD" in codes:
            return own | sector_q
        if b["manager_unit_ids"]:
            return own | (sector_q & Q(subject__org_unit_id__in=b["manager_unit_ids"]))
        return own | sector_q
    unit = getattr(user, "current_unit", None)
    if unit is not None and codes & UNIT_ROLES:
        return own | (Q(subject__sector_id__in=sectors) & Q(subject__org_unit_id__in=b["allowed_unit_ids"]))
    return own


def visible_records(user):
    return LogRecord.objects.filter(visible_q(user)).distinct()


# الاسم القديم محفوظ لبقية الشاشات والاختبارات: نفس مجموعة صفوف المعالجة.
visible_subjects = visible_records
