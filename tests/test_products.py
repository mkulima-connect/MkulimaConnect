from datetime import timedelta
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone

from notifications.models import Notification
from orders.models import Order
from products.models import FavoriteSupplier, Product, Review, SavedSearch
from products.services import (
    matching_saved_searches,
    notify_new_product_matches,
    regional_market_prices,
    supplier_scorecard,
)
from tests import ModelTestMixin


class ProductTests(ModelTestMixin):
    def setUp(self):
        super().setUp()
        self.farmer = self.create_user("farmer1", role="farmer")
        self.buyer = self.create_user("buyer1", role="buyer")
        self.product = Product.objects.create(
            farmer=self.farmer, name="Maize", description="Fresh", price=Decimal("1000.00"), location="Arusha", quantity=10
        )

    def test_product_list_and_detail(self):
        self.assertEqual(self.client.get(reverse("products:product_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("products:product_detail", args=[self.product.id])).status_code, 200)

    def test_farmer_can_create_product(self):
        self.client.force_login(self.farmer)
        res = self.client.post(reverse("products:product_create"), {
            "name": "Beans", "description": "Dry", "price": "2000", "location": "Moshi", "category": "grain", "quantity": 5
        })
        self.assertEqual(res.status_code, 302)
        self.assertTrue(Product.objects.filter(name="Beans").exists())

    def test_buyer_cannot_create_product(self):
        self.client.force_login(self.buyer)
        res = self.client.get(reverse("products:product_create"))
        self.assertEqual(res.status_code, 403)

    def test_farmer_can_create_wholesale_offer(self):
        self.client.force_login(self.farmer)
        res = self.client.post(reverse("products:product_create"), {
            "name": "Sesame",
            "description": "Clean white sesame",
            "price": "3200",
            "location": "Singida",
            "category": "oilseed",
            "quantity": 40,
            "unit": "bag",
            "min_order_quantity": 5,
            "grade": "A",
            "packaging": "50 kg bags",
            "delivery_terms": "Delivery included within Singida",
            "payment_terms": "50% deposit on confirmation",
        })
        self.assertEqual(res.status_code, 302)
        offer = Product.objects.get(name="Sesame")
        self.assertEqual(offer.unit, Product.UNIT_BAG)
        self.assertEqual(offer.min_order_quantity, 5)
        self.assertEqual(offer.grade, Product.GRADE_A)
        self.assertEqual(offer.minimum_order_value, Decimal("16000.00"))

    def test_minimum_order_cannot_exceed_available_quantity(self):
        self.client.force_login(self.farmer)
        res = self.client.post(reverse("products:product_create"), {
            "name": "Millet",
            "description": "Dry millet",
            "price": "1800",
            "location": "Dodoma",
            "category": "grain",
            "quantity": 5,
            "unit": "bag",
            "min_order_quantity": 10,
        })
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Minimum order quantity cannot exceed the available quantity.")
        self.assertFalse(Product.objects.filter(name="Millet").exists())

    def test_product_list_filters_wholesale_offers(self):
        Product.objects.create(
            farmer=self.farmer,
            name="Beans",
            description="Dry beans",
            price=Decimal("2200.00"),
            location="Moshi",
            category="grain",
            quantity=30,
            unit=Product.UNIT_BAG,
            min_order_quantity=5,
        )
        response = self.client.get(reverse("products:product_list"), {"q": "maize"})
        self.assertContains(response, "Maize")
        self.assertNotContains(response, "Beans")

        response = self.client.get(reverse("products:product_list"), {"unit": "bag"})
        self.assertContains(response, "Beans")
        self.assertNotContains(response, "Maize")

    def test_product_list_hides_sold_and_out_of_stock_offers(self):
        Product.objects.create(
            farmer=self.farmer,
            name="Sold crop",
            description="Already sold",
            price=Decimal("1000.00"),
            location="Arusha",
            quantity=1,
            sold=True,
        )
        Product.objects.create(
            farmer=self.farmer,
            name="Empty stock",
            description="No stock",
            price=Decimal("1000.00"),
            location="Arusha",
            quantity=0,
        )
        Product.objects.create(
            farmer=self.farmer,
            name="Expired offer",
            description="Past its availability date",
            price=Decimal("1000.00"),
            location="Arusha",
            quantity=5,
            available_until=timezone.localdate() - timedelta(days=1),
        )
        response = self.client.get(reverse("products:product_list"))
        self.assertContains(response, "Maize")
        self.assertNotContains(response, "Sold crop")
        self.assertNotContains(response, "Empty stock")
        self.assertNotContains(response, "Expired offer")

    def test_supplier_profile_lists_active_offers(self):
        self.farmer.business_name = "Arusha Growers Cooperative"
        self.farmer.business_type = "cooperative"
        self.farmer.region = "Arusha"
        self.farmer.is_verified = True
        self.farmer.save()
        response = self.client.get(reverse("products:supplier_detail", args=[self.farmer.id]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Arusha Growers Cooperative")
        self.assertContains(response, "Verified supplier")
        self.assertContains(response, "Maize")

    def test_supplier_profile_handles_non_farmer_ids(self):
        response = self.client.get(reverse("products:supplier_detail", args=[self.buyer.id]))
        self.assertEqual(response.status_code, 404)

    def test_wholesale_marketplace_swahili_render(self):
        self.client.post("/i18n/setlang/", {"language": "sw", "next": reverse("products:product_list")})
        response = self.client.get(reverse("products:product_list"))
        self.assertContains(response, "Soko la jumla")
        self.assertContains(response, "Oda ya chini")
        self.assertContains(response, "Vipimo vyote")

    def _completed_order(self, status=Order.STATUS_COMPLETED, fulfilment=Order.FULFILMENT_DELIVERED):
        return Order.objects.create(
            buyer=self.buyer,
            farmer=self.farmer,
            product=self.product,
            quantity=1,
            total_price=Decimal("1000.00"),
            external_id=f"ORD-REVIEW-{status}-{fulfilment}",
            status=status,
            fulfilment_status=fulfilment,
        )

    def _review_post(self, rating="5", comment="Best"):
        return self.client.post(
            reverse("products:product_detail", args=[self.product.id]),
            {"rating": rating, "comment": comment},
        )

    def test_buyer_with_delivered_order_can_review(self):
        self._completed_order()
        self.client.force_login(self.buyer)

        response = self._review_post()
        self.assertEqual(response.status_code, 302)
        review = Review.objects.get(product=self.product, user=self.buyer)
        self.assertEqual(review.rating, 5)
        self.assertEqual(review.comment, "Best")

    def test_paid_and_delivered_order_can_review(self):
        self._completed_order(status=Order.STATUS_PAID, fulfilment=Order.FULFILMENT_DELIVERED)
        self.client.force_login(self.buyer)

        self.assertEqual(self._review_post().status_code, 302)
        self.assertTrue(Review.objects.filter(product=self.product, user=self.buyer).exists())

    def test_order_without_delivery_cannot_review(self):
        self._completed_order(status=Order.STATUS_PAID, fulfilment=Order.FULFILMENT_SHIPPED)
        self.client.force_login(self.buyer)

        response = self._review_post()
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Review.objects.filter(product=self.product, user=self.buyer).exists())

    def test_buyer_without_order_cannot_review(self):
        self.client.force_login(self.buyer)

        response = self._review_post()
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Review.objects.filter(product=self.product, user=self.buyer).exists())

    def test_farmer_cannot_review_offer(self):
        self._completed_order()
        self.client.force_login(self.farmer)

        self._review_post()
        self.assertFalse(Review.objects.filter(product=self.product, user=self.farmer).exists())

    def test_buyer_can_only_review_once(self):
        self._completed_order()
        self.client.force_login(self.buyer)

        self._review_post(rating="5", comment="Best")
        self._review_post(rating="1", comment="Very Poor")

        reviews = Review.objects.filter(product=self.product, user=self.buyer)
        self.assertEqual(reviews.count(), 1)
        self.assertEqual(reviews.first().rating, 5)

    def test_review_sets_product_rating_summary(self):
        self._completed_order()
        self.client.force_login(self.buyer)
        self._review_post()

        response = self.client.get(reverse("products:product_detail", args=[self.product.id]))
        self.assertContains(response, "★ 5.0")
        self.assertContains(response, "1")

        self.client.logout()
        response = self.client.get(reverse("products:product_list"))
        self.assertContains(response, "offer-rating")

    def test_supplier_profile_shows_reviews_and_rating(self):
        self._completed_order()
        self.client.force_login(self.buyer)
        self._review_post()

        self.client.logout()
        response = self.client.get(reverse("products:supplier_detail", args=[self.farmer.id]))
        self.assertContains(response, "Buyer reviews")
        self.assertContains(response, "★ 5.0")
        self.assertContains(response, "Best")

    def test_reviews_appear_in_admin(self):
        review = Review.objects.create(product=self.product, user=self.buyer, rating=4, comment="Good")
        self.assertEqual(str(review), "Maize - 4")

    def test_buyer_can_save_and_remove_supplier(self):
        self.client.force_login(self.buyer)

        response = self.client.post(reverse("products:toggle_favorite", args=[self.farmer.id]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            FavoriteSupplier.objects.filter(buyer=self.buyer, supplier=self.farmer).exists()
        )

        self.client.post(reverse("products:toggle_favorite", args=[self.farmer.id]))
        self.assertFalse(
            FavoriteSupplier.objects.filter(buyer=self.buyer, supplier=self.farmer).exists()
        )

    def test_supplier_detail_shows_save_state(self):
        self.client.force_login(self.buyer)
        response = self.client.get(reverse("products:supplier_detail", args=[self.farmer.id]))
        self.assertContains(response, "Save supplier")
        self.assertNotContains(response, "Remove from saved suppliers")

        self.client.post(reverse("products:toggle_favorite", args=[self.farmer.id]))
        response = self.client.get(reverse("products:supplier_detail", args=[self.farmer.id]))
        self.assertContains(response, "Remove from saved suppliers")

    def test_farmer_cannot_save_supplier(self):
        self.client.force_login(self.farmer)
        response = self.client.post(reverse("products:toggle_favorite", args=[self.farmer.id]))
        self.assertEqual(response.status_code, 403)
        self.assertFalse(FavoriteSupplier.objects.exists())

    def test_anonymous_cannot_save_supplier(self):
        response = self.client.post(reverse("products:toggle_favorite", args=[self.farmer.id]))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response.url)
        self.assertFalse(FavoriteSupplier.objects.exists())

    def test_cannot_save_non_supplier(self):
        self.client.force_login(self.buyer)
        response = self.client.post(reverse("products:toggle_favorite", args=[self.buyer.id]))
        self.assertEqual(response.status_code, 404)
        self.assertFalse(FavoriteSupplier.objects.exists())

    def test_favorite_unique_per_buyer_and_supplier(self):
        FavoriteSupplier.objects.create(buyer=self.buyer, supplier=self.farmer)
        self.client.force_login(self.buyer)
        self.client.post(reverse("products:toggle_favorite", args=[self.farmer.id]))
        self.assertFalse(FavoriteSupplier.objects.exists())

    def _score_order(self, buyer, status, reference, fulfilment=Order.FULFILMENT_PENDING, days_to_deliver=None):
        order = Order.objects.create(
            buyer=buyer,
            farmer=self.farmer,
            product=self.product,
            quantity=1,
            total_price=Decimal("1000.00"),
            external_id=reference,
            status=status,
            fulfilment_status=fulfilment,
        )
        created_at = timezone.now() - timedelta(days=10)
        update_fields = {"created_at": created_at}
        if days_to_deliver is not None:
            update_fields["fulfilment_updated_at"] = created_at + timedelta(days=days_to_deliver)
        Order.objects.filter(pk=order.pk).update(**update_fields)
        return order

    def test_supplier_scorecard_aggregates_performance(self):
        second_buyer = self.create_user("buyer2", role="buyer")
        self._score_order(
            self.buyer, Order.STATUS_COMPLETED, "score-1", Order.FULFILMENT_DELIVERED, 2
        )
        self._score_order(
            self.buyer, Order.STATUS_COMPLETED, "score-2", Order.FULFILMENT_DELIVERED, 4
        )
        self._score_order(second_buyer, Order.STATUS_CANCELLED, "score-3")
        self._score_order(second_buyer, Order.STATUS_PENDING, "score-4")
        Review.objects.create(product=self.product, user=self.buyer, rating=4, comment="Good")
        Review.objects.create(product=self.product, user=second_buyer, rating=5, comment="Great")

        card = supplier_scorecard(self.farmer)

        self.assertEqual(card["total_orders"], 4)
        self.assertEqual(card["completed_orders"], 2)
        self.assertEqual(card["cancelled_orders"], 1)
        self.assertEqual(card["delivered_orders"], 2)
        self.assertEqual(card["fulfilment_rate"], 67)
        self.assertTrue(card["has_fulfilment_rate"])
        self.assertEqual(card["review_count"], 2)
        self.assertEqual(float(card["average_rating"]), 4.5)
        self.assertEqual(card["repeat_buyers"], 1)
        self.assertEqual(card["repeat_buyer_rate"], 100)
        self.assertTrue(card["has_repeat_buyers"])
        self.assertEqual(card["average_delivery_days"], 3.0)
        self.assertTrue(card["has_delivery_data"])
        self.assertTrue(card["has_activity"])

    def test_supplier_scorecard_handles_new_supplier(self):
        card = supplier_scorecard(self.farmer)

        self.assertEqual(card["total_orders"], 0)
        self.assertIsNone(card["fulfilment_rate"])
        self.assertIsNone(card["average_rating"])
        self.assertIsNone(card["repeat_buyer_rate"])
        self.assertIsNone(card["average_delivery_days"])
        self.assertFalse(card["has_activity"])

    def test_supplier_profile_shows_performance_metrics(self):
        self._score_order(
            self.buyer, Order.STATUS_COMPLETED, "profile-1", Order.FULFILMENT_DELIVERED, 2
        )
        Review.objects.create(product=self.product, user=self.buyer, rating=5, comment="Excellent")

        response = self.client.get(reverse("products:supplier_detail", args=[self.farmer.id]))
        self.assertContains(response, "Supplier performance")
        self.assertContains(response, "Fulfilment rate")
        self.assertContains(response, "100%")
        self.assertContains(response, "2.0 days")
        self.assertContains(response, "★ 5.0")

    def test_supplier_profile_handles_empty_scorecard(self):
        response = self.client.get(reverse("products:supplier_detail", args=[self.farmer.id]))
        self.assertContains(response, "Performance data will appear after completed orders and buyer reviews.")

    def _regional_farmer(self, username, region):
        farmer = self.create_user(username, role="farmer")
        farmer.region = region
        farmer.save(update_fields=["region"])
        return farmer

    def _market_offer(self, farmer, name, price, unit=Product.UNIT_KG):
        return Product.objects.create(
            farmer=farmer,
            name=name,
            description=f"{name} offer",
            price=price,
            location="Market",
            quantity=10,
            unit=unit,
        )

    def test_regional_market_prices_compare_against_peers(self):
        self.farmer.region = "Arusha"
        self.farmer.save(update_fields=["region"])
        peer = self._regional_farmer("arusha_peer", "Arusha")
        self._market_offer(peer, "Maize", Decimal("1200.00"))
        self._market_offer(peer, "Maize", Decimal("1400.00"))
        other = self._regional_farmer("mbeya_peer", "Mbeya")
        self._market_offer(other, "Maize", Decimal("900.00"))

        data = regional_market_prices(self.farmer, region="Arusha")
        row = next(item for item in data["rows"] if item["name"] == "Maize")

        self.assertEqual(row["offer_count"], 2)
        self.assertEqual(round(float(row["average_price"]), 2), 1300.00)
        self.assertEqual(row["min_price"], Decimal("1200.00"))
        self.assertEqual(row["max_price"], Decimal("1400.00"))
        self.assertEqual(row["my_price"], Decimal("1000.00"))
        self.assertEqual(row["offer_count"], 2)
        self.assertEqual(row["position"], "below")
        self.assertAlmostEqual(row["difference_percent"], -23.1, places=1)
        self.assertAlmostEqual(row["difference_abs"], 23.1, places=1)
        self.assertIn("Arusha", data["regions"])
        self.assertIn("Mbeya", data["regions"])

    def test_regional_market_prices_all_regions(self):
        peer = self._regional_farmer("arusha_peer", "Arusha")
        self._market_offer(peer, "Maize", Decimal("1300.00"))
        other = self._regional_farmer("mbeya_peer", "Mbeya")
        self._market_offer(other, "Maize", Decimal("700.00"))

        data = regional_market_prices(self.farmer, region=None)
        row = next(item for item in data["rows"] if item["name"] == "Maize")

        self.assertEqual(row["offer_count"], 2)
        self.assertEqual(round(float(row["average_price"]), 2), 1000.00)
        self.assertEqual(row["min_price"], Decimal("700.00"))
        self.assertEqual(row["max_price"], Decimal("1300.00"))

    def test_regional_market_prices_include_own_crop_without_peers(self):
        self._market_offer(self.farmer, "Sorghum", Decimal("800.00"))

        data = regional_market_prices(self.farmer, region="Arusha")
        row = next(item for item in data["rows"] if item["name"] == "Sorghum")

        self.assertEqual(row["offer_count"], 0)
        self.assertFalse(row["has_peers"])
        self.assertEqual(row["position"], "none")
        self.assertEqual(row["my_price"], Decimal("800.00"))

    def test_market_prices_view_requires_farmer_role(self):
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(reverse("products:market_prices")).status_code, 403)

        self.client.logout()
        response = self.client.get(reverse("products:market_prices"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response.url)

    def test_market_prices_view_defaults_to_profile_region(self):
        self.farmer.region = "Arusha"
        self.farmer.save(update_fields=["region"])
        peer = self._regional_farmer("arusha_peer", "Arusha")
        self._market_offer(peer, "Maize", Decimal("1300.00"))
        other = self._regional_farmer("mbeya_peer", "Mbeya")
        self._market_offer(other, "Maize", Decimal("700.00"))

        self.client.force_login(self.farmer)
        response = self.client.get(reverse("products:market_prices"))
        self.assertContains(response, "1300.00")
        self.assertNotContains(response, "700.00")

    def test_market_prices_view_can_show_all_regions(self):
        peer = self._regional_farmer("arusha_peer", "Arusha")
        self._market_offer(peer, "Maize", Decimal("1300.00"))
        other = self._regional_farmer("mbeya_peer", "Mbeya")
        self._market_offer(other, "Maize", Decimal("700.00"))

        self.client.force_login(self.farmer)
        response = self.client.get(reverse("products:market_prices"), {"region": "all"})
        self.assertContains(response, "1300.00")
        self.assertContains(response, "700.00")

    def test_buyer_can_save_search_from_filters(self):
        self.client.force_login(self.buyer)
        response = self.client.post(
            reverse("products:save_search"),
            {"q": "Maize", "location": "Arusha", "category": "", "unit": ""},
        )
        self.assertEqual(response.status_code, 302)

        saved = SavedSearch.objects.get(buyer=self.buyer)
        self.assertEqual(saved.query, "Maize")
        self.assertEqual(saved.location, "Arusha")
        self.assertEqual(saved.label, "Maize · Arusha")
        self.assertIn("q=Maize", response.url)

        self.client.post(
            reverse("products:save_search"),
            {"q": "Maize", "location": "Arusha", "category": "", "unit": ""},
        )
        self.assertEqual(SavedSearch.objects.count(), 1)

    def test_empty_search_cannot_be_saved(self):
        self.client.force_login(self.buyer)
        response = self.client.post(reverse("products:save_search"), {}, follow=True)
        self.assertContains(response, "Add a filter before saving a search.")
        self.assertFalse(SavedSearch.objects.exists())

    def test_only_buyers_can_save_searches(self):
        self.client.force_login(self.farmer)
        self.assertEqual(
            self.client.post(reverse("products:save_search"), {"q": "Maize"}).status_code,
            403,
        )

        self.client.logout()
        response = self.client.post(reverse("products:save_search"), {"q": "Maize"})
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response.url)
        self.assertFalse(SavedSearch.objects.exists())

    def test_buyer_can_delete_only_own_saved_search(self):
        saved = SavedSearch.objects.create(buyer=self.buyer, query="Maize")
        other = self.create_user("other_buyer", role="buyer")

        self.client.force_login(other)
        response = self.client.post(reverse("products:delete_search", args=[saved.id]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(SavedSearch.objects.filter(pk=saved.pk).exists())

        self.client.force_login(self.buyer)
        response = self.client.post(reverse("products:delete_search", args=[saved.id]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(SavedSearch.objects.filter(pk=saved.pk).exists())

    def test_new_product_notifies_matching_saved_search_once(self):
        SavedSearch.objects.create(buyer=self.buyer, query="Beans")
        SavedSearch.objects.create(buyer=self.buyer, category="grain")
        self.client.force_login(self.farmer)

        response = self.client.post(
            reverse("products:product_create"),
            {
                "name": "Beans",
                "description": "Fresh beans",
                "price": "1800",
                "location": "Moshi",
                "category": "grain",
                "quantity": 10,
                "unit": Product.UNIT_KG,
                "min_order_quantity": 1,
            },
        )
        self.assertEqual(response.status_code, 302)

        notes = Notification.objects.filter(recipient=self.buyer, title="New matching offer")
        self.assertEqual(notes.count(), 1)
        self.assertIn("Beans", notes.first().message)
        self.assertTrue(SavedSearch.objects.filter(buyer=self.buyer, last_matched_at__isnull=False).exists())

    def test_new_product_does_not_notify_non_matching_search(self):
        saved = SavedSearch.objects.create(buyer=self.buyer, query="Yams")
        product = Product.objects.create(
            farmer=self.farmer,
            name="Beans",
            description="Fresh beans",
            price=Decimal("1800.00"),
            location="Moshi",
            quantity=10,
        )

        self.assertEqual(matching_saved_searches(product), [])
        self.assertEqual(notify_new_product_matches(product), [])
        self.assertFalse(Notification.objects.filter(recipient=self.buyer).exists())
        saved.refresh_from_db()
        self.assertIsNone(saved.last_matched_at)



