import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from docarchive.models import AccessLog, ArchivedDocument
from docarchive.visibility import chain_above_user_ids, searchable_documents, visible_documents
from organization.models import Employee, OrgUnit, OrgUnitType, Sector

_VAULT = tempfile.mkdtemp()
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


@override_settings(SECURE_STORAGE_ROOT=_VAULT)
class DocArchiveTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        sec = Sector.objects.create(code="S", name="قطاع")
        ty = OrgUnitType.objects.create(code="T", name="نوع", level_order=1)
        top = OrgUnit.objects.create(code="A", name="الإدارة العليا", unit_type=ty, sector=sec)
        mid = OrgUnit.objects.create(code="B", name="الإدارة", unit_type=ty, sector=sec, parent=top)
        low = OrgUnit.objects.create(code="C", name="القسم", unit_type=ty, sector=sec, parent=mid)
        mk = lambda n, unit=None: User.objects.create_user(
            username=n, password="pw", **({"employee": Employee.objects.create(employee_number=n, full_name=n, job_title="x", current_unit=unit)} if unit else {}))
        cls.boss, cls.mgr, cls.me = mk("boss", top), mk("mgr", mid), mk("me", low)
        top.manager_employee, mid.manager_employee = cls.boss.employee, cls.mgr.employee
        top.save(), mid.save()
        cls.peer, cls.out, cls.admin = mk("peer", low), mk("outsider"), User.objects.create_user(username="adm", password="pw", is_superuser=True, is_staff=True)

    def mkdoc(self, secrecy, viewers, title="مستند"):
        d = ArchivedDocument.objects.create(title=title, doc_date="2026-12-01", secrecy=secrecy, created_by=self.me)
        d.viewers.set(list(viewers) + [self.me])
        return d

    def test_chain_above_is_archiver_and_managers(self):
        self.assertEqual(chain_above_user_ids(self.me), {self.me.id, self.mgr.id, self.boss.id})

    def test_only_ticked_and_archiver_see_even_admin_does_not(self):
        d = self.mkdoc("normal", [self.peer])
        for u, ok in ((self.me, 1), (self.peer, 1), (self.out, 0), (self.admin, 0), (self.boss, 0)):
            self.assertEqual(visible_documents(u).filter(pk=d.pk).exists(), bool(ok), u.username)

    def test_top_secret_absent_from_search_but_secret_searchable_in_scope(self):
        top = self.mkdoc("top", [self.peer], "سرى جدا")
        sec = self.mkdoc("secret", [self.peer], "سرى")
        self.assertFalse(searchable_documents(self.peer).filter(pk=top.pk).exists())
        self.assertTrue(searchable_documents(self.peer).filter(pk=sec.pk).exists())
        self.assertFalse(searchable_documents(self.out).filter(pk=sec.pk).exists())
        self.client.login(username="peer", password="pw")
        self.assertNotContains(self.client.get(reverse("docarchive:browse"), {"q": "سرى"}), "سرى جدا</td>")
        self.assertContains(self.client.get(reverse("docarchive:browse")), "سرى جدا")

    def _create(self, secrecy="normal", ticked=()):
        self.client.login(username="me", password="pw")
        return self.client.post(reverse("docarchive:new"), {
            "title": "قرار تجربة", "classification": "letter", "doc_date": "2026-12-02", "secrecy": secrecy,
            "resevers": [str(x.id) for x in ticked], "docfile": SimpleUploadedFile("a.pdf", PDF, "application/pdf")})

    def test_create_adds_archiver_and_ticked_only(self):
        r = self._create("normal", [self.mgr])
        self.assertEqual(r.status_code, 302)
        d = ArchivedDocument.objects.get(title="قرار تجربة")
        self.assertEqual(set(d.viewers.values_list("username", flat=True)), {"me", "mgr"})
        self.assertEqual(d.files.count(), 1)

    def test_create_requires_file_and_title(self):
        self.client.login(username="me", password="pw")
        r = self.client.post(reverse("docarchive:new"), {"title": "", "classification": "letter", "doc_date": "2026-12-02", "secrecy": "normal"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(ArchivedDocument.objects.count(), 0)

    def test_new_form_renders_with_default_chain_preticked(self):
        self.client.login(username="me", password="pw")
        html = self.client.get(reverse("docarchive:new")).content.decode()
        self.assertIn("حدد من يُسمح له بالاطلاع وفق تصنيف المستند. الافتراضي: أنت والمستويات الأعلى صلاحية.", html)
        for n in ("boss", "mgr"):
            self.assertRegex(html, r'<option value="%d"[^>]*selected' % User.objects.get(username=n).id)
        self.assertNotRegex(html, r'<option value="%d"[^>]*selected' % self.out.id)

    def test_file_access_and_logging(self):
        self._create("secret", [self.peer])
        d = ArchivedDocument.objects.get(title="قرار تجربة")
        url = reverse("docarchive:file", args=[d.files.first().id])
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.login(username="outsider", password="pw")
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.login(username="peer", password="pw")
        self.assertEqual(self.client.get(url + "?a=open").status_code, 200)
        self.client.get(reverse("docarchive:print", args=[d.id]))
        self.client.get(url + "?a=print")
        self.assertEqual(list(AccessLog.objects.filter(user=self.peer).values_list("action", flat=True).order_by("id")), ["open", "print"])

    def test_normal_not_logged(self):
        self._create("normal", [self.peer])
        d = ArchivedDocument.objects.get(title="قرار تجربة")
        self.client.login(username="peer", password="pw")
        self.client.get(reverse("docarchive:file", args=[d.files.first().id]))
        self.assertEqual(AccessLog.objects.count(), 0)

    def test_tile_on_apps_home(self):
        self.client.login(username="me", password="pw")
        html = self.client.get(reverse("core:apps")).content.decode() if False else self.client.get("/apps/").content.decode()
        self.assertIn("أرشيف المستندات", html)
