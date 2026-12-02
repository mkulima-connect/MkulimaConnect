from django.test import TestCase
from django.urls import reverse


class ProtectedTabAccessTests(TestCase):
    protected_urls = [
        "orders:order_list",
        "payments:payment_list",
        "subscriptions:subscribe",
        "accounts:profile",
        "products:product_create",
        "dashboards:home",
        "dashboards:farmer",
        "dashboards:buyer",
        "dashboards:admin",
    ]

    def test_anonymous_user_is_redirected_to_login(self):
        for url_name in self.protected_urls:
            with self.subTest(url_name=url_name):
                response = self.client.get(reverse(url_name))
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.url.startswith("/accounts/login/"))

    def test_public_landing_hides_protected_tabs(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sign Up")
        for label in ["Orders", "Payments", "Subscription", "Profile", "Post Product", "Login"]:
            with self.subTest(label=label):
                self.assertNotContains(response, label)
