from decimal import Decimal

from django.test import TestCase, override_settings
from django.urls import reverse

from products.models import Product
from tests import ModelTestMixin


@override_settings(LANGUAGE_CODE="en")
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


class RoleFeatureSeparationTests(ModelTestMixin):
    def setUp(self):
        super().setUp()
        self.farmer = self.create_user("farmer_role", role="farmer")
        self.buyer = self.create_user("buyer_role", role="buyer")
        self.product = Product.objects.create(
            farmer=self.farmer,
            name="Tomatoes",
            description="Fresh",
            price=Decimal("1000.00"),
            location="Arusha",
            quantity=50,
        )

    def test_farmer_cannot_access_buyer_only_features(self):
        self.client.force_login(self.farmer)
        buyer_only = [
            ("products:save_search", {}, "post"),
            ("products:toggle_favorite", {"pk": self.farmer.pk}, "post"),
            ("orders:place_order", {"pk": self.product.pk}, "post"),
            ("chat:start", {"product_id": self.product.pk}, "get"),
            ("orders:order_digest", {}, "get"),
        ]
        for name, kwargs, method in buyer_only:
            with self.subTest(name=name):
                url = reverse(name, kwargs=kwargs)
                response = self.client.post(url) if method == "post" else self.client.get(url)
                self.assertEqual(response.status_code, 403)

    def test_buyer_cannot_access_farmer_only_features(self):
        self.client.force_login(self.buyer)
        farmer_only = [
            ("products:product_create", {}, "get"),
            ("products:market_prices", {}, "get"),
        ]
        for name, kwargs, method in farmer_only:
            with self.subTest(name=name):
                url = reverse(name, kwargs=kwargs)
                response = self.client.post(url) if method == "post" else self.client.get(url)
                self.assertEqual(response.status_code, 403)

    def test_buyer_nav_hides_farmer_features(self):
        self.client.force_login(self.buyer)
        response = self.client.get(reverse("dashboards:buyer"))
        self.assertContains(response, "Marketplace")
        self.assertNotContains(response, "Post Product")
        self.assertNotContains(response, "Market Prices")

    def test_farmer_nav_hides_buyer_marketplace_feature(self):
        self.client.force_login(self.farmer)
        response = self.client.get(reverse("dashboards:farmer"))
        self.assertContains(response, "Post Product")
        self.assertContains(response, "Market Prices")
        self.assertNotContains(response, ">Marketplace<")

    def test_product_detail_hides_order_actions_for_farmer(self):
        self.client.force_login(self.farmer)
        other_farmer = self.create_user("farmer_other", role="farmer")
        other_product = Product.objects.create(
            farmer=other_farmer, name="Onions", description="Dry", price=Decimal("500.00"), location="Iringa", quantity=20
        )
        response = self.client.get(reverse("products:product_detail", args=[other_product.pk]))
        self.assertNotContains(response, reverse("orders:place_order", args=[other_product.pk]))
        self.assertNotContains(response, reverse("chat:start", args=[other_product.pk]))
        self.assertContains(response, "Only buyer accounts can place orders or negotiate for offers.")

    def test_product_detail_shows_order_actions_for_buyer(self):
        self.client.force_login(self.buyer)
        response = self.client.get(reverse("products:product_detail", args=[self.product.pk]))
        self.assertContains(response, reverse("orders:place_order", args=[self.product.pk]))
        self.assertContains(response, reverse("chat:start", args=[self.product.pk]))

    def test_orders_page_shows_only_role_relevant_section(self):
        self.client.force_login(self.buyer)
        response = self.client.get(reverse("orders:order_list"))
        self.assertContains(response, "Purchases")
        self.assertNotContains(response, "<h2>Sales</h2>")

        self.client.force_login(self.farmer)
        response = self.client.get(reverse("orders:order_list"))
        self.assertContains(response, "Sales")
        self.assertNotContains(response, "<h2>Purchases</h2>")
