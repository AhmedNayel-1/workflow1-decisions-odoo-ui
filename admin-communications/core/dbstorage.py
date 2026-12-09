"""تخزين الملفات المرفوعة في قاعدة البيانات بدل قرص الخادم.

الخادم (Render، الخطة المجانية) لا يمنح قرصاً دائماً: كل نشر يبدأ من نسخة جديدة
من المستودع، فتضيع كل الملفات المرفوعة بينما تبقى سجلاتها في قاعدة البيانات.
قاعدة البيانات (Postgres) دائمة، فنحفظ بايتات الملفات في جدول، ونُبقي واجهة
Django Storage كما هي، فلا يتغير أي نموذج أو شاشة: كل FileField يعمل كما هو.
"""
import os
from io import BytesIO

from django.core.files.base import File
from django.core.files.storage import Storage
from django.db import transaction
from django.utils.deconstruct import deconstructible


@deconstructible
class DatabaseStorage(Storage):
    """يخزّن كل ملف كصف في جدول StoredBlob بالمفتاح نفسه (اسم الملف)."""

    # --- أدوات داخلية -------------------------------------------------
    @staticmethod
    def _model():
        from core.models import StoredBlob
        return StoredBlob

    @staticmethod
    def _as_bytes(content):
        try:
            content.open()
        except Exception:
            pass
        data = content.read()
        if isinstance(data, str):
            data = data.encode("utf-8")
        return data

    # --- واجهة Storage ------------------------------------------------
    def _open(self, name, mode="rb"):
        rec = self._model().objects.filter(name=name).only("data").first()
        if rec is None:
            raise FileNotFoundError("لا يوجد ملف محفوظ بهذا الاسم: %s" % name)
        return File(BytesIO(bytes(rec.data)), name=name)

    def _save(self, name, content):
        data = self._as_bytes(content)
        model = self._model()
        with transaction.atomic():
            rec, _created = model.objects.update_or_create(
                name=name, defaults={"size": len(data), "data": data}
            )
        return rec.name

    def exists(self, name):
        return self._model().objects.filter(name=name).exists()

    def delete(self, name):
        self._model().objects.filter(name=name).delete()

    def size(self, name):
        rec = self._model().objects.filter(name=name).only("size").first()
        if rec is None:
            raise FileNotFoundError("لا يوجد ملف محفوظ بهذا الاسم: %s" % name)
        return rec.size

    def get_available_name(self, name, max_length=None):
        name = (name or "file")[: (max_length or 500)]
        if not self.exists(name):
            return name
        base, ext = os.path.splitext(name)
        i = 1
        while True:
            candidate = "%s_%d%s" % (base, i, ext)
            if max_length:
                candidate = candidate[:max_length]
            if not self.exists(candidate):
                return candidate
            i += 1

    def url(self, name):
        # المرفقات تُقدَّم عبر مسارات محمية في التطبيق، لا عبر رابط مباشر.
        from django.conf import settings
        return "%s%s" % (settings.MEDIA_URL, name)

    def listdir(self, path):
        raise NotImplementedError("التخزين في قاعدة البيانات لا يدعم سرد المجلدات")
