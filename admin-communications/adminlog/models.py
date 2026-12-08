"""السجل الإداري: جداول جديدة فقط (adminlog_*). التصنيفات والحالات بيانات قابلة للتعديل وليست ثابتة في الكود."""
from django.conf import settings
from django.db import models
from django.utils import timezone


class Lookup(models.Model):
    name = models.CharField("الاسم", max_length=80, unique=True)
    sort = models.PositiveSmallIntegerField("الترتيب", default=10)
    is_active = models.BooleanField("مفعّل", default=True)

    class Meta:
        abstract = True
        ordering = ["sort", "id"]

    def __str__(self):
        return self.name


class SubjectClass(Lookup):
    class Meta(Lookup.Meta):
        verbose_name = "تصنيف موضوع"
        verbose_name_plural = "تصنيفات المواضيع"


class ActionType(Lookup):
    class Meta(Lookup.Meta):
        verbose_name = "تصنيف إجراء"
        verbose_name_plural = "تصنيفات الإجراءات"


class State(Lookup):
    TONES = (("blue", "أزرق"), ("amber", "أصفر"), ("red", "أحمر"), ("green", "أخضر"), ("gray", "رمادي"))
    tone = models.CharField("اللون", max_length=10, choices=TONES, default="gray")
    # الحالة النهائية لا يُطالب بعدها بإجراء لاحق، ولذلك لا يُحتسب عليها التأخير.
    # العلم على الحالة نفسها لأن الحالات بيانات تُدار من لوحة الإدارة لا ثوابت في الكود.
    is_finished = models.BooleanField("حالة نهائية", default=False,
                                      help_text="الحالات النهائية لا يُطلب بعدها إجراء لاحق ولا يُحتسب عليها تأخير.")

    class Meta(Lookup.Meta):
        verbose_name = "حالة"
        verbose_name_plural = "الحالات"


class LogSubject(models.Model):
    title = models.CharField("عنوان الموضوع", max_length=250)
    classification = models.ForeignKey(SubjectClass, on_delete=models.PROTECT, related_name="+")
    start_date = models.DateField("تاريخ البدء")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    org_unit = models.ForeignKey("organization.OrgUnit", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    sector = models.ForeignKey("organization.Sector", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    # الحالة الحالية = حالة آخر إجراء دائما (تُعاد حسابها عند كل إضافة أو تعديل)
    current_state = models.ForeignKey(State, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    last_action_date = models.DateField(null=True, blank=True)
    # المسؤول الحالي وتاريخ الاستحقاق = من آخر إجراء دائما، بنفس منطق الحالة الحالية
    current_holder = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name="+", verbose_name="المسؤول الحالي")
    due_date = models.DateField("تاريخ الاستحقاق", null=True, blank=True)

    class Meta:
        ordering = ["-last_action_date", "-id"]

    def latest_action(self):
        return self.actions.order_by("-action_date", "-id").first()

    def refresh_current(self):
        a = self.latest_action()
        self.current_state_id = a.state_id if a else None
        self.last_action_date = a.action_date if a else None
        self.current_holder_id = a.assigned_to_id if a else None
        self.due_date = a.due_date if a else None
        self.save(update_fields=["current_state", "last_action_date", "current_holder", "due_date"])

    @property
    def is_finished(self):
        return bool(self.current_state and self.current_state.is_finished)

    @property
    def is_overdue(self):
        """متأخر: تجاوز تاريخ الاستحقاق والموضوع لم يصل إلى حالة نهائية."""
        if not self.due_date or self.is_finished:
            return False
        return self.due_date < timezone.localdate()


class LogAction(models.Model):
    subject = models.ForeignKey(LogSubject, on_delete=models.CASCADE, related_name="actions")
    action_type = models.ForeignKey(ActionType, on_delete=models.PROTECT, related_name="+")
    state = models.ForeignKey(State, on_delete=models.PROTECT, related_name="+")
    note = models.TextField("الملاحظات", blank=True)
    action_date = models.DateField("تاريخ الإجراء")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    edited_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    edited_at = models.DateTimeField(null=True, blank=True)
    # الخطوة التالية: من يكتب الإجراء اللاحق ومتى يستحق
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+", verbose_name="الإجراء التالي مسند إلى")
    due_date = models.DateField("تاريخ الاستحقاق", null=True, blank=True)

    class Meta:
        ordering = ["-action_date", "-id"]

    @property
    def is_overdue(self):
        """تجاوز موعد هذا الإجراء ولم يُقفل بحالة نهائية."""
        if not self.due_date or self.state.is_finished:
            return False
        return self.due_date < timezone.localdate()


class LogFile(models.Model):
    action = models.ForeignKey(LogAction, on_delete=models.CASCADE, related_name="files")
    original_filename = models.CharField(max_length=255)
    stored_relative_path = models.CharField(max_length=500)
    mime_type = models.CharField(max_length=120, blank=True)
    file_size = models.PositiveBigIntegerField(default=0)
    sha256_hash = models.CharField(max_length=64)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    @property
    def kind(self):
        ext = self.original_filename.lower().rsplit(".", 1)[-1] if "." in self.original_filename else ""
        return "pdf" if ext == "pdf" else ("image" if ext in ("png", "jpg", "jpeg", "gif", "webp", "bmp") else "other")


class LogReferral(models.Model):
    """إحالة موضوع إلى مستخدم مع تحديد المطلوب منه.

    تُنشأ مع إجراء من نوع «إحالة» يحمل نفس المستلم وتاريخ الاستحقاق، فيصبح المستلم هو
    المسؤول الحالي بنفس منطق بقية الإجراءات، وتظهر الإحالة في «الوارد» لديه حتى يؤكد
    الاستلام أو يرد أو يُرجعها إلى المحيل.
    """

    class Status(models.TextChoices):
        PENDING = "PENDING", "بانتظار الاستلام"
        RECEIVED = "RECEIVED", "تم الاستلام"
        RESPONDED = "RESPONDED", "تم الرد"
        RETURNED = "RETURNED", "مُرجعة إلى المحيل"

    subject = models.ForeignKey(LogSubject, on_delete=models.CASCADE, related_name="referrals", verbose_name="الموضوع")
    action = models.OneToOneField(LogAction, on_delete=models.CASCADE, related_name="referral", verbose_name="إجراء الإحالة")
    referred_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+", verbose_name="المُحيل")
    target_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+", verbose_name="المحال إليه")
    required = models.TextField("المطلوب من المحال إليه")
    status = models.CharField("حالة الإحالة", max_length=20, choices=Status.choices, default=Status.PENDING)
    received_at = models.DateTimeField("تاريخ الاستلام", null=True, blank=True)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+", verbose_name="المستلم الفعلي")
    responded_at = models.DateTimeField("تاريخ الرد", null=True, blank=True)
    response_notes = models.TextField("الرد / الإفادة", blank=True)
    returned_at = models.DateTimeField("تاريخ الإرجاع", null=True, blank=True)
    returned_reason = models.TextField("سبب الإرجاع", blank=True)
    created_at = models.DateTimeField("تاريخ الإحالة", auto_now_add=True)

    class Meta:
        verbose_name = "إحالة سجل إداري"
        verbose_name_plural = "إحالات السجل الإداري"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["target_user", "status"]),
            models.Index(fields=["subject", "created_at"]),
        ]

    def __str__(self):
        return "%s ← %s" % (self.target_user, self.subject.title)

    @property
    def due_date(self):
        return self.action.due_date

    @property
    def note(self):
        return self.action.note

    @property
    def is_open(self):
        return self.status in (self.Status.PENDING, self.Status.RECEIVED)

    @property
    def is_overdue(self):
        if not self.is_open or not self.due_date:
            return False
        return self.due_date < timezone.localdate()
