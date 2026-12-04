import uuid
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from notifications.services import (
    notify_order_cancelled,
    notify_order_completed,
    notify_order_fulfilment,
    notify_order_paid,
    notify_order_placed,
)
from products.models import Product, Review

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
        updated_fields = ["status", "updated_at"]
        if order.fulfilment_status != Order.FULFILMENT_DELIVERED:
            # Completing an order implies that it was delivered.
            order.fulfilment_status = Order.FULFILMENT_DELIVERED
            order.fulfilment_updated_at = timezone.now()
            updated_fields.extend(["fulfilment_status", "fulfilment_updated_at"])
        order.save(update_fields=updated_fields)
        notify_order_completed(order)
    return order


def buyer_order_digest(buyer, now=None):
    """Group a buyer's purchases into actionable order-status stages."""
    now = now or timezone.now()
    base = Order.objects.filter(buyer=buyer).select_related("product", "farmer")
    stage_defs = [
        (
            "awaiting_payment",
            _("Awaiting payment"),
            _("Reserved orders waiting for payment."),
            {"status": Order.STATUS_PENDING},
            "created_at",
            1,
        ),
        (
            "awaiting_dispatch",
            _("Awaiting dispatch"),
            _("Paid orders the supplier has not packed yet."),
            {"status": Order.STATUS_PAID, "fulfilment_status": Order.FULFILMENT_PENDING},
            "created_at",
            2,
        ),
        (
            "packed",
            _("Packed"),
            _("Packed orders waiting to be shipped."),
            {"status": Order.STATUS_PAID, "fulfilment_status": Order.FULFILMENT_PACKED},
            "created_at",
            3,
        ),
        (
            "shipped",
            _("In transit"),
            _("Orders on the way to you."),
            {"status": Order.STATUS_PAID, "fulfilment_status": Order.FULFILMENT_SHIPPED},
            "created_at",
            5,
        ),
        (
            "delivered",
            _("Delivered"),
            _("Delivered orders waiting for supplier completion or your review."),
            {"status": Order.STATUS_PAID, "fulfilment_status": Order.FULFILMENT_DELIVERED},
            "-fulfilment_updated_at",
            3,
        ),
    ]

    stages = []
    for key, title, hint, filters, ordering, stale_days in stage_defs:
        entries = []
        for order in base.filter(**filters).order_by(ordering):
            reference = order.fulfilment_updated_at or order.created_at
            entries.append(
                {
                    "order": order,
                    "age_days": max((now - reference).days, 0),
                    "stale": reference < now - timedelta(days=stale_days),
                    "reviewed": False,
                }
            )
        stages.append(
            {
                "key": key,
                "title": title,
                "hint": hint,
                "orders": entries,
                "count": len(entries),
                "value": sum((entry["order"].total_price for entry in entries), Decimal("0.00")),
                "stale_count": sum(1 for entry in entries if entry["stale"]),
            }
        )

    delivered = next(stage for stage in stages if stage["key"] == "delivered")
    product_ids = [entry["order"].product_id for entry in delivered["orders"]]
    reviewed_ids = set(
        Review.objects.filter(user=buyer, product_id__in=product_ids).values_list("product_id", flat=True)
    )
    for entry in delivered["orders"]:
        entry["reviewed"] = entry["order"].product_id in reviewed_ids

    return {
        "stages": stages,
        "open_count": sum(stage["count"] for stage in stages),
        "open_value": sum((stage["value"] for stage in stages), Decimal("0.00")),
        "action_count": next(stage["count"] for stage in stages if stage["key"] == "awaiting_payment"),
        "stale_count": sum(stage["stale_count"] for stage in stages),
        "pending_reviews": sum(1 for entry in delivered["orders"] if not entry["reviewed"]),
        "completed_count": base.filter(status=Order.STATUS_COMPLETED).count(),
        "cancelled_count": base.filter(status=Order.STATUS_CANCELLED).count(),
    }


def advance_fulfilment(order, target_status, actor=None):
    """Move a paid order forward through the fulfilment stages."""
    valid_statuses = {value for value, _label in Order.FULFILMENT_CHOICES}
    if target_status not in valid_statuses:
        raise OrderError(_("Invalid fulfilment status."))

    with transaction.atomic():
        order = Order.objects.select_for_update().select_related("product").get(pk=order.pk)
        if order.status != Order.STATUS_PAID:
            raise OrderError(_("Fulfilment can only be updated for paid orders."))
        current_index = order.fulfilment_index
        target_index = Order.FULFILMENT_ORDER.index(target_status)
        if target_index <= current_index:
            raise OrderError(_("Fulfilment status can only move forward."))

        order.fulfilment_status = target_status
        order.fulfilment_updated_at = timezone.now()
        order.save(update_fields=["fulfilment_status", "fulfilment_updated_at", "updated_at"])
        notify_order_fulfilment(order, target_status)
    return order
