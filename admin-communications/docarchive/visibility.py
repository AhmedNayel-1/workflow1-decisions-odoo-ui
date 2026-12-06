"""من يشوف المستند. السرية تضيّق فقط ولا توسّع أبداً.

القاعدة الأساسية: المؤرشف + من تم اختيارهم في المنتقي (أفراد أو وحدات تُحوَّل لأفرادها).
- عادى: هؤلاء فقط، بدون قيد إضافي.
- سرى: نفس النطاق، لكن كل فتح وطباعة يُسجَّل باسم الشخص، ولا يظهر في البحث لغير النطاق.
- سرى للغاية: المؤرشف والأفراد المختارون بالاسم فقط، ولا يظهر في البحث نهائياً.
لا استثناء لمدير النظام: يرى حسب نطاقه هو مثل غيره.
"""
from django.db.models import Q

from .models import ArchivedDocument

S = ArchivedDocument.Secrecy


def visible_documents(user):
    if not getattr(user, "is_authenticated", False):
        return ArchivedDocument.objects.none()
    return ArchivedDocument.objects.filter(Q(created_by_id=user.id) | Q(viewers=user)).distinct()


def searchable_documents(user):
    """ما يدخل نتائج البحث: بدون سرى للغاية."""
    return visible_documents(user).exclude(secrecy=S.TOP)


def can_view(user, doc):
    return visible_documents(user).filter(pk=doc.pk).exists()


def chain_above_user_ids(user):
    """المؤرشف نفسه ومسؤولو وحدته وكل الوحدات التي فوقها (الافتراضي في المنتقي)."""
    ids = {user.id}
    unit = getattr(user, "current_unit", None)
    seen = set()
    while unit is not None and unit.id not in seen:
        seen.add(unit.id)
        mgr = unit.manager_employee
        if mgr is not None:
            uid = getattr(getattr(mgr, "user", None), "id", None)
            if uid is None:
                from django.contrib.auth import get_user_model
                uid = get_user_model().objects.filter(employee=mgr).values_list("id", flat=True).first()
            if uid:
                ids.add(uid)
        unit = unit.parent
    return ids
