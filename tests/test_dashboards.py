from django.urls import reverse

from products.models import Product
from tests import ModelTestMixin


class DashboardTests(ModelTestMixin):
    def setUp(self):
        self.farmer = self.create_user("farmer1", role="farmer")
        self.buyer = self.create_user("buyer1", role="buyer")
        self.staff = self.create_user("staff1", role="buyer")
        self.staff.is_staff = True
        self.staff.is_superuser = True
        self.staff.save()
        self.product = Product.objects.create(
            farmer=self.farmer,
            name="Maize",
            description="Fresh maize",
            price="1000.00",
            location="Dodoma",
            quantity=10,
        )

    def test_dashboard_requires_login(self):
        for name in ["dashboards:home", "dashboards:farmer", "dashboards:buyer", "dashboards:admin"]:
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 302)
                self.assertIn("/accounts/login/", response.url)

    def test_dashboard_home_redirects_by_role(self):
        self.client.force_login(self.farmer)
        self.assertRedirects(self.client.get(reverse("dashboards:home")), reverse("dashboards:farmer"))

        self.client.force_login(self.buyer)
        self.assertRedirects(self.client.get(reverse("dashboards:home")), reverse("dashboards:buyer"))

        self.client.force_login(self.staff)
        self.assertRedirects(self.client.get(reverse("dashboards:home")), reverse("dashboards:admin"))

    def test_farmer_dashboard_shows_offers(self):
        self.client.force_login(self.farmer)
        response = self.client.get(reverse("dashboards:farmer"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "My offers")
        self.assertContains(response, "Maize")

    def test_buyer_dashboard_shows_farm_offers(self):
        self.client.force_login(self.buyer)
        response = self.client.get(reverse("dashboards:buyer"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Farm offers")
        self.assertContains(response, "Maize")

    def test_role_dashboards_enforce_roles(self):
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(reverse("dashboards:farmer")).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboards:admin")).status_code, 403)

        self.client.force_login(self.farmer)
        self.assertEqual(self.client.get(reverse("dashboards:buyer")).status_code, 403)

    def test_staff_dashboard_shows_admin_tools(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("dashboards:admin"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pending verifications")
        self.assertContains(response, "Manage users")

    def test_profile_displays_business_details(self):
        self.farmer.business_name = "Dodoma Growers Cooperative"
        self.farmer.business_type = "cooperative"
        self.farmer.region = "Dodoma"
        self.farmer.contact_person = "Asha Mkulima"
        self.farmer.is_verified = True
        self.farmer.save()
        self.client.force_login(self.farmer)

        response = self.client.get(reverse("accounts:profile"))
        self.assertContains(response, "Dodoma Growers Cooperative")
        self.assertContains(response, "Cooperative")
        self.assertContains(response, "Verified")

    def test_profile_update_saves_business_fields(self):
        self.client.force_login(self.farmer)
        response = self.client.post(
            reverse("accounts:profile_update"),
            {
                "username": self.farmer.username,
                "business_name": "Dodoma Growers Cooperative",
                "business_type": "cooperative",
                "region": "Dodoma",
                "contact_person": "Asha Mkulima",
                "registration_number": "REG-123",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.farmer.refresh_from_db()
        self.assertEqual(self.farmer.business_name, "Dodoma Growers Cooperative")
        self.assertEqual(self.farmer.business_type, "cooperative")

    def test_navigation_is_role_aware(self):
        self.client.force_login(self.farmer)
        farmer_page = self.client.get(reverse("products:product_list"))
        self.assertContains(farmer_page, "Post Product")
        self.assertNotContains(farmer_page, 'href="/products/">Marketplace</a>')

        self.client.force_login(self.buyer)
        buyer_page = self.client.get(reverse("products:product_list"))
        self.assertContains(buyer_page, "Marketplace")
        self.assertNotContains(buyer_page, "Post Product")

        self.client.force_login(self.staff)
        staff_page = self.client.get(reverse("products:product_list"))
        self.assertContains(staff_page, "Admin")

    def test_authenticated_landing_has_dashboard_link_only(self):
        self.client.force_login(self.buyer)
        response = self.client.get("/")
        self.assertContains(response, "Dashboard")
        for label in ["Orders", "Payments", "Subscription", "Post Product", "Profile"]:
            with self.subTest(label=label):
                self.assertNotContains(response, label)

    def test_farmer_dashboard_swahili_render(self):
        self.client.force_login(self.farmer)
        self.client.post("/i18n/setlang/", {"language": "sw", "next": reverse("dashboards:farmer")})
        response = self.client.get(reverse("dashboards:farmer"))
        self.assertContains(response, "Dashibodi ya mkulima")
