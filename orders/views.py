from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from products.models import Product

from . import services
from .models import Order


@login_required
@role_required(["buyer"])
@require_POST
def place_order(request, pk):
    get_object_or_404(Product, pk=pk)
    try:
        order = services.place_order(request.user, pk, request.POST.get("quantity", 1))
    except services.OrderError as exc:
        messages.error(request, str(exc))
        return redirect("products:product_detail", pk=pk)
    messages.success(request, _("Order placed. Proceed to payment."))
    return redirect("orders:order_detail", order_id=order.id)


@login_required
def order_detail(request, order_id):
    order = get_object_or_404(Order.objects.select_related("product", "buyer", "farmer"), id=order_id)
    if request.user.id not in {order.buyer_id, order.farmer_id} and not request.user.is_staff:
        messages.error(request, _("You do not have access to this order."))
        return redirect("products:product_list")
    return render(request, "orders/order_detail.html", {"order": order})


@login_required
def order_list(request):
    bought = []
    sold = []
    if getattr(request.user, "role", "") == "buyer":
        bought = Order.objects.filter(buyer=request.user).select_related("product", "farmer")
    if getattr(request.user, "role", "") == "farmer":
        sold = Order.objects.filter(farmer=request.user).select_related("product", "buyer")
    if request.user.is_superuser:
        bought = Order.objects.filter(buyer=request.user).select_related("product", "farmer")
        sold = Order.objects.filter(farmer=request.user).select_related("product", "buyer")
    return render(request, "orders/order_list.html", {"bought_orders": bought, "sold_orders": sold})


@login_required
@role_required(["buyer"])
def order_digest(request):
    return render(
        request,
        "orders/digest.html",
        {"digest": services.buyer_order_digest(request.user)},
    )


@login_required
@require_POST
def reorder(request, order_id):
    order = get_object_or_404(
        Order.objects.select_related("product"),
        id=order_id,
        buyer=request.user,
    )
    try:
        new_order = services.place_order(request.user, order.product_id, order.quantity)
    except services.OrderError as exc:
        messages.error(request, str(exc))
        return redirect("products:product_detail", pk=order.product_id)
    messages.success(request, _("Order placed again. Proceed to payment."))
    return redirect("orders:order_detail", order_id=new_order.id)


@login_required
@require_POST
def cancel_order(request, order_id):
    order = get_object_or_404(Order, id=order_id, buyer=request.user)
    try:
        services.cancel_order(order, actor=request.user)
    except services.OrderError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, _("Order cancelled."))
    return redirect("orders:order_detail", order_id=order.id)


@login_required
@require_POST
def decline_order(request, order_id):
    order = get_object_or_404(Order, id=order_id, farmer=request.user)
    try:
        services.cancel_order(order, actor=request.user)
    except services.OrderError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, _("Order declined."))
    return redirect("orders:order_detail", order_id=order.id)


@login_required
@require_POST
def complete_order(request, order_id):
    order = get_object_or_404(Order, id=order_id, farmer=request.user)
    try:
        services.complete_order(order, actor=request.user)
    except services.OrderError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, _("Order marked as completed."))
    return redirect("orders:order_detail", order_id=order.id)


@login_required
@require_POST
def update_fulfilment(request, order_id):
    order = get_object_or_404(Order, id=order_id, farmer=request.user)
    try:
        services.advance_fulfilment(order, request.POST.get("fulfilment_status", ""), actor=request.user)
    except services.OrderError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, _("Order fulfilment updated."))
    return redirect("orders:order_detail", order_id=order.id)
