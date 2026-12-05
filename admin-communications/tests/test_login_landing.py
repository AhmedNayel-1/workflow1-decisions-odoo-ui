from django.test import Client, TestCase

from accounts.models import User


class LoginLanding(TestCase):
    @classmethod
    def setUpTestData(cls):
        User.objects.create_user(username="u1", password="pw")

    def login(self, qs=""):
        return Client(HTTP_HOST="localhost").post("/accounts/login/" + qs, {"username": "u1", "password": "pw"})

    def test_lands_on_app_chooser(self):
        r = self.login()
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "/apps/")

    def test_root_next_goes_to_app_chooser(self):
        self.assertEqual(self.login("?next=/")["Location"], "/apps/")

    def test_deep_link_is_kept(self):
        self.assertEqual(self.login("?next=/archive/all_orders")["Location"], "/archive/all_orders")

    def test_external_next_is_ignored(self):
        self.assertEqual(self.login("?next=https://evil.example/x")["Location"], "/apps/")
