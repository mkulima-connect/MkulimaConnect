from decimal import Decimal

from django.urls import reverse

from notifications.models import Notification
from orders.models import Order
from products.models import FavoriteSupplier, Product, SavedSearch
from tests import ModelTestMixin


class DashboardTests(ModelTestMixin):
    def setUp(self):
        super().setUp()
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

    def test_buyer_dashboard_lists_saved_suppliers(self):
        self.farmer.business_name = "Iringa Growers"
        self.farmer.save()
        FavoriteSupplier.objects.create(buyer=self.buyer, supplier=self.farmer)

        self.client.force_login(self.buyer)
        response = self.client.get(reverse("dashboards:buyer"))
        self.assertContains(response, "Saved suppliers")
        self.assertContains(response, "Iringa Growers")
        self.assertContains(response, reverse("products:supplier_detail", args=[self.farmer.id]))

    def test_farmer_dashboard_shows_supplier_performance(self):
        Order.objects.create(
            buyer=self.buyer,
            farmer=self.farmer,
            product=self.product,
            quantity=2,
            total_price=Decimal("2000.00"),
            external_id="dash-performance",
            status=Order.STATUS_COMPLETED,
            fulfilment_status=Order.FULFILMENT_DELIVERED,
        )

        self.client.force_login(self.farmer)
        response = self.client.get(reverse("dashboards:farmer"))
        self.assertContains(response, "Supplier performance")
        self.assertContains(response, "Fulfilment rate")
        self.assertContains(response, "100%")
        self.assertContains(response, reverse("products:supplier_detail", args=[self.farmer.id]))

    def test_farmer_dashboard_notification_preview_respects_region(self):
        Notification.objects.create(
            title="Dodoma alert",
            message="Regional update",
            region="Dodoma",
        )
        self.farmer.region = "Mbeya"
        self.farmer.save(update_fields=["region"])
        self.client.force_login(self.farmer)

        response = self.client.get(reverse("dashboards:farmer"))
        self.assertNotContains(response, "Dodoma alert")

        self.farmer.region = "Dodoma"
        self.farmer.save(update_fields=["region"])
        response = self.client.get(reverse("dashboards:farmer"))
        self.assertContains(response, "Dodoma alert")

    def test_farmer_dashboard_shows_regional_price_check(self):
        self.farmer.region = "Arusha"
        self.farmer.save(update_fields=["region"])
        peer = self.create_user("price_peer", role="farmer")
        peer.region = "Arusha"
        peer.save(update_fields=["region"])
        Product.objects.create(
            farmer=peer,
            name="Maize",
            description="Peer maize",
            price=Decimal("1200.00"),
            location="Arusha",
            quantity=10,
        )

        self.client.force_login(self.farmer)
        response = self.client.get(reverse("dashboards:farmer"))
        self.assertContains(response, "Regional price check")
        self.assertContains(response, "Below market")
        self.assertContains(response, reverse("products:market_prices"))

    def test_buyer_dashboard_lists_saved_searches(self):
        saved = SavedSearch.objects.create(buyer=self.buyer, query="Maize", location="Arusha")

        self.client.force_login(self.buyer)
        response = self.client.get(reverse("dashboards:buyer"))
        self.assertContains(response, "Saved searches")
        self.assertContains(response, "Maize · Arusha")
        self.assertContains(response, reverse("products:delete_search", args=[saved.id]))

    def test_buyer_dashboard_shows_order_status_digest(self):
        Order.objects.create(
            buyer=self.buyer,
            farmer=self.farmer,
            product=self.product,
            quantity=1,
            total_price=Decimal("1000.00"),
            external_id="dash-digest-pending",
        )
        Order.objects.create(
            buyer=self.buyer,
            farmer=self.farmer,
            product=self.product,
            quantity=1,
            total_price=Decimal("1000.00"),
            external_id="dash-digest-shipped",
            status=Order.STATUS_PAID,
            fulfilment_status=Order.FULFILMENT_SHIPPED,
        )

        self.client.force_login(self.buyer)
        response = self.client.get(reverse("dashboards:buyer"))
        self.assertContains(response, "Order status digest")
        self.assertContains(response, reverse("orders:order_digest"))
        self.assertContains(response, f"{reverse('orders:order_digest')}#shipped")
        self.assertEqual(response.context["digest"]["open_count"], 2)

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

    def test_admin_tab_is_only_visible_to_superusers(self):
        staff_only = self.create_user("staff_no_super", role="buyer")
        staff_only.is_staff = True
        staff_only.save()

        self.client.force_login(self.farmer)
        response = self.client.get(reverse("dashboards:farmer"))
        self.assertNotContains(response, reverse("dashboards:admin"))

        self.client.force_login(self.buyer)
        response = self.client.get(reverse("dashboards:buyer"))
        self.assertNotContains(response, reverse("dashboards:admin"))

        self.client.force_login(staff_only)
        response = self.client.get(reverse("dashboards:buyer"))
        self.assertNotContains(response, reverse("dashboards:admin"))

        self.client.force_login(self.staff)
        response = self.client.get(reverse("dashboards:admin"))
        self.assertContains(response, reverse("dashboards:admin"))

    def test_staff_without_superuser_cannot_access_admin_pages(self):
        staff_only = self.create_user("staff_no_super_pages", role="buyer")
        staff_only.is_staff = True
        staff_only.save()
        self.client.force_login(staff_only)

        for name in [
            "dashboards:admin",
            "dashboards:reports",
            "dashboards:order_report_csv",
        ]:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 403)

    def test_staff_without_superuser_sees_role_dashboard_home(self):
        staff_only = self.create_user("staff_no_super_home", role="buyer")
        staff_only.is_staff = True
        staff_only.save()
        self.client.force_login(staff_only)
        self.assertRedirects(
            self.client.get(reverse("dashboards:home")),
            reverse("dashboards:buyer"),
        )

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

    def _order(self, external_id, status=Order.STATUS_PENDING, total="1000.00", fulfilment=None):
        return Order.objects.create(
            buyer=self.buyer,
            farmer=self.farmer,
            product=self.product,
            quantity=1,
            total_price=total,
            external_id=external_id,
            status=status,
            fulfilment_status=fulfilment or Order.FULFILMENT_PENDING,
        )

    def test_reports_require_staff(self):
        self.assertIn("/accounts/login/", self.client.get(reverse("dashboards:reports")).url)
        self.assertIn("/accounts/login/", self.client.get(reverse("dashboards:order_report_csv")).url)

        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(reverse("dashboards:reports")).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboards:order_report_csv")).status_code, 403)

    def test_reports_show_sales_metrics(self):
        self._order("ORD-REPORT-1", status=Order.STATUS_PAID, total="2000.00")
        self.client.force_login(self.staff)

        response = self.client.get(reverse("dashboards:reports"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Paid sales")
        self.assertContains(response, "2000.00 TZS")
        self.assertContains(response, "Top suppliers")
        self.assertContains(response, "Maize")

    def test_order_csv_export(self):
        self._order("ORD-CSV-1", status=Order.STATUS_PAID, total="2000.00")
        self.client.force_login(self.staff)

        response = self.client.get(reverse("dashboards:order_report_csv"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Type"].startswith("text/csv"))
        self.assertIn("attachment;", response["Content-Disposition"])

        body = response.content.decode()
        self.assertIn("Order ID", body)
        self.assertIn("ORD-CSV-1", body)
        self.assertIn("Maize", body)
        self.assertIn("2000.00", body)

    def test_order_csv_status_filter(self):
        self._order("ORD-PAID-1", status=Order.STATUS_PAID)
        self._order("ORD-PENDING-1", status=Order.STATUS_PENDING)
        self.client.force_login(self.staff)

        body = self.client.get(reverse("dashboards:order_report_csv") + "?status=paid").content.decode()
        self.assertIn("ORD-PAID-1", body)
        self.assertNotIn("ORD-PENDING-1", body)

    def test_admin_dashboard_links_to_reports(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("dashboards:admin"))
        self.assertContains(response, reverse("dashboards:reports"))

    def test_farmer_fulfilment_queue_lists_paid_undelivered_orders(self):
        awaiting = self._order("ORD-QUEUE-1", status=Order.STATUS_PAID, fulfilment=Order.FULFILMENT_PENDING)
        packed = self._order("ORD-QUEUE-2", status=Order.STATUS_PAID, fulfilment=Order.FULFILMENT_PACKED)
        self._order("ORD-QUEUE-3", status=Order.STATUS_COMPLETED, fulfilment=Order.FULFILMENT_DELIVERED)
        self._order("ORD-QUEUE-4", status=Order.STATUS_PENDING)

        self.client.force_login(self.farmer)
        response = self.client.get(reverse("dashboards:farmer"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Fulfilment queue")
        self.assertContains(response, f"#{awaiting.id}")
        self.assertContains(response, f"#{packed.id}")
        self.assertContains(response, "Awaiting dispatch")
        self.assertContains(response, "Mark as Packed")
        self.assertContains(response, "Mark as Shipped")

    def test_farmer_dashboard_awaiting_dispatch_count(self):
        self._order("ORD-COUNT-1", status=Order.STATUS_PAID)
        self._order("ORD-COUNT-2", status=Order.STATUS_PAID, fulfilment=Order.FULFILMENT_SHIPPED)
        self._order("ORD-COUNT-3", status=Order.STATUS_COMPLETED, fulfilment=Order.FULFILMENT_DELIVERED)

        self.client.force_login(self.farmer)
        response = self.client.get(reverse("dashboards:farmer"))
        self.assertEqual(response.context["stats"]["awaiting_dispatch"], 2)
        self.assertContains(response, "Recently delivered")

    def test_farmer_dashboard_stage_button_advances_fulfilment(self):
        order = self._order("ORD-STAGE-1", status=Order.STATUS_PAID)
        self.client.force_login(self.farmer)

        response = self.client.post(
            reverse("orders:update_fulfilment", args=[order.id]),
            {"fulfilment_status": Order.FULFILMENT_PACKED},
        )
        self.assertEqual(response.status_code, 302)
        order.refresh_from_db()
        self.assertEqual(order.fulfilment_status, Order.FULFILMENT_PACKED)
