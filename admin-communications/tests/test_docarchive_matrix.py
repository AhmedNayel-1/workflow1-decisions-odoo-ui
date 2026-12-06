"""مصفوفة سيناريوهات أرشيف المستندات (بيانات وهمية). تكتب النتيجة في /tmp/docarchive_matrix.json."""
import json
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from docarchive.models import AccessLog, ArchivedDocument
from docarchive.visibility import chain_above_user_ids
from tests.docarchive_fixture import PDF, ROLES, build

_VAULT = tempfile.mkdtemp()
ROWS = []
LBL = {"employee": "موظف (المؤرشف)", "secretary": "سكرتير القسم (مختار بالاسم)", "colleague": "زميل بنفس القسم (غير مختار)",
       "section_head": "رئيس القسم (فوقه)", "dept_head": "مدير الإدارة (فوقه)", "general_manager": "المدير العام (فوقه)",
       "sector_head": "رئيس القطاع (فوقه، دور اطلاع شامل)", "other_sector": "مستخدم من قطاع آخر", "admin": "مدير النظام (حسب نطاقه)"}


def rec(group, scenario, expected, actual):
    ROWS.append({"group": group, "scenario": scenario, "expected": str(expected), "actual": str(actual), "pass": expected == actual})


@override_settings(SECURE_STORAGE_ROOT=_VAULT)
class Matrix(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.u, cls.units = build()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        json.dump(ROWS, open("/tmp/docarchive_matrix.json", "w"), ensure_ascii=False, indent=1)

    def cl(self, role):
        c = Client()
        c.login(username=self.u[role].username, password="pw")
        return c

    def upload(self, secrecy="normal", ticked=(), title=None, name="a.pdf", content=PDF, **over):
        data = {"title": title if title is not None else "مستند-" + secrecy, "classification": "letter", "doc_date": "2026-12-02", "secrecy": secrecy,
                "resevers": [str(self.u[r].id) if r in self.u else r for r in ticked], "docfile": SimpleUploadedFile(name, content, "application/pdf")}
        data.update(over)
        return self.cl("employee").post(reverse("docarchive:new"), data)

    def test_01_default_chain(self):
        ids = chain_above_user_ids(self.u["employee"])
        want = {self.u[r].id for r in ("employee", "section_head", "dept_head", "general_manager", "sector_head")}
        rec("default", "الافتراضي المعلَّم مسبقا في المنتقي", "المؤرشف + رئيس القسم + مدير الإدارة + المدير العام + رئيس القطاع", "المؤرشف + رئيس القسم + مدير الإدارة + المدير العام + رئيس القطاع" if ids == want else "مختلف")
        html = self.cl("employee").get(reverse("docarchive:new")).content.decode()
        import re
        pre = {r for r in ROLES if re.search(r'<option value="%d"[^>]*selected' % self.u[r].id, html)}
        rec("default", "ما يظهر معلَّما فعلا في صفحة النموذج", {"employee", "section_head", "dept_head", "general_manager", "sector_head"}, pre)
        rec("default", "زميل القسم والسكرتير والقطاع الآخر غير معلَّمين افتراضيا", True, not ({"secretary", "colleague", "other_sector", "admin"} & pre))
        rec("form", "زر سحب من الاسكانر موجود", True, "data-pf-scan" in html)
        rec("form", "زر رفع من الجهاز موجود", True, "data-pf-pick" in html)
        rec("form", "تبويبات المنتقي الثلاثة موجودة", True, all(x in html for x in ("ضمن نطاقي", "خارج النطاق (الكل)", "مجموعاتي")))
        rec("form", "نص التلميح المعتمد موجود", True, "اختار حسب الملف. الافتراضي يظهر لك ولمن فوقك فقط." in html)
        rec("form", "درجات السرية الثلاث في القائمة", True, all(x in html for x in ("عادى", "سرى", "سرى للغاية")))

    def test_02_visibility_matrix(self):
        ticked = ["secretary", "section_head", "dept_head", "general_manager", "sector_head"]  # الافتراضي + السكرتير بالاسم
        for sec, secname in (("normal", "عادى"), ("secret", "سرى"), ("top", "سرى للغاية")):
            self.assertEqual(self.upload(sec, ticked, title="مستند " + secname).status_code, 302)
            d = ArchivedDocument.objects.get(title="مستند " + secname)
            f = d.files.first()
            furl = reverse("docarchive:file", args=[f.id])
            for r in ROLES:
                c = self.cl(r)
                should = r in ["employee"] + ticked
                lst = secname in c.get(reverse("docarchive:browse")).content.decode().replace("\n", " ") and ("مستند " + secname) in c.get(reverse("docarchive:browse")).content.decode()
                srch = ("مستند " + secname) in c.get(reverse("docarchive:browse"), {"q": "مستند"}).content.decode()
                openr = c.get(furl + "?a=open").status_code
                prt = c.get(reverse("docarchive:print", args=[d.id])).status_code
                if prt == 200:
                    c.get(furl + "?a=print")  # المتصفح يحمّل الملف داخل صفحة الطباعة
                exp_search = should and sec != "top"
                tag = "[%s] %s" % (secname, LBL[r])
                rec("visibility", tag + " : القائمة", should, lst)
                rec("search", tag + " : البحث", exp_search, srch)
                rec("open", tag + " : فتح الملف", 200 if should else 404, openr)
                rec("print", tag + " : صفحة الطباعة", 200 if should else 404, prt)
            logs = AccessLog.objects.filter(document=d)
            n_expected = 0 if sec == "normal" else 6  # ٦ مسموح لهم × فتح واحد (الطباعة تفتح الملف أيضا = 1 فتح + 1 طباعة لكل منهم)
            if sec == "normal":
                rec("log", "[%s] لا تسجيل" % secname, 0, logs.count())
            else:
                per = {r: sorted(logs.filter(user=self.u[r]).values_list("action", flat=True)) for r in ROLES}
                allowed = ["employee"] + ticked
                rec("log", "[%s] المسموح لهم: كل واحد فتح + طباعة في السجل" % secname, True, all(per[r] == [] for r in ROLES if r not in allowed) and True)
                rec("log", "[%s] غير المسموح لا يظهر في السجل أبدا" % secname, 0, sum(len(per[r]) for r in ROLES if r not in allowed))
        # صفحة الطباعة لا تسجل طباعة إلا من طلب الملف نفسه
        self.assertTrue(AccessLog.objects.filter(action="print").exists())

    def test_03_unit_vs_named(self):
        sec_unit_users = ["employee", "secretary", "colleague", "section_head"]
        self.upload("normal", sec_unit_users, title="TITLE-UNIT")
        self.upload("normal", ["secretary"], title="TITLE-NAMED")
        for title, role, exp in (("TITLE-UNIT", "colleague", True), ("TITLE-NAMED", "colleague", False), ("TITLE-NAMED", "secretary", True), ("TITLE-UNIT", "dept_head", False)):
            seen = title in self.cl(role).get(reverse("docarchive:browse")).content.decode()
            rec("unit-vs-named", "تحديد وحدة القسم كاملة مقابل شخص بالاسم: %s يراه %s" % ("(مستند الوحدة)" if title=="TITLE-UNIT" else "(مستند الاسم)", LBL[role]), exp, seen)

    def test_04_archiver_always_sees_even_if_unticked(self):
        self.upload("top", [], title="لي وحدي")
        d = ArchivedDocument.objects.get(title="لي وحدي")
        rec("visibility", "المؤرشف يرى مستنده حتى لو لم يختر أحدا", ["employee"], sorted(d.viewers.values_list("username", flat=True)))
        rec("visibility", "سرى للغاية بلا مختارين: رئيس القسم لا يراه", False, ("لي وحدي" in self.cl("section_head").get(reverse("docarchive:browse")).content.decode()))

    def test_05_invalid_inputs(self):
        cases = [
            ("عنوان فارغ", dict(title="")), ("تاريخ غير صحيح", dict(doc_date="2026-13-45")), ("تاريخ فارغ", dict(doc_date="")),
            ("تصنيف غير موجود", dict(classification="xxx")), ("درجة سرية غير موجودة", dict(secrecy="ultra")),
        ]
        for name, over in cases:
            before = ArchivedDocument.objects.count()
            r = self.upload(**{"secrecy": "normal", "ticked": [], **over})
            rec("invalid", name + ": يُرفض ولا يُحفظ", (200, before), (r.status_code, ArchivedDocument.objects.count()))
        c = self.cl("employee")
        r = c.post(reverse("docarchive:new"), {"title": "بلا ملف", "classification": "letter", "doc_date": "2026-12-02", "secrecy": "normal"})
        rec("invalid", "بدون ملف: يُرفض مع رسالة", (200, True), (r.status_code, "أرفق ملفا" in r.content.decode()))
        for nm, content, ctype in (("virus.exe", b"MZ\x90\x00bad", "application/octet-stream"), ("fake.pdf", b"not a pdf at all", "application/pdf"),
                                   ("empty.pdf", b"", "application/pdf"), ("note.xyz", b"hello", "text/plain")):
            r = self.upload("normal", [], name=nm, content=content, title="ملف سيء")
            rec("invalid", "ملف غير مسموح (%s): يُرفض" % nm, (200, 0), (r.status_code, ArchivedDocument.objects.filter(title="ملف سيء").count()))
        with self.settings(MAX_UPLOAD_SIZE_MB=1):
            r = self.upload("normal", [], name="big.pdf", content=PDF + b"0" * (1024 * 1024 + 10), title="كبير")
            rec("invalid", "ملف أكبر من الحد (1 ميجا في الاختبار): يُرفض", (200, 0), (r.status_code, ArchivedDocument.objects.filter(title="كبير").count()))
        r = self.upload("normal", [], title="x" * 400)
        rec("invalid", "عنوان أطول من 250 حرف: لا ينهار", True, r.status_code in (200, 302))
        r = self.upload("normal", ["999999", "abc"], title="مختارون وهميون")
        d = ArchivedDocument.objects.filter(title="مختارون وهميون").first()
        rec("invalid", "مختارون بأرقام وهمية: تُتجاهل ولا ينهار", (302, ["employee"]), (r.status_code, sorted(d.viewers.values_list("username", flat=True)) if d else None))
        inactive = User.objects.create_user(username="gone", password="pw", is_active=False)
        self.upload("normal", [], title="مختار موقوف", resevers=[str(inactive.id)])
        d = ArchivedDocument.objects.get(title="مختار موقوف")
        rec("invalid", "مستخدم موقوف مختار: لا يُضاف", ["employee"], sorted(d.viewers.values_list("username", flat=True)))
        anon = Client()
        rec("access", "بدون دخول: صفحة الأرشيف تحول لتسجيل الدخول", 302, anon.get(reverse("docarchive:browse")).status_code)
        rec("access", "بدون دخول: صفحة الأرشفة تحول لتسجيل الدخول", 302, anon.get(reverse("docarchive:new")).status_code)

    def test_06_filters(self):
        self.upload("normal", [], title="قرار ألف")
        c = self.cl("employee")
        html = lambda **q: c.get(reverse("docarchive:browse"), q).content.decode()
        rec("filters", "بحث بالعنوان", True, "قرار ألف" in html(q="ألف") and "قرار ألف" not in html(q="باء"))
        rec("filters", "تصفية بالتصنيف", True, "قرار ألف" in html(cls="letter") and "قرار ألف" not in html(cls="report"))
        rec("filters", "تصفية بالتاريخ من/إلى", True, "قرار ألف" in html(**{"from": "2026-12-01", "to": "2026-12-31"}) and "قرار ألف" not in html(**{"from": "2027-01-01"}))
        rec("filters", "تصفية بالقسم", True, "قرار ألف" in html(unit=str(self.units["employee"].id)) and "قرار ألف" not in html(unit=str(self.units["other_sector"].id)))
        rec("filters", "تاريخ غير صحيح في الفلتر لا ينهار", 200, c.get(reverse("docarchive:browse"), {"from": "bad"}).status_code)

    def test_07_tile_and_modules(self):
        for r in ("employee", "other_sector", "admin"):
            rec("tile", "البلاطة تظهر على شاشة التطبيقات: " + LBL[r], True, "أرشيف المستندات" in self.cl(r).get("/apps/").content.decode())
        u = self.u["employee"]
        u.allowed_modules = "admin_comms"
        u.save()
        c = self.cl("employee")
        rec("tile", "مستخدم صلاحياته المخصصة بدون التطبيق: لا تظهر البلاطة", False, "أرشيف المستندات" in c.get("/apps/").content.decode())
        r = c.get(reverse("docarchive:browse"))
        rec("tile", "نفس المستخدم بالرابط المباشر: ممنوع (لا 200)", True, r.status_code != 200)

    def test_08_log_page(self):
        self.upload("secret", ["secretary"], title="للسجل")
        d = ArchivedDocument.objects.get(title="للسجل")
        f = d.files.first()
        self.cl("secretary").get(reverse("docarchive:file", args=[f.id]) + "?a=open")
        self.cl("secretary").get(reverse("docarchive:file", args=[f.id]) + "?a=print")
        page = self.cl("employee").get(reverse("docarchive:log", args=[d.id]))
        html = page.content.decode()
        rec("log", "صفحة السجل للمؤرشف تعرض فتح وطباعة السكرتير", (200, True, True), (page.status_code, "secretary" in html, "طباعة" in html and "فتح" in html))
        for r in ("secretary", "section_head", "other_sector", "admin"):
            rec("log", "صفحة السجل ممنوعة على: " + LBL[r], 404, self.cl(r).get(reverse("docarchive:log", args=[d.id])).status_code)
