from django.test import SimpleTestCase


class ApiHealthTests(SimpleTestCase):
    def test_health_endpoint(self):
        response = self.client.get("/api/v1/health/")
        self.assertEqual(response.status_code, 200)
        self.assertJSONEqual(
            response.content,
            {"success": True, "service": "api", "read_only": True},
        )
