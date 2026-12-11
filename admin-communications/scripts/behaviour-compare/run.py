"""Four-account behaviour scenario for the adminlog / comms / followup surface.

Drives the same steps against a running server and records, for each step: HTTP status,
final URL, a few visible-text probes, the page HTML, and a 1280x650 screenshot.
Run the same script against both versions and diff the results.
"""
import json
import os
import re
import sys

from playwright.sync_api import sync_playwright

BASE = sys.argv[1].rstrip("/")
OUT = sys.argv[2]
os.makedirs(OUT, exist_ok=True)

PROBES = ["المسؤول الحالي", "الإجراء التالي مسند إلى", "متأخر", "بدون إسناد", "الوارد", "الموضوعات"]
results = []


def login(page, user, password="pw"):
    """Sign in through the app's own login view (form POST), then reuse the session cookies."""
    page.context.clear_cookies()
    page.goto(f"{BASE}/accounts/login/")
    csrf = next((c["value"] for c in page.context.cookies() if c["name"] == "csrftoken"), "")
    resp = page.request.post(
        f"{BASE}/accounts/login/",
        form={"username": user, "password": password, "csrfmiddlewaretoken": csrf, "next": "/"},
        headers={"Referer": f"{BASE}/accounts/login/"},
    )
    if resp.status not in (200, 302) or "sessionid" not in {c["name"] for c in page.context.cookies()}:
        raise SystemExit("login failed for %s (%s)" % (user, resp.status))


def shot(page, name, step, note=""):
    print("STEP", name, page.url, flush=True)
    try:
        page.wait_for_load_state("domcontentloaded", timeout=8000)
    except Exception:
        pass
    page.wait_for_timeout(250)
    html = ""
    for _ in range(4):
        try:
            html = page.content()
            break
        except Exception:
            page.wait_for_timeout(300)
    path = os.path.join(OUT, f"{name}.html")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html)
    page.screenshot(path=os.path.join(OUT, f"{name}.png"), full_page=False)
    text = re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"\s+", " ", text)
    results.append({
        "step": step,
        "name": name,
        "url": page.url.replace(BASE, ""),
        "note": note,
        "probes": {p: (p in text) for p in PROBES},
        "markers": {
            "data-overdue=1": 'data-overdue="1"' in html,
            "data-holder=colleague": 'data-holder="' in html,
        },
        "title_seen": "طلب نقل أ. نادر" in text,
    })
    return html


def submit(page, form_sel):
    page.evaluate(
        "(sel) => { const f = document.querySelector(sel); if (!f) { throw new Error('form not found: ' + sel); } f.submit(); }",
        form_sel,
    )
    try:
        page.wait_for_load_state("domcontentloaded", timeout=8000)
    except Exception:
        pass
    page.wait_for_timeout(250)


def field(page, form_sel, name, value, by_label=False):
    """Set a field inside a form (works for hidden forms too). by_label matches a select option text."""
    page.evaluate(
        """([sel, name, value, byLabel]) => {
            const f = document.querySelector(sel);
            if (!f) { throw new Error('form not found: ' + sel); }
            const el = f.querySelector(`[name="${name}"]`);
            if (!el) { throw new Error('field not found: ' + name); }
            if (byLabel && el.type === 'checkbox') {
                const all = Array.from(f.querySelectorAll(`[name="${name}"]`));
                const hit = all.find(c => (c.closest('li') || c.parentElement).textContent.includes(value));
                if (!hit) { throw new Error('checkbox not found: ' + value); }
                hit.checked = true;
                hit.dispatchEvent(new Event('change', {bubbles: true}));
                return;
            }
            if (byLabel && el.tagName === 'SELECT') {
                const opt = Array.from(el.options).find(o => o.textContent.trim().includes(value));
                if (!opt) { throw new Error('option not found: ' + value); }
                el.value = opt.value;
            } else {
                el.value = value;
            }
            el.dispatchEvent(new Event('change', {bubbles: true}));
        }""",
        [form_sel, name, value, by_label],
    )


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": 1280, "height": 650})

    # ---- transfers_emp: registers a subject in السجل الإداري ----
    login(page, "transfers_sup")
    page.goto(f"{BASE}/adminlog/")
    shot(page, "01_adminlog_browse", "browse empty")

    page.goto(f"{BASE}/adminlog/new/")
    shot(page, "02_adminlog_new", "new form")
    field(page, "#al-form", "title", "طلب نقل أ. نادر إلى قسم التسويات")
    field(page, "#al-form", "classification", "نقل", by_label=True)
    field(page, "#al-form", "note", "طلب الموظف النقل لظروف السكن.")
    submit(page, "#al-form")
    shot(page, "03_after_create", "after create")

    # open the record we just created (the newest /adminlog/<id>/ link on the list)
    html = page.content()
    ids = [int(m) for m in re.findall(r"/adminlog/(\d+)/", html)]
    detail_url = f"{BASE}/adminlog/{max(ids)}/"
    page.goto(detail_url)
    shot(page, "04_adminlog_detail", "detail after create")

    # add an action assigned to the supervisor with a due date
    field(page, "#al-addform", "action_type", "متابعة", by_label=True)
    field(page, "#al-addform", "state", "تحت الإجراء", by_label=True)
    field(page, "#al-addform", "note", "إحالة للدراسة مع تحديد مسؤول الإجراء التالي.")
    field(page, "#al-addform", "assigned_to", "أ. نادر مختص تنقلات", by_label=True)
    field(page, "#al-addform", "due_date", page.evaluate("() => new Date(Date.now()+3*864e5).toISOString().slice(0,10)"))
    submit(page, "#al-addform")
    shot(page, "05_after_action", "after action with assignment")

    # refer to the supervisor
    page.goto(detail_url)
    field(page, "#al-refform", "target_user_ids", "أ. نادر مختص تنقلات", by_label=True)
    field(page, "#al-refform", "required", "دراسة الطلب وإبداء الرأي في النقل")
    field(page, "#al-refform", "state", "تحت الإجراء", by_label=True)
    field(page, "#al-refform", "note", "إحالة لدراسة النقل.")
    submit(page, "#al-refform")
    shot(page, "06_after_referral", "after referral")

    # ---- transfers_sup: receives and answers the referral ----
    login(page, "transfers_emp")
    page.goto(f"{BASE}/adminlog/inbox/")
    shot(page, "07_inbox", "supervisor inbox")

    page.goto(f"{BASE}/adminlog/inbox/")
    page.evaluate("document.querySelector('form[action*=\"receive\"]').submit()")
    page.wait_for_load_state("domcontentloaded")
    shot(page, "08_after_receive", "after receive")

    page.goto(f"{BASE}/adminlog/inbox/")
    form_sel = 'form[action*="respond"]'
    field(page, form_sel, "response_notes", "النقل متاح بعد موافقة رئيس القسم المستقبِل.")
    submit(page, form_sel)
    page.wait_for_load_state("domcontentloaded")
    shot(page, "09_after_respond", "after respond")

    # ---- hr_sec: registers a subject in الاتصالات الإدارية ----
    login(page, "hr_sec")
    page.goto(f"{BASE}/subjects/create/")
    shot(page, "10_comms_new", "comms new subject form")
    try:
        page.evaluate("""() => {
            const set = (name, value) => {
                const el = document.querySelector(`[name="${name}"]`);
                if (!el) return false;
                if (el.tagName === 'SELECT') {
                    const opt = value ? Array.from(el.options).find(o => o.textContent.includes(value)) : el.options[0];
                    if (opt) el.value = opt.value;
                } else {
                    el.value = value || el.value;
                }
                el.dispatchEvent(new Event('change', {bubbles: true}));
                return true;
            };
            set('title', 'طلب بيان لجهة رقابية');
            set('transaction_type_id', '');
            set('priority_id', '');
            set('confidentiality_id', '');
            set('org_unit_id', '');
            set('sector_id', '');
        }""")
        page.evaluate("document.querySelector('form').submit()")
        page.wait_for_timeout(1200)
        shot(page, "11_comms_after_create", "comms after create")
    except Exception as exc:
        results.append({"step": "comms create", "error": str(exc)[:200]})

    page.goto(f"{BASE}/subjects/")
    shot(page, "12_comms_list", "comms subject list")

    # ---- hr_head: followup view of the same subjects ----
    login(page, "hr_head")
    page.goto(f"{BASE}/followup/")
    shot(page, "13_followup_home", "followup home")
    page.goto(f"{BASE}/followup/subjects/")
    shot(page, "14_followup_list", "followup subject list")
    page.goto(f"{BASE}/adminlog/")
    shot(page, "15_adminlog_as_head", "adminlog as sector head")

    browser.close()

with open(os.path.join(OUT, "results.json"), "w", encoding="utf-8") as fh:
    json.dump(results, fh, ensure_ascii=False, indent=1)
print(json.dumps([{k: r[k] for k in ("step", "url", "title_seen")} for r in results], ensure_ascii=False, indent=1))
