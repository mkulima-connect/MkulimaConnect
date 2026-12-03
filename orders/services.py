import uuid
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from notifications.services import (
    notify_order_cancelled,
    notify_order_completed,
    notify_order_paid,
    notify_order_placed,
)
from products.models import Product

from .models import Order

MAX_ORDER_TOTAL = Decimal("99999999.99")


class OrderError(Exception):
    """A user-facing order rule violation."""


def reserve_stock(product, quantity):
    """Reserve stock on a locked product row before creating an order."""
    if not product.is_available:
        raise OrderError(_("This offer is not currently available."))
    if quantity < product.min_order_quantity:
        raise OrderError(
            _("Minimum order quantity for this offer is %(quantity)s %(unit)s.")
            % {"quantity": product.min_order_quantity, "unit": product.get_unit_display()}
        )
    if quantity > product.quantity:
        raise OrderError(_("Requested quantity exceeds available stock."))

    product.quantity -= quantity
    if product.quantity == 0:
        product.sold = True
        product.sold_at = timezone.now()
    product.save(update_fields=["quantity", "sold", "sold_at", "updated_at"])


def order_total(product, quantity):
    total = (product.price * Decimal(quantity)).quantize(Decimal("0.01"))
    if total > MAX_ORDER_TOTAL:
        raise OrderError(_("Order total exceeds the maximum allowed value."))
    return total


def place_order(buyer, product_id, raw_quantity):
    try:
        quantity = int(raw_quantity)
    except (TypeError, ValueError):
        quantity = 1
    quantity = max(1, quantity)

    with transaction.atomic():
        product = (
            Product.objects.select_for_update()
            .select_related("farmer")
            .get(pk=product_id)
        )
        if product.farmer_id == buyer.id:
            raise OrderError(_("You cannot order your own product."))

        total_price = order_total(product, quantity)
        reserve_stock(product, quantity)
        order = Order.objects.create(
            buyer=buyer,
            farmer=product.farmer,
            product=product,
            quantity=quantity,
            total_price=total_price,
            external_id=f"ORDER-{uuid.uuid4().hex[:12].upper()}",
            status=Order.STATUS_PENDING,
            stock_reserved=True,
        )
        notify_order_placed(order)
        return order


def cancel_order(order, actor=None):
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        if order.status != Order.STATUS_PENDING:
            raise OrderError(_("Only pending orders can be cancelled."))
        product = Product.objects.select_for_update().get(pk=order.product_id)
        if order.stock_reserved:
            product.quantity += order.quantity
            product.sold = False
            product.sold_at = None
            product.save(update_fields=["quantity", "sold", "sold_at", "updated_at"])
            order.stock_reserved = False
        order.status = Order.STATUS_CANCELLED
        order.save(update_fields=["status", "stock_reserved", "updated_at"])
        notify_order_cancelled(order, actor=actor)
    return order


def mark_order_paid(order):
    """Convert a reservation into a sale, or deduct stock for legacy orders."""
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        if order.status in {Order.STATUS_PAID, Order.STATUS_COMPLETED}:
            return order

        if order.stock_reserved:
            # Stock was already deducted when the order was placed.
            order.stock_reserved = False
        else:
            # Orders created before reservation support are deducted on payment.
            product = Product.objects.select_for_update().get(pk=order.product_id)
            product.quantity = max(0, product.quantity - order.quantity)
            product.sold = product.quantity == 0
            if product.sold:
                product.sold_at = timezone.now()
            product.save(update_fields=["quantity", "sold", "sold_at", "updated_at"])

        order.status = Order.STATUS_PAID
        order.save(update_fields=["status", "stock_reserved", "updated_at"])
        notify_order_paid(order)
    return order


def complete_order(order, actor=None):
    """Mark a paid order as completed after fulfilment."""
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        if order.status != Order.STATUS_PAID:
            raise OrderError(_("Only paid orders can be completed."))
        order.status = Order.STATUS_COMPLETED
        order.save(update_fields=["status", "updated_at"])
        notify_order_completed(order)
    return order
