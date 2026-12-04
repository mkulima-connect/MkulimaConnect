from datetime import timedelta

from django.db.models import Avg, Count, Max, Min, Q
from django.utils import timezone

from notifications.services import notify_new_offer
from orders.models import Order

from .models import Product, Review, SavedSearch

PAID_ORDER_STATUSES = [Order.STATUS_PAID, Order.STATUS_COMPLETED]
SECONDS_PER_DAY = 86400


def apply_product_filters(products, filters):
    """Apply the marketplace filters shared by listings and saved-search alerts."""
    query = (filters.get("q") or "").strip()
    category = (filters.get("category") or "").strip()
    location = (filters.get("location") or "").strip()
    unit = (filters.get("unit") or "").strip()

    if query:
        products = products.filter(
            Q(name__icontains=query)
            | Q(description__icontains=query)
            | Q(farmer__username__icontains=query)
            | Q(farmer__business_name__icontains=query)
        )
    if category:
        products = products.filter(category__iexact=category)
    if location:
        products = products.filter(location__icontains=location)
    if unit:
        products = products.filter(unit=unit)
    return products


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


def _market_row(group, unit_labels, my_prices):
    average = group["average_price"]
    my_price = min(my_prices) if my_prices else None
    difference_percent = None
    position = "none"
    if my_price is not None and average:
        difference_percent = round(float((my_price - average) / average * 100), 1)
        if difference_percent > 0.5:
            position = "above"
        elif difference_percent < -0.5:
            position = "below"
        else:
            position = "at"

    recent = group["recent_average"]
    previous = group["previous_average"]
    trend_percent = None
    if recent and previous:
        trend_percent = round(float((recent - previous) / previous * 100), 1)

    return {
        "name": group["name"],
        "unit": group["unit"],
        "unit_label": unit_labels.get(group["unit"], group["unit"]),
        "offer_count": group["offer_count"],
        "average_price": average,
        "min_price": group["min_price"],
        "max_price": group["max_price"],
        "my_price": my_price,
        "my_offer_count": len(my_prices),
        "difference_percent": difference_percent,
        "difference_abs": abs(difference_percent) if difference_percent is not None else None,
        "position": position,
        "has_peers": group["offer_count"] > 0,
        "trend_percent": trend_percent,
        "has_trend": trend_percent is not None,
    }


def regional_market_prices(farmer, region=None, trend_days=30):
    """Compare a farmer's offer prices with active peer offers in a region."""
    now = timezone.now()
    recent_cutoff = now - timedelta(days=trend_days)
    previous_cutoff = now - timedelta(days=trend_days * 2)

    peers = Product.available().exclude(farmer=farmer)
    if region:
        peers = peers.filter(farmer__region__iexact=region)
    groups = (
        peers.order_by()
        .values("name", "unit")
        .annotate(
            offer_count=Count("id"),
            average_price=Avg("price"),
            min_price=Min("price"),
            max_price=Max("price"),
            recent_average=Avg("price", filter=Q(created_at__gte=recent_cutoff)),
            previous_average=Avg(
                "price",
                filter=Q(created_at__gte=previous_cutoff, created_at__lt=recent_cutoff),
            ),
        )
        .order_by("name", "unit")
    )

    own_offers = Product.objects.filter(farmer=farmer).order_by("name", "unit")
    own_prices = {}
    own_names = {}
    for product in own_offers:
        key = (product.name.lower(), product.unit)
        own_prices.setdefault(key, []).append(product.price)
        own_names[key] = product.name

    unit_labels = dict(Product.UNIT_CHOICES)
    rows = []
    seen = set()
    for group in groups:
        key = (group["name"].lower(), group["unit"])
        seen.add(key)
        rows.append(_market_row(group, unit_labels, own_prices.get(key, [])))

    for key, prices in own_prices.items():
        if key in seen:
            continue
        name_lower, unit = key
        rows.append(
            {
                "name": own_names[key],
                "unit": unit,
                "unit_label": unit_labels.get(unit, unit),
                "offer_count": 0,
                "average_price": None,
                "min_price": None,
                "max_price": None,
                "my_price": min(prices),
                "my_offer_count": len(prices),
                "difference_percent": None,
                "difference_abs": None,
                "position": "none",
                "has_peers": False,
                "trend_percent": None,
                "has_trend": False,
            }
        )

    rows.sort(key=lambda row: (row["name"].lower(), row["unit"]))
    regions = list(
        Product.objects.exclude(farmer__region="")
        .order_by()
        .values_list("farmer__region", flat=True)
        .distinct()
    )
    return {
        "rows": rows,
        "region": region or "",
        "regions": regions,
        "has_own_offers": bool(own_prices),
    }


def matching_saved_searches(product):
    """Return saved searches whose filters match a newly published offer."""
    matches = []
    available_product = Product.available().filter(pk=product.pk)
    searches = SavedSearch.objects.select_related("buyer").all()
    for saved in searches:
        buyer = saved.buyer
        if getattr(buyer, "role", "") != "buyer" or not buyer.is_active:
            continue
        if apply_product_filters(available_product, saved.filters()).exists():
            matches.append(saved)
    return matches


def notify_new_product_matches(product):
    """Send one alert per buyer for a new offer, even if several searches match."""
    matches = matching_saved_searches(product)
    if not matches:
        return []

    by_buyer = {}
    for saved in matches:
        by_buyer.setdefault(saved.buyer_id, (saved.buyer, saved))
        saved.last_matched_at = timezone.now()
        saved.save(update_fields=["last_matched_at"])

    return [
        notify_new_offer(buyer, product, saved.label)
        for buyer, saved in by_buyer.values()
    ]
