from django.core.management import call_command
from django.test import Client, TestCase, override_settings

from accounts.models import User


def cl(name):
    c = Client(HTTP_HOST="localhost")
    c.force_login(User.objects.get(username=name))
    return c


@override_settings(ENABLE_DEV_ACCOUNT_SWITCHER=True, DEMO_ACCOUNT_SWITCHER=True, DEBUG=False,
                   DEMO_SWITCH_USERNAMES=("hr_sec", "hr_head"))
class DemoSwitcher(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo_data", verbosity=0)

    def test_demo_user_can_switch_to_demo_user(self):
        c = cl("hr_sec")
        r = c.post("/accounts/switch-user/", {"username": "hr_head", "next": "/"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(int(c.session["_auth_user_id"]), User.objects.get(username="hr_head").id)

    @override_settings(DEMO_SWITCH_USERNAMES=("*",))
    def test_star_lists_all_users_and_switches(self):
        c = cl("hr_sec")
        html = c.get("/").content.decode()
        for u in User.objects.filter(is_active=True):
            self.assertIn('value="%s"' % u.username, html)
        c.post("/accounts/switch-user/", {"username": "personnel_gm", "next": "/"})
        self.assertEqual(int(c.session["_auth_user_id"]), User.objects.get(username="personnel_gm").id)

    def test_cannot_switch_to_non_demo_user(self):
        c = cl("hr_sec")
        me = c.session["_auth_user_id"]
        c.post("/accounts/switch-user/", {"username": "chairman", "next": "/"})
        self.assertEqual(c.session["_auth_user_id"], me)

    def test_non_demo_user_cannot_use_switcher(self):
        c = cl("chairman")
        me = c.session["_auth_user_id"]
        r = c.post("/accounts/switch-user/", {"username": "hr_sec", "next": "/"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(c.session["_auth_user_id"], me)

    def test_list_is_limited_to_demo_users(self):
        html = cl("hr_sec").get("/").content.decode()
        self.assertIn("تبديل الحساب", html)
        self.assertNotIn('value="personnel_gm"', html)


@override_settings(ENABLE_DEV_ACCOUNT_SWITCHER=False, DEMO_ACCOUNT_SWITCHER=False, DEBUG=False)
class SwitcherOff(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo_data", verbosity=0)

    def test_off_by_default(self):
        c = cl("hr_sec")
        self.assertEqual(c.post("/accounts/switch-user/", {"username": "hr_head"}).status_code, 403)
        self.assertNotIn("تبديل الحساب", c.get("/").content.decode())
