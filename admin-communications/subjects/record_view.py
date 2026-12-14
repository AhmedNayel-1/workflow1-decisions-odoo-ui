"""بيانات الشكل الموحّد لشاشة الموضوع: نفس الصفوف بنفس الترتيب في التطبيقات الثلاثة.

الشكل واحد في الاتصالات الإدارية والمتابعة الإدارية والسجل الإداري؛ اللي بيختلف هو
الإجراءات المتاحة والقيم اللي كل تطبيق عنده. وأي صف مش موجود في تطبيق بيظهر بشرطة
بدل ما يختفي، عشان الشكل يفضل متطابق.

صفّا «تصنيف السجل» و«حالة السجل» اتشالوا (13 ديسمبر، بقراره): التصنيف بقى نوع المعاملة
نفسه فمافيش داعي لصف تاني بيه، وحالة السجل ظاهرة في شريط الحالة وفي سجل الإجراءات.
"""

ROW_LABELS = [
    "المسؤول الحالي",
    "نوع المعاملة",
    "الاستحقاق",
    "الأولوية / السرية",
    "الاتجاه",
    "الوارد من / الصادر إلى",
    "رقم الوارد الورقي",
    "تاريخ الاستلام / الإرسال",
    "الموقّع",
    "مقدم الطلب / المعني",
    "القطاع / الوحدة",
    "تاريخ التسجيل",
    "وقت التسجيل",
    "سجّله",
    "نتيجة الإغلاق",
]

NUMERIC = {"الاستحقاق", "تاريخ الاستلام / الإرسال", "تاريخ التسجيل", "وقت التسجيل"}

# التبويبات: نفس الترتيب في التطبيقات الثلاثة، والعدد بيظهر حتى لو صفر
TAB_LABELS = [
    ("documents", "المستندات"),
    ("memos", "المذكرات"),
    ("referrals", "الإحالات"),
    ("tasks", "القرارات"),
    ("closure", "الإجراءات"),
    ("stages", "التفاصيل"),
]


def rows(**values):
    out = []
    for label in ROW_LABELS:
        value = values.get(label) or ""
        out.append({"label": label, "value": value or "—", "num": label in NUMERIC})
    return out


def tabs(counts, *, on="stages"):
    return [{"id": key, "label": label, "count": counts.get(key, 0), "on": key == on} for key, label in TAB_LABELS]


def _name(obj):
    return getattr(obj, "name", "") if obj is not None else ""


def subject_values(subject, owner_label=""):
    """القيم المشتركة من صف الموضوع الواحد، تستخدمها التطبيقات الثلاثة."""
    origin = _name(getattr(subject, "origin_unit", None)) or _name(getattr(subject, "origin_external", None))
    conf = _name(getattr(subject, "confidentiality", None))
    prio = _name(getattr(subject, "priority", None))
    stamp = getattr(subject, "received_date", None) or getattr(subject, "sent_date", None)
    creator = ""
    if getattr(subject, "created_by_id", None):
        creator = subject.created_by.get_full_name() or subject.created_by.username
    return {
        "المسؤول الحالي": owner_label,
        "نوع المعاملة": _name(getattr(subject, "transaction_type", None)),
        "الاستحقاق": subject.due_date.strftime("%Y-%m-%d") if getattr(subject, "due_date", None) else "",
        "الأولوية / السرية": " · ".join(x for x in (prio, conf) if x),
        "الاتجاه": {"OUT": "صادر", "IN": "وارد"}.get(getattr(subject, "direction", ""), "داخلي"),
        "الوارد من / الصادر إلى": origin,
        "رقم الوارد الورقي": getattr(subject, "paper_number", "") or "",
        "تاريخ الاستلام / الإرسال": stamp.strftime("%Y-%m-%d") if stamp else "",
        "الموقّع": getattr(subject, "signer_name", "") or "",
        "مقدم الطلب / المعني": getattr(subject, "applicant_name", "") or "",
        "القطاع / الوحدة": " — ".join(x for x in (_name(getattr(subject, "sector", None)), _name(getattr(subject, "org_unit", None))) if x),
        # التواريخ كلها بصيغة واحدة (سنة-شهر-يوم) من غير وقت؛ الوقت بقى صف مستقل جانبه.
        "تاريخ التسجيل": subject.created_at.strftime("%Y-%m-%d") if getattr(subject, "created_at", None) else "",
        "وقت التسجيل": subject.created_at.strftime("%H:%M") if getattr(subject, "created_at", None) else "",
        "سجّله": creator,
        "نتيجة الإغلاق": getattr(subject, "closure_outcome", "") or "",
    }


def tags(subject):
    """شرائح الرأس: الاتجاه والسرية والتأخير، بنفس الترتيب في التطبيقات الثلاثة."""
    out = [{"text": {"OUT": "صادر", "IN": "وارد"}.get(getattr(subject, "direction", ""), "داخلي")},
           {"text": _name(getattr(subject, "confidentiality", None)) or "—"}]
    if getattr(subject, "due_date", None) and getattr(subject, "status", "") not in ("CLOSED", "COMPLETED", "CANCELLED", "REJECTED"):
        from django.utils import timezone
        if subject.due_date < timezone.localdate():
            out.append({"text": "متأخر", "late": True})
    return out


def meta(subject):
    creator = ""
    if getattr(subject, "created_by_id", None):
        creator = subject.created_by.get_full_name() or subject.created_by.username
    parts = []
    if creator and getattr(subject, "created_at", None):
        parts.append("%s سجّل الموضوع في %s" % (creator, subject.created_at.strftime("%Y-%m-%d")))
    paper = getattr(subject, "paper_number", "")
    if paper:
        parts.append("%s: %s" % (getattr(subject, "paper_number_label", "رقم"), paper))
    return " · ".join(parts)
