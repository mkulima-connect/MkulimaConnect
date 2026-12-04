from django.db.models import Avg, Count, Q

from orders.models import Order

from .models import Review

PAID_ORDER_STATUSES = [Order.STATUS_PAID, Order.STATUS_COMPLETED]
SECONDS_PER_DAY = 86400


def supplier_scorecard(supplier):
    """Aggregate delivery, order, and review performance for a supplier."""
    orders = Order.objects.filter(farmer=supplier)
    summary = orders.aggregate(
        total=Count("id"),
        completed=Count("id", filter=Q(status=Order.STATUS_COMPLETED)),
        cancelled=Count("id", filter=Q(status=Order.STATUS_CANCELLED)),
        delivered=Count(
            "id",
            filter=Q(
                status__in=PAID_ORDER_STATUSES,
                fulfilment_status=Order.FULFILMENT_DELIVERED,
            ),
        ),
    )

    completed = summary["completed"]
    cancelled = summary["cancelled"]
    decided = completed + cancelled
    fulfilment_rate = round(completed * 100 / decided) if decided else None

    completed_buyer_ids = list(
        orders.filter(status=Order.STATUS_COMPLETED)
        .order_by()
        .values_list("buyer_id", flat=True)
        .distinct()
    )
    repeat_buyers = (
        orders.filter(status=Order.STATUS_COMPLETED)
        .order_by()
        .values("buyer_id")
        .annotate(order_count=Count("id"))
        .filter(order_count__gt=1)
        .count()
    )
    repeat_buyer_rate = (
        round(repeat_buyers * 100 / len(completed_buyer_ids)) if completed_buyer_ids else None
    )

    delivery_rows = orders.filter(
        status__in=PAID_ORDER_STATUSES,
        fulfilment_status=Order.FULFILMENT_DELIVERED,
        fulfilment_updated_at__isnull=False,
    ).values_list("created_at", "fulfilment_updated_at")
    delivery_days = [
        (delivered_at - created_at).total_seconds() / SECONDS_PER_DAY
        for created_at, delivered_at in delivery_rows
        if delivered_at >= created_at
    ]
    average_delivery_days = (
        round(sum(delivery_days) / len(delivery_days), 1) if delivery_days else None
    )

    ratings = Review.objects.filter(product__farmer=supplier).aggregate(
        average=Avg("rating"), count=Count("id")
    )

    return {
        "total_orders": summary["total"],
        "completed_orders": completed,
        "cancelled_orders": cancelled,
        "delivered_orders": summary["delivered"],
        "fulfilment_rate": fulfilment_rate,
        "has_fulfilment_rate": decided > 0,
        "average_rating": ratings["average"],
        "review_count": ratings["count"],
        "repeat_buyers": repeat_buyers,
        "repeat_buyer_rate": repeat_buyer_rate,
        "has_repeat_buyers": bool(completed_buyer_ids),
        "average_delivery_days": average_delivery_days,
        "has_delivery_data": bool(delivery_days),
        "has_activity": summary["total"] > 0 or ratings["count"] > 0,
    }
