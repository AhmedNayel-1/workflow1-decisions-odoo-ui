"""أرشيف المستندات: جداول جديدة فقط (docarchive_*). لا يعدّل أي جدول قائم."""
from django.conf import settings
from django.db import models


class ArchivedDocument(models.Model):
    class Secrecy(models.TextChoices):
        NORMAL = "normal", "عادى"
        SECRET = "secret", "سرى"
        TOP = "top", "سرى للغاية"

    CLASSIFICATIONS = (
        ("admin_decision", "قرار إداري"),
        ("exec_decision", "قرار تنفيذي"),
        ("letter", "خطاب"),
        ("contract", "عقد"),
        ("report", "تقرير"),
        ("other", "أخرى"),
    )

    title = models.CharField("العنوان", max_length=250)
    classification = models.CharField("التصنيف", max_length=30, choices=CLASSIFICATIONS, default="other")
    doc_date = models.DateField("التاريخ")
    secrecy = models.CharField("درجة السرية", max_length=10, choices=Secrecy.choices, default=Secrecy.NORMAL)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+", verbose_name="المؤرشف")
    org_unit = models.ForeignKey("organization.OrgUnit", null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="+", verbose_name="قسم المؤرشف")
    viewers = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="+", verbose_name="الاطلاع على المستند")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-doc_date", "-id"]
        verbose_name = "مستند مؤرشف"
        verbose_name_plural = "المستندات المؤرشفة"

    def __str__(self):
        return self.title

    def classification_label(self):
        return dict(self.CLASSIFICATIONS).get(self.classification, self.classification)


class ArchivedFile(models.Model):
    document = models.ForeignKey(ArchivedDocument, on_delete=models.CASCADE, related_name="files")
    original_filename = models.CharField(max_length=255)
    stored_relative_path = models.CharField(max_length=500)  # داخل الخزينة المعزولة نفسها (SECURE_STORAGE_ROOT)
    mime_type = models.CharField(max_length=120, blank=True)
    file_size = models.PositiveBigIntegerField(default=0)
    sha256_hash = models.CharField(max_length=64)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    @property
    def kind(self):
        ext = self.original_filename.lower().rsplit(".", 1)[-1] if "." in self.original_filename else ""
        if ext == "pdf":
            return "pdf"
        if ext in ("png", "jpg", "jpeg", "gif", "webp", "bmp"):
            return "image"
        return "other"


class AccessLog(models.Model):
    """سجل فتح وطباعة المستندات السرية: من، متى، ماذا."""
    document = models.ForeignKey(ArchivedDocument, on_delete=models.CASCADE, related_name="access_logs")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    action = models.CharField(max_length=10)  # open / print / view
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-at"]
