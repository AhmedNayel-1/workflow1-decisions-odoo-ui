"""بطاقة المستوى: اسم دور المستخدم ووظيفته على شاشة الموضوع، ونطاقه الفعلي على هذا الموضوع.

الوظيفة مشتقة من كود الدور المخزَّن في قاعدة الصلاحيات (accounts.Role)، والنطاق من الصلاحيات
المحسوبة فعلاً على الموضوع نفسه، حتى لا تظهر للمستخدم قدرة لا يملكها.
"""
from accounts.services import PermissionService

ROLE_TITLES = {
    "SYSTEM_ADMIN": ("مسؤول النظام", "يضبط الصلاحيات والمسارات ولا ينفّذ إجراءً يومياً إلا بتكليف."),
    "CHAIRMAN": ("رئيس مجلس الإدارة", "يسجّل الموضوع ويوجّهه للقطاع ويعتمد ويغلق."),
    "SECTOR_HEAD": ("رئيس قطاع", "يستلم من الرئاسة ويوجّه للمختص ويعتمد المذكرة والقرار ويغلق."),
    "GENERAL_MANAGER": ("مدير عام", "يوجّه داخل إدارته ويتابع الاستحقاق حتى الإنجاز."),
    "SECTOR_DIR_ADMIN": ("مسؤول قطاع / إدارة", "يستلم بالنيابة ويوجّه ويتابع الاستحقاق."),
    "SECRETARIAT": ("سكرتارية", "تستلم بالنيابة عن رئيسها وتوجّه وتتابع، والتنفيذ على المختص."),
    "SUPERVISOR": ("مشرف / رئيس قسم", "يستلم الإحالة ويوزّعها على مختص ويرد على المحيل."),
    "SPECIALIST": ("موظف مختص", "يستلم وينفّذ ويرفع المستند وينهي خطوته ويرد على المحيل."),
}

# الأدوار الأعلى أولاً: تُعرض أولاً لو كان للمستخدم أكثر من دور
_ROLE_ORDER = ["SYSTEM_ADMIN", "CHAIRMAN", "SECTOR_HEAD", "GENERAL_MANAGER",
               "SECTOR_DIR_ADMIN", "SECRETARIAT", "SUPERVISOR", "SPECIALIST"]


def role_codes(user):
    try:
        return set(PermissionService.get_effective_role_codes(user) or ())
    except Exception:
        return set()


def role_card(user, perms=None, *, closed=False):
    """{"name": اسم المستوى, "duty": وظيفته, "scope": نطاقه على هذا الموضوع}"""
    perms = perms or {}
    codes = role_codes(user)
    for code in _ROLE_ORDER:
        if code in codes:
            name, duty = ROLE_TITLES[code]
            break
    else:
        name, duty = ("مستخدم المنظومة", "يطّلع على الموضوع ويتابعه حسب صلاحيته.")
    if closed:
        scope = "الموضوع مغلق: مراجعة وأرشيف."
    elif perms.get("can_act"):
        scope = "لك إجراء على هذا الموضوع الآن."
    else:
        scope = "اطلاع ومتابعة فقط؛ الإجراء عند المسؤول الحالي."
    return {"name": name, "duty": duty, "scope": scope}
