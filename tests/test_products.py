from datetime import timedelta
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone

from products.models import Product
from tests import ModelTestMixin


class ProductTests(ModelTestMixin):
    def setUp(self):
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
