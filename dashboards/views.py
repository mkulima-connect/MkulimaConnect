from functools import wraps

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Sum
from django.shortcuts import redirect, render

from accounts.decorators import role_required
from chat.models import ChatRoom
from notifications.models import Notification
from orders.models import Order
from products.models import Product

User = get_user_model()


def _staff_only(view_func):
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not (request.user.is_staff or request.user.is_superuser):
            raise PermissionDenied("You do not have permission to access this page.")
        return view_func(request, *args, **kwargs)

    return _wrapped_view


def _visible_notifications(user):
    qs = Notification.objects.all()
    if user.is_staff or user.is_superuser:
        return qs[:5]
    if user.role == "farmer":
        return qs.filter(audience__in=[Notification.AUDIENCE_ALL, Notification.AUDIENCE_FARMERS])[:5]
    if user.role == "buyer":
        return qs.filter(audience__in=[Notification.AUDIENCE_ALL, Notification.AUDIENCE_BUYERS])[:5]
    return qs.filter(audience=Notification.AUDIENCE_ALL)[:5]


@login_required
def home(request):
    if request.user.is_staff or request.user.is_superuser:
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

    context = {
        "offers": offers[:8],
        "incoming_orders": incoming_orders,
        "notifications": _visible_notifications(request.user),
        "stats": {
            "offers": offers.count(),
            "open_orders": orders.filter(status__in=[Order.STATUS_PENDING, Order.STATUS_PAID]).count(),
            "completed_orders": orders.filter(status=Order.STATUS_COMPLETED).count(),
            "sales_total": sales_total,
        },
    }
    return render(request, "dashboards/farmer.html", context)


@login_required
@role_required(["buyer"])
def buyer_dashboard(request):
    orders = Order.objects.filter(buyer=request.user)
    offers = Product.objects.filter(sold=False).exclude(farmer=request.user).select_related("farmer").order_by("-created_at")
    recent_orders = orders.select_related("product", "farmer").order_by("-created_at")[:8]
    spend_total = orders.exclude(status=Order.STATUS_CANCELLED).aggregate(total=Sum("total_price"))["total"] or 0

    context = {
        "offers": offers[:8],
        "recent_orders": recent_orders,
        "notifications": _visible_notifications(request.user),
        "stats": {
            "available_offers": offers.count(),
            "open_orders": orders.filter(status__in=[Order.STATUS_PENDING, Order.STATUS_PAID]).count(),
            "completed_orders": orders.filter(status=Order.STATUS_COMPLETED).count(),
            "spend_total": spend_total,
        },
    }
    return render(request, "dashboards/buyer.html", context)


@login_required
@_staff_only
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
