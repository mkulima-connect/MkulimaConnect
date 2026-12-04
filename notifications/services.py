from django.db.models import Q
from django.urls import reverse
from django.utils.translation import gettext as _

from .models import Notification


def _audiences_for(role):
    if role == "farmer":
        return [Notification.AUDIENCE_ALL, Notification.AUDIENCE_FARMERS]
    if role == "buyer":
        return [Notification.AUDIENCE_ALL, Notification.AUDIENCE_BUYERS]
    return [Notification.AUDIENCE_ALL]


def visible_notifications(user):
    """Notifications a user may see, including audience and region targeting."""
    if user.is_authenticated and (user.is_staff or user.is_superuser):
        return Notification.objects.all()
    audiences = _audiences_for(getattr(user, "role", ""))
    region = (getattr(user, "region", "") or "").strip()
    broadcast = Q(recipient__isnull=True, audience__in=audiences) & (
        Q(region="") | Q(region__iexact=region)
    )
    return Notification.objects.filter(Q(recipient=user) | broadcast).distinct()


def notify_user(user, title, message, link=""):
    """Create a direct notification for a single user."""
    if user is None:
        return None
    return Notification.objects.create(
        recipient=user,
        title=title,
        message=message,
        link=link or "",
        audience=Notification.AUDIENCE_ALL,
    )


def _order_link(order):
    return reverse("orders:order_detail", args=[order.id])


def _unit_label(order):
    return order.product.get_unit_display() or _("units")


def notify_order_placed(order):
    return notify_user(
        order.farmer,
        _("New order received"),
        _(
            "%(buyer)s placed an order for %(quantity)s %(unit)s of %(product)s (order #%(order_id)s)."
        )
        % {
            "buyer": order.buyer.username,
            "quantity": order.quantity,
            "unit": _unit_label(order),
            "product": order.product.name,
            "order_id": order.id,
        },
        link=_order_link(order),
    )


def notify_order_paid(order):
    notify_user(
        order.buyer,
        _("Payment received"),
        _("Your payment for order #%(order_id)s has been received.") % {"order_id": order.id},
        link=_order_link(order),
    )
    notify_user(
        order.farmer,
        _("Order paid"),
        _("Order #%(order_id)s for %(product)s has been paid by %(buyer)s.")
        % {"order_id": order.id, "product": order.product.name, "buyer": order.buyer.username},
        link=_order_link(order),
    )


def notify_order_cancelled(order, actor=None):
    actor_id = getattr(actor, "id", None)
    if actor_id == order.buyer_id:
        notify_user(
            order.farmer,
            _("Order cancelled"),
            _("Order #%(order_id)s for %(product)s was cancelled by the buyer.")
            % {"order_id": order.id, "product": order.product.name},
            link=_order_link(order),
        )
    elif actor_id == order.farmer_id:
        notify_user(
            order.buyer,
            _("Order declined"),
            _("The supplier declined order #%(order_id)s for %(product)s.")
            % {"order_id": order.id, "product": order.product.name},
            link=_order_link(order),
        )
    else:
        message = _("Order #%(order_id)s for %(product)s was cancelled.") % {
            "order_id": order.id,
            "product": order.product.name,
        }
        notify_user(order.buyer, _("Order cancelled"), message, link=_order_link(order))
        notify_user(order.farmer, _("Order cancelled"), message, link=_order_link(order))


def notify_order_completed(order):
    return notify_user(
        order.buyer,
        _("Order completed"),
        _("Order #%(order_id)s for %(product)s was marked completed by the supplier.")
        % {"order_id": order.id, "product": order.product.name},
        link=_order_link(order),
    )


def notify_order_fulfilment(order, stage):
    if stage == "packed":
        return notify_user(
            order.buyer,
            _("Order packed"),
            _("Order #%(order_id)s for %(product)s has been packed and is ready for dispatch.")
            % {"order_id": order.id, "product": order.product.name},
            link=_order_link(order),
        )
    if stage == "shipped":
        return notify_user(
            order.buyer,
            _("Order shipped"),
            _("Order #%(order_id)s for %(product)s has been shipped.")
            % {"order_id": order.id, "product": order.product.name},
            link=_order_link(order),
        )
    if stage == "delivered":
        return notify_user(
            order.buyer,
            _("Order delivered"),
            _("Order #%(order_id)s for %(product)s has been delivered.")
            % {"order_id": order.id, "product": order.product.name},
            link=_order_link(order),
        )
    return None


def notify_new_offer(buyer, product, search_label):
    """Notify a buyer when a newly published offer matches a saved search."""
    return notify_user(
        buyer,
        _("New matching offer"),
        _(
            "%(product)s is now available from %(supplier)s at %(price)s TZS. "
            "It matches your saved search: %(search)s."
        )
        % {
            "product": product.name,
            "supplier": product.farmer.business_name or product.farmer.username,
            "price": product.price,
            "search": search_label,
        },
        link=reverse("products:product_detail", args=[product.pk]),
    )
