"""
تطبيق اللجان (committee_engine) — ثلاثة مستويات كما قررها صاحب المنظومة:

1. الماستر (نوع اللجنة): «لجنة شئون العاملين» ببياناتها واختصاصاتها وتشكيلها ونصابها.
   كل بياناته قابلة للتعديل دائماً، وبلا أي تاريخ نسخ أو لقطات (snapshots).
2. الانعقاد: تابع للماستر، برقم (5) وسنة (2026) وتاريخ، وحالة (مفتوح/منعقد/مقفل)، وملاحظات.
   التشكيل والنصاب يُقرآن من الماستر وقت العرض، ولا تُخزَّن لهما نسخة.
3. الموضوع: داخل الانعقاد (نقل، ترقية، تقييم أداء...)، ولكل موضوع قرار لجنة منفصل،
   وإذا وافقت اللجنة يصدر قرار إداري بناءً على قرارها، ويُحفظ قرار صورة القرار اختيارياً.

لا تصويت، ولا حضور، ولا محاضر بإصدارات.
الاسم البرمجي `committee_engine` لأن الاسم `committees` محجوز لتطبيق قائم وعليه ميجريشنان منفذان.
لا نسخة ثانية من المستخدمين أو الصلاحيات أو الموضوعات: كل ربط بها مفاتيح أجنبية.
"""
from django.conf import settings
from django.db import models
from django.utils import timezone


class Committee(models.Model):
    """الماستر: نوع اللجنة الدائم ببياناته واختصاصاته وتشكيله ونصابه."""

    class QuorumKind(models.TextChoices):
        COUNT = "COUNT", "عدد أعضاء"
        PERCENT = "PERCENT", "نسبة من الأعضاء"

    class Visibility(models.TextChoices):
        MEMBERS = "MEMBERS", "أعضاء اللجنة فقط"
        SECTOR = "SECTOR", "القطاع المختص"
        NAMED = "NAMED", "مستخدمون محددون"

    code = models.CharField("الكود", max_length=40, unique=True, null=True, blank=True)
    name = models.CharField("اسم اللجنة", max_length=200)
    sector = models.ForeignKey(
        "organization.Sector", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="engine_committees", verbose_name="القطاع المختص",
    )
    confidentiality = models.ForeignKey(
        "core.ConfidentialityLevel", on_delete=models.SET_NULL, null=True, blank=True,
        verbose_name="درجة السرية",
    )
    mandate = models.TextField("الاختصاصات", blank=True)
    quorum_kind = models.CharField(
        "نوع النصاب", max_length=10, choices=QuorumKind.choices, default=QuorumKind.COUNT,
    )
    quorum_value = models.PositiveSmallIntegerField("قيمة النصاب", null=True, blank=True)
    is_active = models.BooleanField("نشطة", default=True)
    visibility = models.CharField(
        "سياسة المشاهدة", max_length=20, choices=Visibility.choices, default=Visibility.MEMBERS,
    )
    notes = models.TextField("ملاحظات", blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="committees_created",
        verbose_name="أنشأها",
    )
    created_at = models.DateTimeField("تاريخ الإنشاء", auto_now_add=True)

    class Meta:
        verbose_name = "لجنة (ماستر)"
        verbose_name_plural = "اللجان (الماستر)"
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def quorum_display(self) -> str:
        if not self.quorum_value:
            return "غير محدد"
        if self.quorum_kind == self.QuorumKind.PERCENT:
            return f"{self.quorum_value}% من الأعضاء"
        return f"{self.quorum_value} أعضاء"

    @property
    def status_pill(self) -> str:
        return "ok" if self.is_active else "bad"

    def member_in_role(self, *roles):
        return self.members.select_related("user").filter(role__in=roles).order_by("created_at", "id").first()

    @property
    def chair(self):
        return self.member_in_role(CommitteeMember.Role.CHAIR, CommitteeMember.Role.VICE)

    @property
    def secretary(self):
        return self.member_in_role(CommitteeMember.Role.SECRETARY)

    @property
    def open_sessions(self):
        return self.sessions.filter(status=CommitteeSession.Status.OPEN)


class CommitteeMember(models.Model):
    """عضو في تشكيل الماستر. يُعدَّل في أي وقت، ويسري على كل الانعقادات فوراً."""

    class Role(models.TextChoices):
        CHAIR = "CHAIR", "رئيس اللجنة"
        VICE = "VICE", "نائب الرئيس"
        SECRETARY = "SECRETARY", "أمين اللجنة"
        MEMBER = "MEMBER", "عضو"
        EXPERT = "EXPERT", "عضو خبير"

    committee = models.ForeignKey(Committee, on_delete=models.CASCADE, related_name="members", verbose_name="اللجنة")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="committee_seats", verbose_name="العضو",
    )
    role = models.CharField("الدور", max_length=20, choices=Role.choices, default=Role.MEMBER)
    note = models.CharField("ملاحظة", max_length=255, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="committee_seats_created",
        verbose_name="أضافه",
    )
    created_at = models.DateTimeField("تاريخ الإضافة", auto_now_add=True)

    class Meta:
        verbose_name = "عضو تشكيل"
        verbose_name_plural = "أعضاء التشكيل"
        ordering = ["committee", "role", "created_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["committee", "user"], name="uniq_committee_member"),
        ]

    def __str__(self):
        return f"{self.user} — {self.get_role_display()}"


class CommitteeAccess(models.Model):
    """منح مشاهدة بالاسم (تُستخدم مع سياسة NAMED فقط)."""

    class Level(models.TextChoices):
        VIEW = "VIEW", "اطلاع"
        EDIT = "EDIT", "تحرير"
        MANAGE = "MANAGE", "تعديل"

    LEVEL_HINTS = {
        "VIEW": "يرى اللجنة وموضوعاتها وقراراتها فقط",
        "EDIT": "يضيف ويعدّل الموضوعات والقرارات",
        "MANAGE": "تحرير + بيانات نوع اللجنة والتشكيل والنصاب",
    }

    committee = models.ForeignKey(Committee, on_delete=models.CASCADE, related_name="access_grants", verbose_name="اللجنة")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True,
        related_name="committee_grants", verbose_name="المستخدم",
    )
    role = models.ForeignKey(
        "accounts.Role", on_delete=models.CASCADE, null=True, blank=True,
        related_name="committee_grants", verbose_name="الدور",
    )
    level = models.CharField("المستوى", max_length=10, choices=Level.choices, default=Level.VIEW)
    reason = models.CharField("سبب المنح", max_length=255, blank=True)
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="committee_grants_issued",
        verbose_name="مانح الصلاحية",
    )
    created_at = models.DateTimeField("تاريخ المنح", auto_now_add=True)

    class Meta:
        verbose_name = "صلاحية مشاهدة لجنة"
        verbose_name_plural = "صلاحيات مشاهدة اللجان"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.committee} → {self.user or self.role}"

    @property
    def level_hint(self) -> str:
        """سطر قصير يوضح الفرق بين المستويات الثلاثة في الواجهة."""
        return self.LEVEL_HINTS.get(self.level, "")


class CommitteeSession(models.Model):
    """انعقاد لجنة: رقم وسنة وتاريخ وحالة. التشكيل والنصاب يُقرآن من الماستر."""

    class Status(models.TextChoices):
        OPEN = "OPEN", "مفتوح"
        HELD = "HELD", "منعقد"
        CLOSED = "CLOSED", "مقفل"

    committee = models.ForeignKey(
        Committee, on_delete=models.CASCADE, related_name="sessions", verbose_name="اللجنة",
    )
    number = models.PositiveIntegerField(
        "رقم الانعقاد", null=True, blank=True,
        help_text="يمكن إعطاؤه بعد الانعقاد؛ لا يمنع تجهيز الموضوعات.",
    )
    year = models.PositiveIntegerField(
        "السنة", null=True, blank=True, help_text="تُعطى مع الرقم بعد الانعقاد.",
    )
    date = models.DateField("تاريخ الانعقاد", null=True, blank=True)
    status = models.CharField("حالة الانعقاد", max_length=10, choices=Status.choices, default=Status.OPEN)
    notes = models.TextField("ملاحظات", blank=True)
    held_at = models.DateTimeField("وقت تسجيل الانعقاد", null=True, blank=True)
    held_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="sessions_held", verbose_name="سجّل الانعقاد",
    )
    closed_at = models.DateTimeField("وقت الإقفال", null=True, blank=True)
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="sessions_closed", verbose_name="أقفله",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="sessions_created",
        verbose_name="أنشأه",
    )
    created_at = models.DateTimeField("تاريخ الإنشاء", auto_now_add=True)

    class Meta:
        verbose_name = "انعقاد لجنة"
        verbose_name_plural = "انعقادات اللجان"
        ordering = ["-year", "-number", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["committee", "year", "number"],
                                    name="uniq_committee_session_number"),
        ]

    def __str__(self):
        return f"{self.committee.name} — {self.title}"

    @property
    def title(self) -> str:
        if self.number and self.year:
            return f"لجنة رقم {self.number} لسنة {self.year}"
        if self.number:
            return f"لجنة رقم {self.number}"
        if self.year:
            return f"لجنة بلا رقم لسنة {self.year}"
        return "لجنة جديدة بلا رقم"

    @property
    def has_number(self) -> bool:
        return bool(self.number and self.year)

    @property
    def title_with_date(self) -> str:
        """المحدد الكامل للانعقاد: رقم وسنة وتاريخ — يُستخدم في كل عنوان يعرض موضوعاته."""
        if self.date:
            # عزل التاريخ باتجاه LTR حتى لا يعيد محرك الاتجاه ترتيب أجزائه داخل سطر عربي
            return f"{self.title} بتاريخ \u2066{self.date:%d-%m-%Y}\u2069"
        return f"{self.title} — التاريخ لم يُحدَّد"

    @property
    def full_heading(self) -> str:
        """اسم اللجنة + المحدد الكامل + الحالة، لترويسة الشاشات والطباعة."""
        return f"{self.committee.name} — {self.title_with_date} ({self.get_status_display()})"

    @property
    def is_open(self) -> bool:
        return self.status == self.Status.OPEN

    @property
    def is_held(self) -> bool:
        return self.status == self.Status.HELD

    @property
    def is_closed(self) -> bool:
        return self.status == self.Status.CLOSED

    @property
    def status_pill(self) -> str:
        return {self.Status.OPEN: "info", self.Status.HELD: "brand", self.Status.CLOSED: "ok"}[self.status]

    @property
    def pending_topics_count(self) -> int:
        return self.topics.filter(outcome=SessionTopic.Outcome.PENDING).count()

    @property
    def decided_topics_count(self) -> int:
        return self.topics.exclude(outcome=SessionTopic.Outcome.PENDING).count()


class SessionTopic(models.Model):
    """موضوع داخل انعقاد: قرار لجنة، وإذا وافقت اللجنة يصدر قرار إداري بناءً على قرارها."""

    class Kind(models.TextChoices):
        TRANSFER = "TRANSFER", "نقل"
        PROMOTION = "PROMOTION", "ترقية"
        PERFORMANCE = "PERFORMANCE", "تقييم أداء"
        PENALTY = "PENALTY", "جزاء"
        REWARD = "REWARD", "مكافأة"
        OTHER = "OTHER", "أخرى"

    class Outcome(models.TextChoices):
        PENDING = "PENDING", "بانتظار القرار"
        APPROVED = "APPROVED", "موافقة"
        REJECTED = "REJECTED", "رفض"
        DEFERRED = "DEFERRED", "تأجيل"
        RETURNED = "RETURNED", "إعادة للدراسة"

    number = models.CharField("رقم الموضوع", max_length=40, unique=True)
    session = models.ForeignKey(
        CommitteeSession, on_delete=models.CASCADE, related_name="topics", verbose_name="الانعقاد",
    )
    title = models.CharField("عنوان الموضوع", max_length=255)
    kind = models.CharField("نوع الموضوع", max_length=15, choices=Kind.choices, default=Kind.OTHER)
    requester_name = models.CharField(
        "الموظف / مقدم الطلب", max_length=180, blank=True,
        help_text="نص حر: أي اسم يُقبل كما يُكتب. الاختيار من العاملين بالشركة اقتراح لا قيد، "
                  "ولا علاقة له بحسابات الدخول للنظام.",
    )
    summary = models.TextField("الملخص", blank=True)
    subject = models.ForeignKey(
        "subjects.Subject", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="committee_session_topics", verbose_name="موضوع الاتصالات (اختياري)",
    )
    memo = models.ForeignKey(
        "subjects.Memo", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="committee_session_topics", verbose_name="المذكرة (اختياري)",
    )
    decision = models.TextField("قرار اللجنة", blank=True)
    outcome = models.CharField("نتيجة القرار", max_length=15, choices=Outcome.choices, default=Outcome.PENDING)
    decided_at = models.DateTimeField("وقت تسجيل القرار", null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="committee_topics_decided", verbose_name="سجّل القرار",
    )
    decision_image = models.FileField(
        "صورة القرار", upload_to="committee_decisions/%Y/%m/", null=True, blank=True,
        help_text="اختياري: صورة من قرار اللجنة الموقَّع.",
    )
    admin_decision_number = models.CharField("رقم القرار الإداري", max_length=80, blank=True)
    admin_decision_date = models.DateField("تاريخ القرار الإداري", null=True, blank=True)
    admin_decision_file = models.FileField(
        "مرفق القرار الإداري", upload_to="committee_admin_decisions/%Y/%m/", null=True, blank=True,
        help_text="اختياري: ملف القرار الإداري الصادر بناءً على قرار اللجنة.",
    )
    admin_decision_note = models.CharField("ملاحظة القرار الإداري", max_length=255, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="committee_topics_created",
        verbose_name="أنشأه",
    )
    created_at = models.DateTimeField("تاريخ الإنشاء", auto_now_add=True)

    class Meta:
        verbose_name = "موضوع انعقاد"
        verbose_name_plural = "موضوعات الانعقادات"
        ordering = ["created_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["session", "title"], name="uniq_session_topic_title"),
        ]

    def __str__(self):
        return f"{self.number} — {self.title}"

    @property
    def outcome_pill(self) -> str:
        return {
            self.Outcome.PENDING: "info",
            self.Outcome.APPROVED: "ok",
            self.Outcome.REJECTED: "bad",
            self.Outcome.DEFERRED: "warn",
            self.Outcome.RETURNED: "warn",
        }[self.outcome]

    @property
    def requester_display(self) -> str:
        """مقدم الطلب كما كُتب. لا يُربط بحساب مستخدم."""
        return self.requester_name.strip()

    @property
    def is_approved(self) -> bool:
        return self.outcome == self.Outcome.APPROVED

    @property
    def has_admin_decision(self) -> bool:
        """القرار الإداري مستقل عن قرار اللجنة: قد يصدر وقد لا يصدر."""
        return bool(self.admin_decision_number or self.admin_decision_date
                    or self.admin_decision_file or self.admin_decision_note)

    @property
    def admin_decision_state(self) -> str:
        """حالة القرار الإداري كما تُعرض في القائمة: صادر برقمه أو «لم يصدر»."""
        if not self.has_admin_decision:
            return "لم يصدر"
        parts = [self.admin_decision_number or "صادر"]
        if self.admin_decision_date:
            # التاريخ داخل سطر عربي يحتاج عزلاً باتجاه LTR وإلا انقلبت أجزاؤه
            parts.append("\u2066" + self.admin_decision_date.strftime("%d-%m-%Y") + "\u2069")
        return " — ".join(parts)

    @property
    def decision_image_name(self) -> str:
        import os

        return os.path.basename(self.decision_image.name) if self.decision_image else ""

    @property
    def admin_decision_file_name(self) -> str:
        import os

        return os.path.basename(self.admin_decision_file.name) if self.admin_decision_file else ""

    @property
    def topic_documents(self):
        """مستندات الموضوع المرفقة (لا مستندات قرار اللجنة)."""
        return self.attachments.filter(role=TopicAttachment.Role.TOPIC).select_related("document")

    @property
    def decision_documents(self):
        """مستندات قرار اللجنة المرفقة بالموضوع."""
        return self.attachments.filter(role=TopicAttachment.Role.DECISION).select_related("document")


class TopicAttachment(models.Model):
    """مستند مرفق بموضوع لجنة أو بقرار اللجنة.

    لا مستودع ثانٍ للملفات: كل مرفق مستند في تطبيق المستندات القائم
    (documents.Document ← DocumentVersion ← Attachment) بخزينته المعزولة وبصمته،
    وهذا الجدول يربطه بالموضوع وبموضعه (مستند الموضوع / مستند قرار اللجنة).
    """

    class Role(models.TextChoices):
        TOPIC = "TOPIC", "مستند الموضوع"
        DECISION = "DECISION", "مستند قرار اللجنة"

    topic = models.ForeignKey(
        SessionTopic, on_delete=models.CASCADE, related_name="attachments", verbose_name="الموضوع",
    )
    document = models.ForeignKey(
        "documents.Document", on_delete=models.CASCADE, related_name="committee_attachments",
        verbose_name="المستند",
    )
    role = models.CharField("الموضع", max_length=10, choices=Role.choices, default=Role.TOPIC)
    note = models.CharField("وصف المرفق", max_length=255, blank=True)
    linked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="committee_attachments_added",
        verbose_name="أضافه",
    )
    linked_at = models.DateTimeField("تاريخ الإضافة", auto_now_add=True)

    class Meta:
        verbose_name = "مرفق موضوع لجنة"
        verbose_name_plural = "مرفقات موضوعات اللجان"
        ordering = ["linked_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["topic", "document"], name="uniq_topic_document_attachment"),
        ]

    def __str__(self):
        return f"{self.get_role_display()} — {self.document.title}"

    @property
    def attachment(self):
        """ملف النسخة الحالية للمستند (النسخة الأحدث)."""
        version = self.document.versions.order_by("-version_number").first()
        if version is None:
            return None
        return version.attachments.order_by("uploaded_at", "id").first()

    @property
    def filename(self) -> str:
        attachment = self.attachment
        return attachment.original_filename if attachment else self.document.title

    @property
    def size_display(self) -> str:
        attachment = self.attachment
        if attachment is None:
            return ""
        size = attachment.file_size or 0
        if size < 1024:
            return f"{size} بايت"
        kilobytes = size / 1024
        if kilobytes < 1024:
            return f"{kilobytes:.0f} ك.ب"
        return f"{kilobytes / 1024:.1f} م.ب"

    @property
    def is_image(self) -> bool:
        attachment = self.attachment
        return bool(attachment and attachment.preview_kind == "image")
