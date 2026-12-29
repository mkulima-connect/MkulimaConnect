from datetime import timedelta
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone

from notifications.models import Notification
from orders import services
from orders.models import Order
from products.models import Product, Review
from tests import ModelTestMixin


class OrderTests(ModelTestMixin):
    def setUp(self):
        super().setUp()
        self.farmer = self.create_user("farmer2", role="farmer")
        self.buyer = self.create_user("buyer2", role="buyer")
        self.product = Product.objects.create(
            farmer=self.farmer, name="Rice", description="Good", price=Decimal("1500.00"), location="Mbeya", quantity=5
        )

    def test_buyer_can_place_order(self):
        self.client.force_login(self.buyer)
        res = self.client.post(reverse("orders:place_order", args=[self.product.id]), {"quantity": 2})
        self.assertEqual(res.status_code, 302)
        order = Order.objects.get(buyer=self.buyer)
        self.assertEqual(order.quantity, 2)
        self.assertEqual(order.total_price, Decimal("3000.00"))

    def test_order_placement_reserves_stock(self):
        self.client.force_login(self.buyer)
        self.client.post(reverse("orders:place_order", args=[self.product.id]), {"quantity": 2})
        self.product.refresh_from_db()
        order = Order.objects.get(buyer=self.buyer)
        self.assertTrue(order.stock_reserved)
        self.assertEqual(self.product.quantity, 3)

    def test_buyer_can_reorder_previous_order(self):
        self.client.force_login(self.buyer)
        self.client.post(reverse("orders:place_order", args=[self.product.id]), {"quantity": 2})
        original = Order.objects.get(buyer=self.buyer)

        response = self.client.post(reverse("orders:reorder", args=[original.id]))
        self.assertEqual(response.status_code, 302)

        new_order = Order.objects.exclude(pk=original.pk).get(buyer=self.buyer)
        self.assertNotEqual(new_order.external_id, original.external_id)
        self.assertEqual(new_order.quantity, original.quantity)
        self.assertEqual(new_order.total_price, original.total_price)
        self.assertEqual(new_order.status, Order.STATUS_PENDING)
        self.assertTrue(new_order.stock_reserved)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 1)
        self.assertTrue(
            Notification.objects.filter(recipient=self.farmer, title="New order received").exists()
        )

    def test_reorder_respects_current_stock(self):
        self.client.force_login(self.buyer)
        self.client.post(reverse("orders:place_order", args=[self.product.id]), {"quantity": 3})
        original = Order.objects.get(buyer=self.buyer)

        response = self.client.post(reverse("orders:reorder", args=[original.id]), follow=True)
        self.assertEqual(Order.objects.count(), 1)
        self.assertContains(response, "Requested quantity exceeds available stock.")

    def test_reorder_hidden_when_offer_unavailable(self):
        self.client.force_login(self.buyer)
        self.client.post(reverse("orders:place_order", args=[self.product.id]), {"quantity": 5})
        original = Order.objects.get(buyer=self.buyer)
        self.product.refresh_from_db()
        self.assertTrue(self.product.sold)

        response = self.client.get(reverse("orders:order_detail", args=[original.id]))
        self.assertContains(response, "This offer is no longer available to order.")
        self.assertNotContains(response, f'action="{reverse("orders:reorder", args=[original.id])}"')

    def test_non_buyer_cannot_reorder_order(self):
        self.client.force_login(self.buyer)
        self.client.post(reverse("orders:place_order", args=[self.product.id]), {"quantity": 2})
        original = Order.objects.get(buyer=self.buyer)

        self.client.force_login(self.farmer)
        response = self.client.post(reverse("orders:reorder", args=[original.id]))
        self.assertEqual(response.status_code, 404)
        self.assertEqual(Order.objects.count(), 1)

    def test_cancelling_order_restores_stock(self):
        self.client.force_login(self.buyer)
        self.client.post(reverse("orders:place_order", args=[self.product.id]), {"quantity": 2})
        order = Order.objects.get(buyer=self.buyer)
        self.client.post(reverse("orders:cancel_order", args=[order.id]))
        order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_CANCELLED)
        self.assertFalse(order.stock_reserved)
        self.assertEqual(self.product.quantity, 5)
        self.assertFalse(self.product.sold)

    def test_cancelling_sold_out_order_reopens_offer(self):
        self.client.force_login(self.buyer)
        self.client.post(reverse("orders:place_order", args=[self.product.id]), {"quantity": 5})
        self.product.refresh_from_db()
        self.assertTrue(self.product.sold)
        order = Order.objects.get(buyer=self.buyer)
        self.client.post(reverse("orders:cancel_order", args=[order.id]))
        self.product.refresh_from_db()
        self.assertFalse(self.product.sold)
        self.assertEqual(self.product.quantity, 5)

    def test_order_total_limit_is_enforced(self):
        expensive = Product.objects.create(
            farmer=self.farmer,
            name="Premium seed",
            description="Very expensive",
            price=Decimal("90000000.00"),
            location="Arusha",
            quantity=5,
        )
        self.client.force_login(self.buyer)
        res = self.client.post(
            reverse("orders:place_order", args=[expensive.id]),
            {"quantity": 2},
            follow=True,
        )
        self.assertEqual(Order.objects.filter(product=expensive).count(), 0)
        expensive.refresh_from_db()
        self.assertEqual(expensive.quantity, 5)
        self.assertContains(res, "Order total exceeds the maximum allowed value.")

    def test_cannot_order_own_product(self):
        self.client.force_login(self.farmer)
        self.client.post(reverse("orders:place_order", args=[self.product.id]), {"quantity": 1}, follow=True)
        self.assertEqual(Order.objects.count(), 0)

    def test_cannot_order_more_than_stock(self):
        self.client.force_login(self.buyer)
        res = self.client.post(reverse("orders:place_order", args=[self.product.id]), {"quantity": 99}, follow=True)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(res.status_code, 200)

    def test_order_must_meet_minimum_quantity(self):
        self.product.unit = Product.UNIT_BAG
        self.product.min_order_quantity = 3
        self.product.save()
        self.client.force_login(self.buyer)

        res = self.client.post(
            reverse("orders:place_order", args=[self.product.id]),
            {"quantity": 2},
            follow=True,
        )
        self.assertEqual(Order.objects.count(), 0)
        self.assertContains(res, "Minimum order quantity for this offer is 3")

        res = self.client.post(
            reverse("orders:place_order", args=[self.product.id]),
            {"quantity": 3},
        )
        self.assertEqual(res.status_code, 302)
        order = Order.objects.get(buyer=self.buyer)
        self.assertEqual(order.quantity, 3)
        self.assertEqual(order.total_price, Decimal("4500.00"))

    def test_cannot_order_expired_offer(self):
        self.product.available_until = timezone.localdate() - timedelta(days=1)
        self.product.save()
        self.client.force_login(self.buyer)
        response = self.client.post(
            reverse("orders:place_order", args=[self.product.id]),
            {"quantity": 1},
            follow=True,
        )
        self.assertEqual(Order.objects.count(), 0)
        self.assertContains(response, "This offer is not currently available.")

    def test_wholesale_details_render_on_product_page(self):
        self.product.unit = Product.UNIT_CRATE
        self.product.min_order_quantity = 4
        self.product.packaging = "20 kg crates"
        self.product.delivery_terms = "Delivery included within Mbeya"
        self.product.save()
        self.client.force_login(self.buyer)

        response = self.client.get(reverse("products:product_detail", args=[self.product.id]))
        self.assertContains(response, "20 kg crates")
        self.assertContains(response, "Delivery included within Mbeya")
        self.assertContains(response, 'min="4"')
        self.assertContains(response, 'value="4"')

    def test_order_detail_permissions(self):
        order = Order.objects.create(buyer=self.buyer, farmer=self.farmer, product=self.product, quantity=1, total_price=Decimal("1500.00"), external_id="ORD-1")
        other = self.create_user("other", role="buyer")
        self.client.force_login(other)
        res = self.client.get(reverse("orders:order_detail", args=[order.id]))
        self.assertEqual(res.status_code, 302)

    def _place(self, quantity=2):
        self.client.force_login(self.buyer)
        self.client.post(reverse("orders:place_order", args=[self.product.id]), {"quantity": quantity})
        return Order.objects.get(buyer=self.buyer)

    def test_placing_order_notifies_farmer(self):
        order = self._place()
        note = Notification.objects.get(recipient=self.farmer, title="New order received")
        self.assertIn("Rice", note.message)
        self.assertIn(str(order.id), note.message)

    def test_farmer_can_decline_pending_order(self):
        order = self._place()
        self.client.force_login(self.farmer)
        res = self.client.post(reverse("orders:decline_order", args=[order.id]))
        self.assertEqual(res.status_code, 302)

        order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_CANCELLED)
        self.assertFalse(order.stock_reserved)
        self.assertEqual(self.product.quantity, 5)
        self.assertTrue(
            Notification.objects.filter(recipient=self.buyer, title="Order declined").exists()
        )

    def test_farmer_cannot_decline_paid_order(self):
        order = self._place()
        services.mark_order_paid(order)
        self.client.force_login(self.farmer)
        self.client.post(reverse("orders:decline_order", args=[order.id]), follow=True)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_PAID)

    def test_farmer_cannot_decline_another_farmers_order(self):
        order = self._place()
        other_farmer = self.create_user("other_farmer", role="farmer")
        self.client.force_login(other_farmer)
        res = self.client.post(reverse("orders:decline_order", args=[order.id]))
        self.assertEqual(res.status_code, 404)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_PENDING)

    def test_farmer_can_complete_paid_order(self):
        order = self._place()
        services.mark_order_paid(order)
        self.client.force_login(self.farmer)
        res = self.client.post(reverse("orders:complete_order", args=[order.id]))
        self.assertEqual(res.status_code, 302)

        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_COMPLETED)
        self.assertEqual(order.fulfilment_status, Order.FULFILMENT_DELIVERED)
        self.assertTrue(
            Notification.objects.filter(recipient=self.buyer, title="Order completed").exists()
        )

    def test_farmer_cannot_complete_pending_order(self):
        order = self._place()
        self.client.force_login(self.farmer)
        self.client.post(reverse("orders:complete_order", args=[order.id]), follow=True)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_PENDING)

    def test_payment_notifies_buyer_and_farmer(self):
        order = self._place()
        services.mark_order_paid(order)
        self.assertTrue(
            Notification.objects.filter(recipient=self.buyer, title="Payment received").exists()
        )
        self.assertTrue(
            Notification.objects.filter(recipient=self.farmer, title="Order paid").exists()
        )

    def test_completed_order_is_not_regressed_by_payment_sync(self):
        order = self._place()
        services.mark_order_paid(order)
        services.complete_order(order)
        services.mark_order_paid(order)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_COMPLETED)

    def test_supplier_can_advance_fulfilment_stages(self):
        order = self._place()
        services.mark_order_paid(order)
        self.client.force_login(self.farmer)

        stages = [
            (Order.FULFILMENT_PACKED, "Order packed"),
            (Order.FULFILMENT_SHIPPED, "Order shipped"),
            (Order.FULFILMENT_DELIVERED, "Order delivered"),
        ]
        for stage, title in stages:
            with self.subTest(stage=stage):
                res = self.client.post(
                    reverse("orders:update_fulfilment", args=[order.id]),
                    {"fulfilment_status": stage},
                )
                self.assertEqual(res.status_code, 302)
                order.refresh_from_db()
                self.assertEqual(order.fulfilment_status, stage)
                self.assertIsNotNone(order.fulfilment_updated_at)
                self.assertTrue(
                    Notification.objects.filter(recipient=self.buyer, title=title).exists()
                )

    def test_fulfilment_cannot_move_backwards(self):
        order = self._place()
        services.mark_order_paid(order)
        services.advance_fulfilment(order, Order.FULFILMENT_PACKED)
        self.client.force_login(self.farmer)

        self.client.post(
            reverse("orders:update_fulfilment", args=[order.id]),
            {"fulfilment_status": Order.FULFILMENT_PENDING},
            follow=True,
        )
        order.refresh_from_db()
        self.assertEqual(order.fulfilment_status, Order.FULFILMENT_PACKED)

    def test_unpaid_order_cannot_be_fulfilled(self):
        order = self._place()
        self.client.force_login(self.farmer)

        self.client.post(
            reverse("orders:update_fulfilment", args=[order.id]),
            {"fulfilment_status": Order.FULFILMENT_PACKED},
            follow=True,
        )
        order.refresh_from_db()
        self.assertEqual(order.fulfilment_status, Order.FULFILMENT_PENDING)

    def test_buyer_cannot_update_fulfilment(self):
        order = self._place()
        services.mark_order_paid(order)
        self.client.force_login(self.buyer)

        res = self.client.post(
            reverse("orders:update_fulfilment", args=[order.id]),
            {"fulfilment_status": Order.FULFILMENT_PACKED},
        )
        self.assertEqual(res.status_code, 404)
        order.refresh_from_db()
        self.assertEqual(order.fulfilment_status, Order.FULFILMENT_PENDING)

    def test_order_detail_shows_fulfilment_tracker(self):
        order = self._place()
        self.client.force_login(self.buyer)
        res = self.client.get(reverse("orders:order_detail", args=[order.id]))
        self.assertContains(res, "Awaiting dispatch")
        self.assertContains(res, "Packed")
        self.assertContains(res, "Delivered")
        self.assertContains(res, "fulfilment-steps")

    def _digest_order(self, ident, status, fulfilment=Order.FULFILMENT_PENDING):
        return Order.objects.create(
            buyer=self.buyer,
            farmer=self.farmer,
            product=self.product,
            quantity=1,
            total_price=Decimal("1500.00"),
            external_id=ident,
            status=status,
            fulfilment_status=fulfilment,
        )

    def test_buyer_digest_groups_orders_by_stage(self):
        awaiting = self._digest_order("digest-pending", Order.STATUS_PENDING)
        dispatch = self._digest_order("digest-dispatch", Order.STATUS_PAID)
        packed = self._digest_order("digest-packed", Order.STATUS_PAID, Order.FULFILMENT_PACKED)
        shipped = self._digest_order("digest-shipped", Order.STATUS_PAID, Order.FULFILMENT_SHIPPED)
        delivered = self._digest_order("digest-delivered", Order.STATUS_PAID, Order.FULFILMENT_DELIVERED)
        self._digest_order("digest-completed", Order.STATUS_COMPLETED, Order.FULFILMENT_DELIVERED)
        self._digest_order("digest-cancelled", Order.STATUS_CANCELLED)

        self.client.force_login(self.buyer)
        response = self.client.get(reverse("orders:order_digest"))
        self.assertEqual(response.status_code, 200)

        digest = response.context["digest"]
        stages = {stage["key"]: stage for stage in digest["stages"]}
        self.assertEqual(stages["awaiting_payment"]["count"], 1)
        self.assertEqual(stages["awaiting_dispatch"]["count"], 1)
        self.assertEqual(stages["packed"]["count"], 1)
        self.assertEqual(stages["shipped"]["count"], 1)
        self.assertEqual(stages["delivered"]["count"], 1)
        self.assertEqual(digest["open_count"], 5)
        self.assertEqual(digest["completed_count"], 1)
        self.assertEqual(digest["cancelled_count"], 1)
        for order in [awaiting, dispatch, packed, shipped, delivered]:
            self.assertContains(response, f"#{order.id}")

    def test_digest_flags_overdue_orders(self):
        order = self._digest_order("digest-overdue", Order.STATUS_PENDING)
        Order.objects.filter(pk=order.pk).update(created_at=timezone.now() - timedelta(days=2))

        self.client.force_login(self.buyer)
        response = self.client.get(reverse("orders:order_digest"))
        digest = response.context["digest"]
        self.assertEqual(digest["stale_count"], 1)
        self.assertEqual(digest["stages"][0]["stale_count"], 1)
        self.assertContains(response, "Overdue")

    def test_digest_prompts_reviews_for_delivered_orders(self):
        order = self._digest_order("digest-review", Order.STATUS_PAID, Order.FULFILMENT_DELIVERED)

        self.client.force_login(self.buyer)
        response = self.client.get(reverse("orders:order_digest"))
        self.assertEqual(response.context["digest"]["pending_reviews"], 1)
        self.assertContains(response, "Leave a review")

        Review.objects.create(product=self.product, user=self.buyer, rating=5, comment="Great produce")
        response = self.client.get(reverse("orders:order_digest"))
        self.assertEqual(response.context["digest"]["pending_reviews"], 0)
        self.assertNotContains(response, "Leave a review")

    def test_digest_is_buyer_only(self):
        self.client.force_login(self.farmer)
        self.assertEqual(self.client.get(reverse("orders:order_digest")).status_code, 403)

        self.client.logout()
        response = self.client.get(reverse("orders:order_digest"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response.url)
