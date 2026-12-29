from decimal import Decimal
from django.urls import reverse
from orders.models import Order
from payments.models import Transaction
from products.models import Product
from tests import ModelTestMixin
from django.test import override_settings


class PaymentTests(ModelTestMixin):
    def setUp(self):
        super().setUp()
        self.farmer = self.create_user("farmer3", role="farmer")
        self.buyer = self.create_user("buyer3", role="buyer")
        self.product = Product.objects.create(
            farmer=self.farmer, name="Tomato", description="Red", price=Decimal("500.00"), location="Iringa", quantity=10
        )
        self.order = Order.objects.create(
            buyer=self.buyer, farmer=self.farmer, product=self.product, quantity=2, total_price=Decimal("1000.00"), external_id="ORD-PAY-1"
        )

    def test_payment_gateway_suspended(self):
        self.client.force_login(self.buyer)
        res = self.client.post(reverse("payments:initiate", args=[self.order.id]), {"provider": "manual", "account_number": "0712345678"}, follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(Transaction.objects.count(), 0)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.STATUS_PENDING)

    def test_callback_updates_transaction(self):
        tx = Transaction.objects.create(user=self.buyer, order=self.order, product=self.product, amount=self.order.total_price, transaction_id="TX-1")
        res = self.client.post(reverse("payments:callback"), data='{"externalId":"TX-1","status":"success"}', content_type="application/json")
        self.assertEqual(res.status_code, 200)
        tx.refresh_from_db()
        self.order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(tx.status, Transaction.STATUS_SUCCESS)
        self.assertEqual(self.order.status, Order.STATUS_PAID)
        self.assertEqual(self.product.quantity, 8)

    def _place_reserved_order(self, quantity=2):
        self.client.force_login(self.buyer)
        self.client.post(reverse("orders:place_order", args=[self.product.id]), {"quantity": quantity})
        self.product.refresh_from_db()
        return Order.objects.filter(buyer=self.buyer).latest("created_at")

    def test_payment_success_does_not_double_deduct_reserved_stock(self):
        order = self._place_reserved_order(2)
        self.assertEqual(self.product.quantity, 8)
        tx = Transaction.objects.create(
            user=self.buyer,
            order=order,
            product=self.product,
            amount=order.total_price,
            transaction_id="TX-RESERVED-1",
        )
        res = self.client.post(
            reverse("payments:callback"),
            data='{"externalId":"TX-RESERVED-1","status":"success"}',
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_PAID)
        self.assertFalse(order.stock_reserved)
        self.assertEqual(self.product.quantity, 8)

        # Repeated gateway callbacks must stay idempotent.
        self.client.post(
            reverse("payments:callback"),
            data='{"externalId":"TX-RESERVED-1","status":"success"}',
            content_type="application/json",
        )
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 8)

    def test_failed_payment_releases_reserved_stock(self):
        order = self._place_reserved_order(2)
        self.assertEqual(self.product.quantity, 8)
        tx = Transaction.objects.create(
            user=self.buyer,
            order=order,
            product=self.product,
            amount=order.total_price,
            transaction_id="TX-RESERVED-2",
        )
        res = self.client.post(
            reverse("payments:callback"),
            data='{"externalId":"TX-RESERVED-2","status":"failed"}',
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_CANCELLED)
        self.assertFalse(order.stock_reserved)
        self.assertEqual(self.product.quantity, 10)

    @override_settings(PAYMENT_WEBHOOK_SECRET="secret123")
    def test_callback_rejects_bad_secret(self):
        tx = Transaction.objects.create(user=self.buyer, order=self.order, product=self.product, amount=self.order.total_price, transaction_id="TX-2")
        res = self.client.post(reverse("payments:callback"), data='{"externalId":"TX-2","status":"success"}', content_type="application/json")
        self.assertEqual(res.status_code, 403)
        tx.refresh_from_db()
        self.assertEqual(tx.status, Transaction.STATUS_PENDING)
