from django.test import Client, TestCase

from accounts.models import User


class AppsNavbar(TestCase):
    @classmethod
    def setUpTestData(cls):
        User.objects.create_user(username="adm", password="pw", is_superuser=True, is_staff=True)

    def get(self, url):
        c = Client(HTTP_HOST="localhost")
        c.force_login(User.objects.get(username="adm"))
        return c.get(url, follow=True).content.decode()

    def test_apps_screen_has_no_app_menus(self):
        html = self.get("/apps/")
        top = html.split('<header class="top ox-navbar">', 1)[1].split("</header>", 1)[0]
        self.assertIn("ox-apps-btn", top)
        self.assertIn('data-drawer="dr-notif"', top)   # الجرس
        self.assertIn("ox-avatar", top)                # الصورة
        self.assertNotIn("ox-menu-btn", top)           # لا قوائم
        self.assertNotIn("ox-brand", top)

    def test_other_pages_keep_their_menus(self):
        top = self.get("/subjects/").split('<header class="top ox-navbar">', 1)[1].split("</header>", 1)[0]
        self.assertIn("ox-menu", top)

    def test_apps_screen_shows_guidance_notice(self):
        from django.conf import settings
        html = self.get("/apps/")
        self.assertIn('class="ox-apps-notice"', html)
        self.assertIn(settings.APPS_NOTICE_TEXT, html)
        self.assertNotIn("ox-apps-notice", self.get("/subjects/").split("<body", 1)[1])
