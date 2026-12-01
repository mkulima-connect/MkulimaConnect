from django.test import SimpleTestCase
from django.urls import reverse


class LandingTests(SimpleTestCase):
    def test_root_is_signup_landing(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sign Up")
        self.assertNotContains(response, "No products yet.")
        self.assertNotContains(response, ">Products<")

    def test_landing_url_name(self):
        self.assertEqual(reverse("landing"), "/")

    def test_logo_is_not_clickable(self):
        response = self.client.get("/")
        self.assertContains(response, '<span class="brand"')
        self.assertNotContains(response, '<a class="brand"')
