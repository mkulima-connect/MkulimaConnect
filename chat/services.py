import uuid
from decimal import Decimal, InvalidOperation

from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from orders import services as order_services
from orders.models import Order
from products.models import Product

from .models import ChatRoom, Message, NegotiationOffer


class NegotiationError(Exception):
    """A user-facing negotiation rule violation."""


def get_or_create_negotiation(product, user):
    if not getattr(user, "is_authenticated", False):
        raise PermissionDenied
    if user.is_staff or user.is_superuser:
        raise NegotiationError(_("Staff accounts cannot start negotiations."))
    if product.farmer_id == user.id:
        raise NegotiationError(_("You cannot negotiate on your own offer."))
    if not product.is_available:
        raise NegotiationError(_("This offer is not currently available."))

    try:
        with transaction.atomic():
            room, _created = ChatRoom.objects.get_or_create(
                product=product,
                buyer=user,
                farmer=product.farmer,
                defaults={"name": uuid.uuid4().hex},
            )
    except IntegrityError:
        room = ChatRoom.objects.get(product=product, buyer=user, farmer=product.farmer)
    return room


def _validate_terms(room, unit_price, quantity):
    product = room.product
    if product is None:
        raise NegotiationError(_("This negotiation is not linked to an offer."))
    if not product.is_available:
        raise NegotiationError(_("This offer is not currently available."))
    try:
        price = Decimal(str(unit_price)).quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError, ValueError):
        raise NegotiationError(_("Enter a valid unit price."))
    if price <= 0:
        raise NegotiationError(_("Unit price must be greater than zero."))
    try:
        qty = int(quantity)
    except (TypeError, ValueError):
        raise NegotiationError(_("Enter a valid quantity."))
    if qty < 1:
        raise NegotiationError(_("Quantity must be at least one."))
    if qty < product.min_order_quantity:
        raise NegotiationError(
            _("The minimum order quantity for this offer is %(quantity)s %(unit)s.")
            % {"quantity": product.min_order_quantity, "unit": product.get_unit_display()}
        )
    if qty > product.quantity:
        raise NegotiationError(_("The requested quantity exceeds the available stock."))
    total_price = (price * qty).quantize(Decimal("0.01"))
    if total_price > order_services.MAX_ORDER_TOTAL:
        raise NegotiationError(_("Order total exceeds the maximum allowed value."))
    return price, qty


def create_offer(room, user, unit_price, quantity, note=""):
    if not room.is_participant(user):
        raise PermissionDenied
    if room.status != ChatRoom.STATUS_OPEN:
        raise NegotiationError(_("This negotiation is no longer open for new offers."))
    price, qty = _validate_terms(room, unit_price, quantity)
    offer = NegotiationOffer.objects.create(
        room=room,
        proposed_by=user,
        unit_price=price,
        quantity=qty,
        note=(note or "").strip()[:2000],
    )
    room.save(update_fields=["updated_at"])
    return offer


def accept_offer(offer, user):
    with transaction.atomic():
        room = (
            ChatRoom.objects.select_for_update()
            .select_related("product", "buyer", "farmer")
            .get(pk=offer.room_id)
        )
        offer = NegotiationOffer.objects.select_for_update().get(pk=offer.pk)
        if not room.is_participant(user):
            raise PermissionDenied
        if offer.proposed_by_id == user.id:
            raise NegotiationError(_("You cannot accept your own offer."))
        if room.status != ChatRoom.STATUS_OPEN:
            raise NegotiationError(_("This negotiation is no longer open."))
        if offer.status != NegotiationOffer.STATUS_PENDING:
            raise NegotiationError(_("This offer is no longer pending."))

        price, qty = _validate_terms(room, offer.unit_price, offer.quantity)
        product = Product.objects.select_for_update().get(pk=room.product_id)
        if not product.is_available:
            raise NegotiationError(_("This offer is not currently available."))
        try:
            order_services.reserve_stock(product, qty)
        except order_services.OrderError as exc:
            raise NegotiationError(str(exc))

        offer.status = NegotiationOffer.STATUS_ACCEPTED
        offer.save(update_fields=["status", "updated_at"])
        room.offers.filter(status=NegotiationOffer.STATUS_PENDING).exclude(pk=offer.pk).update(
            status=NegotiationOffer.STATUS_DECLINED,
            updated_at=timezone.now(),
        )

        total_price = (price * qty).quantize(Decimal("0.01"))
        order = Order.objects.create(
            buyer=room.buyer,
            farmer=room.farmer,
            product=product,
            quantity=qty,
            total_price=total_price,
            external_id=f"NEG-{uuid.uuid4().hex[:12].upper()}",
            status=Order.STATUS_PENDING,
            stock_reserved=True,
        )
        room.status = ChatRoom.STATUS_ACCEPTED
        room.agreed_price = price
        room.agreed_quantity = qty
        room.order = order
        room.save(update_fields=["status", "agreed_price", "agreed_quantity", "order", "updated_at"])
    return order, offer


def reject_offer(offer, user):
    if not offer.room.is_participant(user):
        raise PermissionDenied
    if offer.room.status != ChatRoom.STATUS_OPEN:
        raise NegotiationError(_("This negotiation is no longer open."))
    if offer.status != NegotiationOffer.STATUS_PENDING:
        raise NegotiationError(_("This offer is no longer pending."))
    offer.status = (
        NegotiationOffer.STATUS_WITHDRAWN
        if offer.proposed_by_id == user.id
        else NegotiationOffer.STATUS_DECLINED
    )
    offer.save(update_fields=["status", "updated_at"])
    offer.room.save(update_fields=["updated_at"])
    return offer


def close_negotiation(room, user):
    if not room.is_participant(user) and not (user.is_staff or user.is_superuser):
        raise PermissionDenied
    if room.status == ChatRoom.STATUS_CLOSED:
        raise NegotiationError(_("This negotiation is already closed."))
    room.status = ChatRoom.STATUS_CLOSED
    room.save(update_fields=["status", "updated_at"])
    room.offers.filter(status=NegotiationOffer.STATUS_PENDING).update(
        status=NegotiationOffer.STATUS_DECLINED,
        updated_at=timezone.now(),
    )
    return room


def send_message(room, user, content):
    if not room.is_participant(user):
        raise PermissionDenied
    if room.status == ChatRoom.STATUS_CLOSED:
        raise NegotiationError(_("This negotiation is closed."))
    content = (content or "").strip()
    if not content:
        raise NegotiationError(_("Enter a message before sending."))
    message = Message.objects.create(chat_room=room, sender=user, content=content[:2000])
    room.save(update_fields=["updated_at"])
    return message


def update_admin_note(room, user, note):
    if not (user.is_staff or user.is_superuser):
        raise PermissionDenied
    room.admin_note = (note or "").strip()[:5000]
    room.save(update_fields=["admin_note", "updated_at"])
    return room
