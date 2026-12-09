from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import TestCase

from core.models import StoredBlob


class DatabaseStorageTests(TestCase):
    """تخزين المرفقات في قاعدة البيانات: يحفظ ويقرأ ويحذف، ويبقى بعد أي نشر."""

    def test_save_open_delete_round_trip(self):
        payload = b"%PDF-1.4 test bytes"
        name = default_storage.save("uploads/اختبار.pdf", ContentFile(payload))
        self.assertTrue(StoredBlob.objects.filter(name=name).exists())
        self.assertEqual(default_storage.size(name), len(payload))
        self.assertTrue(default_storage.exists(name))
        with default_storage.open(name) as fh:
            self.assertEqual(fh.read(), payload)
        default_storage.delete(name)
        self.assertFalse(default_storage.exists(name))

    def test_same_name_gets_a_free_variant(self):
        first = default_storage.save("dup.txt", ContentFile(b"1"))
        second = default_storage.save("dup.txt", ContentFile(b"2"))
        self.assertNotEqual(first, second)
        with default_storage.open(first) as fh:
            self.assertEqual(fh.read(), b"1")
        with default_storage.open(second) as fh:
            self.assertEqual(fh.read(), b"2")
