"""من يشوف موضوع السجل الإداري: نفس عزل القطاعات والوحدات المستخدم في الاتصالات الإدارية.

يعتمد على نفس دوال طبقة الصلاحيات (CorrespondenceAccessPolicy): حدود النطاق والأدوار القيادية،
بنفس منطق الخطوتين 6 و7 في can_view_subject، وزيهم كمان المنع والمنح الصريح (الخطوتين 1 و2)
لأن الموضوع بقى واحد في الجدول المشترك: منع مستخدم من الموضوع في الاتصالات لازم يمنعه من
صف السجل كمان، وإلا صف التسجيل التلقائي يفتح باباً جانبياً لعنوان الموضوع وتفاصيله ومرفقاته.

الموضوع بقى في الجدول المشترك (subjects.Subject)، وصف المعالجة (LogRecord) هو اللي بيمسكه،
فكل الشروط بتتقرأ من حقول الموضوع المشترك. النتيجة نفسها قبل التوحيد بالحرف.
"""
from django.apps import apps
from django.db.models import Q, Subquery

from accounts.permissions_layer import CorrespondenceAccessPolicy as P

from .models import LogRecord

UNIT_ROLES = {"SUPERVISOR", "GENERAL_MANAGER", "SECTOR_DIR_ADMIN", "SECRETARIAT"}


def _grant_ids(user, access_type):
    SubjectAccessGrant = apps.get_model("subjects", "SubjectAccessGrant")
    return SubjectAccessGrant.objects.filter(user=user, access_type=access_type).values("subject_id")


def visible_q(user):
    if not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", False):
        return Q(pk__in=[])
    if getattr(user, "is_superuser", False):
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
    codes = P.get_active_role_codes(user)
    if getattr(user, "is_system_admin", False) or b["is_org_wide"]:
        scope = Q()
    elif P.is_manager(user):
        sectors = b["allowed_sector_ids"]
        sector_q = Q(subject__sector_id__in=sectors) if sectors else Q()
        if "SECTOR_HEAD" in codes:
            scope = sector_q
        elif b["manager_unit_ids"]:
            scope = sector_q & Q(subject__org_unit_id__in=b["manager_unit_ids"])
        else:
            scope = sector_q
    elif unit is not None and codes & UNIT_ROLES:
        scope = (Q(subject__sector_id__in=b["allowed_sector_ids"])
                 & Q(subject__org_unit_id__in=b["allowed_unit_ids"]))
    else:
        scope = Q(pk__in=[])

    # المنح الصريح يفتح الموضوع، والمنع الصريح يقفله على أي قاعدة تانية (زي ما في can_view_subject).
    visible = own | Q(subject_id__in=Subquery(_grant_ids(user, "GRANT"))) | scope
    return visible & ~Q(subject_id__in=Subquery(_grant_ids(user, "DENY")))


def visible_records(user):
    return LogRecord.objects.filter(visible_q(user)).distinct()


# الاسم القديم محفوظ لبقية الشاشات والاختبارات: نفس مجموعة صفوف المعالجة.
visible_subjects = visible_records
