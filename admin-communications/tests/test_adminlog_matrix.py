"""مصفوفة سيناريوهات السجل الإداري بالأدوار (بيانات وهمية). تكتب النتيجة في /tmp/adminlog_matrix.json."""
import json
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import Role, UserRoleAssignment
from adminlog.models import ActionType, LogAction, LogRecord, State, SubjectClass
from tests.docarchive_fixture import PDF, build

_VAULT = tempfile.mkdtemp()
ROWS = []
LBL = {"employee": "موظف (صاحب الموضوع)", "secretary": "سكرتير القسم", "colleague": "زميل موظف بنفس القسم",
       "section_head": "رئيس القسم", "dept_head": "مدير الإدارة", "general_manager": "المدير العام",
       "sector_head": "رئيس القطاع", "other_sector": "مستخدم من قطاع آخر", "admin": "مدير النظام"}
CODE = {"section_head": "SUPERVISOR", "dept_head": "SUPERVISOR", "general_manager": "GENERAL_MANAGER", "sector_head": "SECTOR_HEAD", "secretary": "SECRETARIAT"}


def rec(group, scenario, expected, actual):
    ROWS.append({"group": group, "scenario": scenario, "expected": str(expected), "actual": str(actual), "pass": expected == actual})


def _first_tx_id():
    """أول نوع معاملة حقيقي؛ يتعمل لو القاعدة فاضية (الاختبارات اللي ما بتزرعش البيانات)."""
    from core.models import TransactionType

    tx = TransactionType.objects.filter(is_active=True).exclude(code="ADMIN_LOG").first()
    if tx is None:
        tx = TransactionType.objects.create(code="TEST_TX", name="نوع تجريبي", is_active=True)
    return tx.id


@override_settings(SECURE_STORAGE_ROOT=_VAULT)
class LogMatrix(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.u, cls.units = build()
        for r, code in CODE.items():
            role, _ = Role.objects.get_or_create(code=code, defaults={"name": code})
            UserRoleAssignment.objects.create(user=cls.u[r], role=role, org_unit=cls.units[r],
                                              sector=cls.units[r].sector if code == "SECTOR_HEAD" else None)

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        json.dump(ROWS, open("/tmp/adminlog_matrix.json", "w"), ensure_ascii=False, indent=1)

    def cl(self, r):
        c = Client()
        c.login(username=self.u[r].username, password="pw")
        return c

    def mk(self, title="موضوع تجريبي", note="ملاحظة", files=True):
        data = {"title": title, "tx": _first_tx_id(), "start_date": "2026-12-01", "note": note}
        if files:
            data["docfile"] = SimpleUploadedFile("a.pdf", PDF, "application/pdf")
        r = self.cl("employee").post(reverse("adminlog:new"), data)
        return r, LogRecord.objects.filter(subject__title=title).first()

    def test_01_seed_lookups_are_data(self):
        rec("lookups", "التصنيفات والحالات وتصنيفات الإجراءات موجودة كبيانات في الجداول", (6, 5, 4), (SubjectClass.objects.count(), ActionType.objects.count(), State.objects.count()))
        n = State.objects.create(name="حالة جديدة اختبارية", tone="gray")
        r, s = self.mk("بحالة جديدة")
        html = self.cl("employee").get(reverse("adminlog:detail", args=[s.id])).content.decode()
        rec("lookups", "حالة أضيفت كبيانات تظهر في نموذج الإجراء فورا بدون تعديل كود", True, "حالة جديدة اختبارية" in html)
        n.is_active = False
        n.save()
        html = self.cl("employee").get(reverse("adminlog:detail", args=[s.id])).content.decode()
        rec("lookups", "حالة عُطّلت تختفي من النموذج", False, "حالة جديدة اختبارية" in html)

    def test_02_visibility_by_role(self):
        r, s = self.mk("موضوع الرؤية")
        rec("create", "الموظف ينشئ موضوعا: يُحفظ ويتحول للسجل", (302, 1), (r.status_code, LogRecord.objects.filter(subject__title="موضوع الرؤية").count()))
        want = {"employee": True, "secretary": True, "colleague": False, "section_head": True, "dept_head": True, "general_manager": True,
                "sector_head": True, "other_sector": False, "admin": True}
        for role, exp in want.items():
            c = self.cl(role)
            lst = "موضوع الرؤية" in c.get(reverse("adminlog:browse")).content.decode()
            det = c.get(reverse("adminlog:detail", args=[s.id])).status_code
            fl = c.get(reverse("adminlog:file", args=[s.actions.first().files.first().id])).status_code
            rec("visibility", LBL[role] + " : القائمة", exp, lst)
            rec("visibility", LBL[role] + " : صفحة الموضوع", 200 if exp else 404, det)
            rec("visibility", LBL[role] + " : ملف الإجراء", 200 if exp else 404, fl)
        a = self.cl("colleague").post(reverse("adminlog:action_add", args=[s.id]), {})
        rec("visibility", "الزميل لا يستطيع إضافة إجراء على موضوع لا يراه", 404, a.status_code)
        ed = self.cl("other_sector").get(reverse("adminlog:action_edit", args=[s.actions.first().id]))
        rec("visibility", "قطاع آخر لا يفتح تعديل إجراء لا يراه", 404, ed.status_code)

    def test_03_current_state_follows_latest_action(self):
        r, s = self.mk("موضوع الحالة")
        st = {x.name: x for x in State.objects.all()}
        t = ActionType.objects.get(name="متابعة")
        c = self.cl("section_head")
        add = lambda state, date, note="": c.post(reverse("adminlog:action_add", args=[s.id]), {"action_type": t.id, "state": st[state].id, "action_date": date, "note": note})
        rec("state", "بعد التسجيل: الحالة جديد", "جديد", LogRecord.objects.get(pk=s.id).current_state.name)
        add("تحت الإجراء", "2026-12-03", "x")
        rec("state", "إجراء جديد بحالة تحت الإجراء: الحالة الحالية تتبعه", "تحت الإجراء", LogRecord.objects.get(pk=s.id).current_state.name)
        add("معلق", "2026-12-05")
        rec("state", "إجراء أحدث بحالة معلق", "معلق", LogRecord.objects.get(pk=s.id).current_state.name)
        add("تم", "2026-12-02")
        rec("state", "إجراء بتاريخ أقدم لا يغيّر الحالة الحالية (آخر إجراء بالتاريخ)", "معلق", LogRecord.objects.get(pk=s.id).current_state.name)
        latest = LogAction.objects.filter(record=s).order_by("-action_date", "-id").first()
        c.post(reverse("adminlog:action_edit", args=[latest.id]), {"action_type": t.id, "state": st["تم"].id, "action_date": "2026-12-05", "note": "عدّلت"})
        rec("state", "تعديل حالة آخر إجراء يغيّر الحالة الحالية", "تم", LogRecord.objects.get(pk=s.id).current_state.name)
        old = LogAction.objects.filter(record=s).order_by("action_date", "id").first()
        c.post(reverse("adminlog:action_edit", args=[old.id]), {"action_type": t.id, "state": st["معلق"].id, "action_date": "2026-12-01", "note": "قديم"})
        rec("state", "تعديل حالة إجراء قديم لا يغيّر الحالة الحالية", "تم", LogRecord.objects.get(pk=s.id).current_state.name)
        c.post(reverse("adminlog:action_edit", args=[old.id]), {"action_type": t.id, "state": st["معلق"].id, "action_date": "2026-12-20", "note": "صار الأحدث"})
        rec("state", "تعديل تاريخ إجراء قديم ليصير الأحدث: الحالة تتبعه", "معلق", LogRecord.objects.get(pk=s.id).current_state.name)
        a = LogAction.objects.get(pk=old.id)
        rec("state", "التعديل يسجَّل باسم من عدّل", ("section_head", True), (a.edited_by.username, a.edited_at is not None))
        html = self.cl("employee").get(reverse("adminlog:detail", args=[s.id])).content.decode()
        rec("state", "صفحة الموضوع تعرض الحالة الحالية وكل الإجراءات", True, "معلق" in html and html.count(">تعديل<") >= 4)
        rec("state", "الموظف (غير القيادي) يضيف ويعدّل إجراءات موضوعه", 302, self.cl("employee").post(reverse("adminlog:action_add", args=[s.id]), {"action_type": t.id, "state": st["تم"].id, "action_date": "2026-12-25"}).status_code)
        rec("state", "…والحالة الحالية صارت تم", "تم", LogRecord.objects.get(pk=s.id).current_state.name)

    def test_04_files_and_inputs(self):
        r, s = self.mk("موضوع الملفات")
        t, st = ActionType.objects.first(), State.objects.first()
        c = self.cl("employee")
        base = {"action_type": t.id, "state": st.id, "action_date": "2026-12-06"}
        n0 = LogAction.objects.filter(record=s).count()
        bad = [("بدون تصنيف", {**base, "action_type": ""}), ("بدون حالة", {**base, "state": ""}), ("تاريخ خاطئ", {**base, "action_date": "x"}),
               ("حالة وهمية", {**base, "state": 99999})]
        for name, d in bad:
            c.post(reverse("adminlog:action_add", args=[s.id]), d)
            rec("invalid", "إجراء " + name + ": يُرفض ولا يُحفظ", n0, LogAction.objects.filter(record=s).count())
        c.post(reverse("adminlog:action_add", args=[s.id]), {**base, "docfile": SimpleUploadedFile("v.exe", b"MZ\x00bad", "application/octet-stream")})
        rec("invalid", "إجراء بملف exe: يُرفض", n0, LogAction.objects.filter(record=s).count())
        c.post(reverse("adminlog:action_add", args=[s.id]), {**base, "docfile": SimpleUploadedFile("f.pdf", b"not pdf", "application/pdf")})
        rec("invalid", "إجراء بملف PDF مزيف: يُرفض", n0, LogAction.objects.filter(record=s).count())
        with self.settings(MAX_UPLOAD_SIZE_MB=1):
            c.post(reverse("adminlog:action_add", args=[s.id]), {**base, "docfile": SimpleUploadedFile("b.pdf", PDF + b"0" * (1024 * 1024 + 5), "application/pdf")})
        rec("invalid", "إجراء بملف أكبر من الحد: يُرفض", n0, LogAction.objects.filter(record=s).count())
        c.post(reverse("adminlog:action_add", args=[s.id]), {**base, "note": "ok", "docfile": SimpleUploadedFile("ok.pdf", PDF, "application/pdf")})
        a = LogAction.objects.filter(record=s).order_by("-id").first()
        rec("files", "إجراء صحيح بملف: يُحفظ ومعه الملف", (n0 + 1, 1), (LogAction.objects.filter(record=s).count(), a.files.count()))
        c.post(reverse("adminlog:action_edit", args=[a.id]), {**base, "docfile": SimpleUploadedFile("two.png", b"\x89PNG\r\n\x1a\n0000", "image/png")})
        rec("files", "تعديل إجراء وإضافة ملف ثان", 2, a.files.count())
        for name, d in (("عنوان فارغ", {"title": ""}), ("تصنيف وهمي", {"tx": 99999}), ("تاريخ خاطئ", {"start_date": "zz"})):
            data = {"title": "ب", "tx": _first_tx_id(), "start_date": "2026-12-01", **d}
            before = LogRecord.objects.count()
            c.post(reverse("adminlog:new"), data)
            rec("invalid", "موضوع جديد " + name + ": يُرفض", before, LogRecord.objects.count())
        before = LogRecord.objects.count()
        r2, s2 = self.mk("بلا ملفات", files=False)
        rec("files", "موضوع بدون ملفات مسموح (المرفقات اختيارية)", (302, before + 1), (r2.status_code, LogRecord.objects.count()))
        rec("access", "بدون دخول: تحويل لتسجيل الدخول", (302, 302), (Client().get(reverse("adminlog:browse")).status_code, Client().get(reverse("adminlog:new")).status_code))
        html = c.get(reverse("adminlog:new")).content.decode()
        rec("form", "نموذج الموضوع: زر الاسكانر ورفع الملف وحقل الملاحظة موجودة", True, "data-pf-scan" in html and "data-pf-pick" in html and 'name="note"' in html)

    def test_05_filters_and_tile(self):
        r, s = self.mk("بحث فلتر")
        c = self.cl("employee")
        g = lambda **q: c.get(reverse("adminlog:browse"), q).content.decode()
        sc = SubjectClass.objects.first()
        other = SubjectClass.objects.exclude(pk=sc.pk).first()
        rec("filters", "بحث بالعنوان", True, "بحث فلتر" in g(q="فلتر") and "بحث فلتر" not in g(q="غير موجود"))
        rec("filters", "تصفية بالتصنيف", True, "بحث فلتر" in g(cls=sc.id) and "بحث فلتر" not in g(cls=other.id))
        rec("filters", "تصفية بالحالة الحالية", True, "بحث فلتر" in g(state=State.objects.get(name="جديد").id) and "بحث فلتر" not in g(state=State.objects.get(name="تم").id))
        rec("filters", "تصفية بتاريخ آخر إجراء", True, "بحث فلتر" in g(**{"from": "2026-12-01", "to": "2026-12-31"}) and "بحث فلتر" not in g(**{"from": "2027-01-01"}))
        rec("filters", "قيم فلتر خاطئة لا تكسر الصفحة", 200, c.get(reverse("adminlog:browse"), {"from": "bad", "cls": "x"}).status_code)
        for role in ("employee", "other_sector", "admin"):
            rec("tile", "البلاطة تظهر: " + LBL[role], True, "السجل الإداري" in self.cl(role).get("/apps/").content.decode())
        u = self.u["employee"]
        u.allowed_modules = "admin_comms"
        u.save()
        c = self.cl("employee")
        rec("tile", "صلاحيات مخصصة بدون التطبيق: لا بلاطة", False, "السجل الإداري" in c.get("/apps/").content.decode())
        rec("tile", "…والرابط المباشر ممنوع", True, c.get(reverse("adminlog:browse")).status_code != 200)
