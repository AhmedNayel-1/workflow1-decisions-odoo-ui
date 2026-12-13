"""الجهة الداخلية في نموذج الموضوع: ما تفضلش فاضية لمستخدم وحدته في قمة الهيكل.

مكتب رئيس مجلس الإدارة هو جذر الشجرة، فكل الوحدات تابعة له؛ وكانت القاعدة «كل الوحدات
ما عدا وحدتك وما تحتها» بتحجب الجميع، فيظهر «لا توجد نتائج» في قائمة الجهة الداخلية.
"""
from django.core.management import call_command
from django.test import TestCase

from accounts.models import User
from organization.models import OrgUnit
from subjects.views import _outgoing_unit_ids


class InternalEntityScopeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo_data", verbosity=0)

    def test_root_unit_user_still_has_internal_entities(self):
        u = User.objects.get(username="chairman")
        self.assertIsNotNone(u.current_unit)
        self.assertIsNone(u.current_unit.parent_id, "المفروض إن وحدة الرئيس هي جذر الشجرة")
        ids = _outgoing_unit_ids(u)
        self.assertTrue(ids, "قائمة الجهة الداخلية ما تفضلش فاضية لمستخدم في قمة الهيكل")
        self.assertNotIn(u.current_unit.id, ids, "وحدته نفسها ما تظهرش كجهة داخلية")

    def test_unit_user_still_excludes_own_subtree(self):
        u = User.objects.get(username="hr_sec")
        ids = _outgoing_unit_ids(u)
        self.assertTrue(ids)
        self.assertNotIn(u.current_unit.id, ids)
        for unit in OrgUnit.objects.filter(id__in=ids):
            self.assertNotEqual(unit.parent_id, u.current_unit.id, "الوحدات التابعة له تفضل محجوبة")

    def test_user_without_unit_sees_everything(self):
        u = User.objects.create_user(username="no_unit", password="pw")
        self.assertEqual(len(_outgoing_unit_ids(u)), OrgUnit.objects.filter(is_active=True).count())
