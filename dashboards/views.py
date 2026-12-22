import csv
from datetime import timedelta
from decimal import Decimal
from functools import wraps

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Max, Q, Sum
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone

from accounts.decorators import role_required
from axes.models import AccessAttempt, AccessFailureLog
from chat.models import ChatRoom
from notifications.models import Notification
from notifications.services import visible_notifications
from orders.models import Order
from orders.services import buyer_order_digest
from payments.models import Transaction
from products.models import FavoriteSupplier, Product, SavedSearch
from products.services import regional_market_prices, supplier_scorecard

User = get_user_model()

PAID_ORDER_STATUSES = [Order.STATUS_PAID, Order.STATUS_COMPLETED]


def _admin_only(view_func):
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied("You do not have permission to access this page.")
        return view_func(request, *args, **kwargs)

    return _wrapped_view


@login_required
def home(request):
    if request.user.is_superuser:
        return redirect("dashboards:admin")
    if request.user.role == "farmer":
        return redirect("dashboards:farmer")
    return redirect("dashboards:buyer")


@login_required
@role_required(["farmer"])
def farmer_dashboard(request):
    orders = Order.objects.filter(farmer=request.user)
    offers = Product.objects.filter(farmer=request.user).order_by("-created_at")
    incoming_orders = orders.select_related("product", "buyer").order_by("-created_at")[:8]
    sales_total = orders.exclude(status=Order.STATUS_CANCELLED).aggregate(total=Sum("total_price"))["total"] or 0
    fulfilment_queue = (
        orders.filter(status=Order.STATUS_PAID)
        .exclude(fulfilment_status=Order.FULFILMENT_DELIVERED)
        .select_related("product", "buyer")
        .order_by("created_at")
    )
    recently_delivered = (
        orders.filter(
            status__in=[Order.STATUS_PAID, Order.STATUS_COMPLETED],
            fulfilment_status=Order.FULFILMENT_DELIVERED,
        )
        .select_related("product", "buyer")
        .order_by("-fulfilment_updated_at", "-updated_at")[:5]
    )
    market = regional_market_prices(request.user)
    market_highlights = [
        row for row in market["rows"] if row["my_price"] is not None and row["has_peers"]
    ][:3]

    context = {
        "offers": offers[:8],
        "incoming_orders": incoming_orders,
        "fulfilment_queue": fulfilment_queue,
        "recently_delivered": recently_delivered,
        "scorecard": supplier_scorecard(request.user),
        "market_highlights": market_highlights,
        "notifications": visible_notifications(request.user)[:5],
        "stats": {
            "offers": offers.count(),
            "open_orders": orders.filter(status__in=[Order.STATUS_PENDING, Order.STATUS_PAID]).count(),
            "completed_orders": orders.filter(status=Order.STATUS_COMPLETED).count(),
            "sales_total": sales_total,
            "awaiting_dispatch": fulfilment_queue.count(),
        },
    }
    return render(request, "dashboards/farmer.html", context)


@login_required
@role_required(["buyer"])
def buyer_dashboard(request):
    orders = Order.objects.filter(buyer=request.user)
    offers = Product.available().exclude(farmer=request.user).select_related("farmer").order_by("-created_at")
    recent_orders = orders.select_related("product", "farmer").order_by("-created_at")[:8]
    spend_total = orders.exclude(status=Order.STATUS_CANCELLED).aggregate(total=Sum("total_price"))["total"] or 0
    saved_searches = SavedSearch.objects.filter(buyer=request.user).order_by("-created_at")
    saved_suppliers = (
        FavoriteSupplier.objects.filter(buyer=request.user)
        .select_related("supplier")
        .order_by("-created_at")
    )
    digest = buyer_order_digest(request.user)

    context = {
        "offers": offers[:8],
        "recent_orders": recent_orders,
        "saved_suppliers": saved_suppliers[:6],
        "saved_searches": saved_searches[:5],
        "digest": digest,
        "notifications": visible_notifications(request.user)[:5],
        "stats": {
            "available_offers": offers.count(),
            "open_orders": digest["open_count"],
            "completed_orders": digest["completed_count"],
            "spend_total": spend_total,
            "saved_suppliers": saved_suppliers.count(),
            "saved_searches": saved_searches.count(),
        },
    }
    return render(request, "dashboards/buyer.html", context)


@login_required
@_admin_only
def admin_dashboard(request):
    users = User.objects.all()
    orders = Order.objects.all()
    pending_verifications_qs = users.filter(
        role__in=["farmer", "buyer"],
        is_verified=False,
        is_active=True,
        is_staff=False,
        is_superuser=False,
    )
    pending_verifications = pending_verifications_qs.order_by("-date_joined")[:8]

    context = {
        "pending_verifications": pending_verifications,
        "recent_orders": orders.select_related("product", "buyer", "farmer").order_by("-created_at")[:8],
        "recent_notifications": Notification.objects.all()[:5],
        "stats": {
            "users": users.count(),
            "verified_users": users.filter(is_verified=True).count(),
            "pending_verifications": pending_verifications_qs.count(),
            "offers": Product.objects.count(),
            "orders": orders.count(),
            "conversations": ChatRoom.objects.count(),
        },
    }
    return render(request, "dashboards/admin.html", context)


@login_required
@_admin_only
def reports(request):
    now = timezone.now()
    orders = Order.objects.all()
    paid_orders = orders.filter(status__in=PAID_ORDER_STATUSES)

    gross_paid = paid_orders.aggregate(total=Sum("total_price"))["total"] or Decimal("0")
    paid_count = paid_orders.count()
    average_order = (gross_paid / paid_count) if paid_count else Decimal("0")
    successful_payments = (
        Transaction.objects.filter(status=Transaction.STATUS_SUCCESS).aggregate(total=Sum("amount"))["total"]
        or Decimal("0")
    )

    status_counts = {
        row["status"]: row["count"] for row in orders.values("status").annotate(count=Count("id"))
    }
    max_status_count = max(status_counts.values(), default=0)
    status_breakdown = []
    for value, label in Order.STATUS_CHOICES:
        count = status_counts.get(value, 0)
        status_breakdown.append(
            {
                "value": value,
                "label": label,
                "count": count,
                "percent": (count * 100 // max_status_count) if max_status_count else 0,
            }
        )

    start_day = (now - timedelta(days=13)).date()
    daily_rows = list(
        orders.filter(created_at__gte=now - timedelta(days=13))
        .annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(count=Count("id"), value=Sum("total_price"))
        .order_by("day")
    )
    daily_map = {row["day"]: row for row in daily_rows}
    max_daily_count = max((row["count"] for row in daily_rows), default=0)
    daily_activity = []
    for offset in range(14):
        day = start_day + timedelta(days=offset)
        row = daily_map.get(day)
        count = row["count"] if row else 0
        daily_activity.append(
            {
                "day": day,
                "count": count,
                "value": (row["value"] or 0) if row else 0,
                "percent": (count * 100 // max_daily_count) if max_daily_count else 0,
            }
        )

    top_offers = (
        Product.objects.annotate(order_count=Count("orders"))
        .filter(order_count__gt=0)
        .order_by("-order_count", "name")[:5]
    )
    top_suppliers = (
        User.objects.filter(role="farmer")
        .annotate(
            order_count=Count("sales"),
            sales_total=Sum("sales__total_price", filter=Q(sales__status__in=PAID_ORDER_STATUSES)),
        )
        .filter(order_count__gt=0)
        .order_by("-sales_total", "-order_count")[:5]
    )
    top_buyers = (
        User.objects.filter(role="buyer")
        .annotate(
            order_count=Count("orders"),
            spend_total=Sum("orders__total_price", filter=Q(orders__status__in=PAID_ORDER_STATUSES)),
        )
        .filter(order_count__gt=0)
        .order_by("-spend_total", "-order_count")[:5]
    )

    context = {
        "stats": {
            "gross_paid": gross_paid,
            "paid_orders": paid_count,
            "average_order": average_order,
            "active_offers": Product.available().count(),
            "reserved_orders": orders.filter(status=Order.STATUS_PENDING, stock_reserved=True).count(),
            "successful_payments": successful_payments,
            "pending_verifications": User.objects.filter(
                role__in=["farmer", "buyer"],
                is_verified=False,
                is_active=True,
                is_staff=False,
                is_superuser=False,
            ).count(),
            "conversations": ChatRoom.objects.count(),
        },
        "status_breakdown": status_breakdown,
        "daily_activity": daily_activity,
        "top_offers": top_offers,
        "top_suppliers": top_suppliers,
        "top_buyers": top_buyers,
    }
    return render(request, "dashboards/reports.html", context)


@login_required
@_admin_only
def order_report_csv(request):
    status_filter = request.GET.get("status", "")
    valid_statuses = {choice[0] for choice in Order.STATUS_CHOICES}
    orders = Order.objects.select_related("buyer", "farmer", "product").order_by("-created_at")
    if status_filter in valid_statuses:
        orders = orders.filter(status=status_filter)

    response = HttpResponse(content_type="text/csv")
    stamp = timezone.localdate().isoformat()
    response["Content-Disposition"] = f'attachment; filename="orders-{stamp}.csv"'
    writer = csv.writer(response)
    writer.writerow(
        [
            "Order ID",
            "Reference",
            "Created",
            "Status",
            "Buyer",
            "Supplier",
            "Product",
            "Quantity",
            "Unit",
            "Total price",
            "Currency",
            "Stock reserved",
        ]
    )
    for order in orders:
        writer.writerow(
            [
                order.id,
                order.external_id,
                order.created_at.isoformat(),
                order.get_status_display(),
                order.buyer.username,
                order.farmer.username,
                order.product.name,
                order.quantity,
                order.product.get_unit_display(),
                order.total_price,
                "TZS",
                "yes" if order.stock_reserved else "no",
            ]
        )
    return response


@login_required
@_admin_only
def security_attempts(request):
    now = timezone.now()
    windows = [
        ("24h", now - timedelta(hours=24)),
        ("7d", now - timedelta(days=7)),
        ("30d", now - timedelta(days=30)),
    ]
    failures = AccessFailureLog.objects.all()
    attempts = AccessAttempt.objects.all()

    stats = {
        "failure_total": failures.count(),
        "locked_total": failures.filter(locked_out=True).count(),
        "active_lockouts": attempts.count(),
        "unique_ips": failures.exclude(ip_address="").values("ip_address").distinct().count(),
        "unique_usernames": failures.exclude(username="").values("username").distinct().count(),
    }
    for key, since in windows:
        window = failures.filter(attempt_time__gte=since)
        stats[f"failure_{key}"] = window.count()
        stats[f"locked_{key}"] = window.filter(locked_out=True).count()
        stats[f"unique_ips_{key}"] = window.exclude(ip_address="").values("ip_address").distinct().count()

    top_ips = (
        failures.exclude(ip_address="")
        .values("ip_address")
        .annotate(count=Count("id"), locked=Count("id", filter=Q(locked_out=True)), last_seen=Max("attempt_time"))
        .order_by("-count", "-last_seen")[:15]
    )
    top_usernames = (
        failures.exclude(username="")
        .values("username")
        .annotate(count=Count("id"), locked=Count("id", filter=Q(locked_out=True)), last_seen=Max("attempt_time"))
        .order_by("-count", "-last_seen")[:15]
    )
    recent_failures = failures.order_by("-attempt_time")[:25]
    active_attempts = attempts.order_by("-attempt_time")[:25]

    context = {
        "stats": stats,
        "top_ips": top_ips,
        "top_usernames": top_usernames,
        "recent_failures": recent_failures,
        "active_attempts": active_attempts,
        "generated_at": now,
    }
    return render(request, "dashboards/security_attempts.html", context)
