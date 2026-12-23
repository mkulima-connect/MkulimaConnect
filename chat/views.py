from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, OuterRef, Q, Subquery
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from products.models import Product

from . import services
from .forms import AdminNoteForm, NegotiationOfferForm
from .models import ChatRoom, Message, NegotiationOffer


def _staff_only(view_func):
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not (request.user.is_staff or request.user.is_superuser):
            raise PermissionDenied(_("You do not have permission to access this page."))
        return view_func(request, *args, **kwargs)

    return _wrapped_view


def _get_accessible_room(request, room_id):
    room = get_object_or_404(
        ChatRoom.objects.select_related("product", "product__farmer", "buyer", "farmer", "order"),
        pk=room_id,
    )
    if not room.can_access(request.user):
        raise PermissionDenied(_("You do not have access to this negotiation."))
    return room


def _add_form_errors(request, form):
    for field_errors in form.errors.values():
        for error in field_errors:
            messages.error(request, error)


@login_required
@role_required(["buyer"])
def start(request, product_id):
    product = get_object_or_404(Product.objects.select_related("farmer"), pk=product_id)
    try:
        room = services.get_or_create_negotiation(product, request.user)
    except services.NegotiationError as exc:
        messages.error(request, str(exc))
        return redirect("products:product_detail", pk=product.pk)
    return redirect("chat:room", room_id=room.pk)


@login_required
def inbox(request):
    if request.user.is_staff or request.user.is_superuser:
        return redirect("chat:oversight")

    last_message = (
        Message.objects.filter(chat_room=OuterRef("pk"))
        .order_by("-timestamp")
        .values("content")[:1]
    )
    rooms = (
        ChatRoom.objects.filter(Q(buyer=request.user) | Q(farmer=request.user))
        .select_related("product", "product__farmer", "buyer", "farmer", "order")
        .annotate(
            last_message=Subquery(last_message),
            message_count=Count("messages", distinct=True),
            offer_count=Count("offers", distinct=True),
        )
        .order_by("-updated_at")
    )
    rooms = list(rooms)
    for room in rooms:
        room.unread_count = room.unread_message_count(request.user)
    return render(request, "chat/inbox.html", {"rooms": rooms})


@login_required
@_staff_only
def oversight(request):
    status = (request.GET.get("status") or "").strip()
    query = (request.GET.get("q") or "").strip()
    valid_statuses = {choice[0] for choice in ChatRoom.STATUS_CHOICES}

    last_message = (
        Message.objects.filter(chat_room=OuterRef("pk"))
        .order_by("-timestamp")
        .values("content")[:1]
    )
    rooms = (
        ChatRoom.objects.select_related("product", "product__farmer", "buyer", "farmer", "order")
        .annotate(
            last_message=Subquery(last_message),
            message_count=Count("messages", distinct=True),
            offer_count=Count("offers", distinct=True),
        )
        .order_by("-updated_at")
    )
    if status in valid_statuses:
        rooms = rooms.filter(status=status)
    if query:
        rooms = rooms.filter(
            Q(product__name__icontains=query)
            | Q(buyer__username__icontains=query)
            | Q(farmer__username__icontains=query)
            | Q(buyer__business_name__icontains=query)
            | Q(farmer__business_name__icontains=query)
        )

    status_counts = {
        row["status"]: row["total"]
        for row in ChatRoom.objects.values("status").annotate(total=Count("id"))
    }
    context = {
        "rooms": rooms,
        "status": status,
        "query": query,
        "status_choices": ChatRoom.STATUS_CHOICES,
        "status_counts": status_counts,
        "status_stats": [
            (label, status_counts.get(value, 0)) for value, label in ChatRoom.STATUS_CHOICES
        ],
        "total_rooms": ChatRoom.objects.count(),
    }
    return render(request, "chat/oversight.html", context)


@login_required
def room(request, room_id):
    room = _get_accessible_room(request, room_id)
    is_participant = room.is_participant(request.user)
    is_oversight = not is_participant and (request.user.is_staff or request.user.is_superuser)
    if is_participant:
        room.mark_read(request.user)
    chat_messages = room.messages.select_related("sender").order_by("timestamp")[:200]
    offers = room.offers.select_related("proposed_by").order_by("-created_at")
    offer_form = NegotiationOfferForm(room=room) if is_participant and room.is_open else None
    admin_note_form = AdminNoteForm(instance=room) if is_oversight else None

    context = {
        "room": room,
        "chat_messages": chat_messages,
        "offers": offers,
        "offer_form": offer_form,
        "admin_note_form": admin_note_form,
        "is_participant": is_participant,
        "can_participate": is_participant and room.is_open,
        "is_oversight": is_oversight,
        "counterpart": room.counterpart_for(request.user),
    }
    return render(request, "chat/room.html", context)


@login_required
@require_POST
def send_message(request, room_id):
    room = _get_accessible_room(request, room_id)
    try:
        services.send_message(room, request.user, request.POST.get("message", ""))
    except services.NegotiationError as exc:
        messages.error(request, str(exc))
    return redirect("chat:room", room_id=room.pk)


@login_required
@require_POST
def create_offer(request, room_id):
    room = _get_accessible_room(request, room_id)
    if not room.is_participant(request.user):
        raise PermissionDenied(_("You do not have access to this negotiation."))

    form = NegotiationOfferForm(request.POST, room=room)
    if not form.is_valid():
        _add_form_errors(request, form)
        return redirect("chat:room", room_id=room.pk)

    try:
        services.create_offer(
            room,
            request.user,
            form.cleaned_data["unit_price"],
            form.cleaned_data["quantity"],
            form.cleaned_data.get("note", ""),
        )
    except services.NegotiationError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, _("Offer sent."))
    return redirect("chat:room", room_id=room.pk)


@login_required
@require_POST
def accept_offer(request, room_id, offer_id):
    room = _get_accessible_room(request, room_id)
    offer = get_object_or_404(NegotiationOffer, pk=offer_id, room=room)
    try:
        order, _accepted_offer = services.accept_offer(offer, request.user)
    except services.NegotiationError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(
            request,
            _("Offer accepted. Order #%(order_id)s has been created.") % {"order_id": order.id},
        )
    return redirect("chat:room", room_id=room.pk)


@login_required
@require_POST
def reject_offer(request, room_id, offer_id):
    room = _get_accessible_room(request, room_id)
    offer = get_object_or_404(NegotiationOffer, pk=offer_id, room=room)
    try:
        rejected = services.reject_offer(offer, request.user)
    except services.NegotiationError as exc:
        messages.error(request, str(exc))
    else:
        if rejected.status == NegotiationOffer.STATUS_WITHDRAWN:
            messages.success(request, _("Offer withdrawn."))
        else:
            messages.success(request, _("Offer declined."))
    return redirect("chat:room", room_id=room.pk)


@login_required
@require_POST
def close_negotiation(request, room_id):
    room = _get_accessible_room(request, room_id)
    try:
        services.close_negotiation(room, request.user)
    except services.NegotiationError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, _("Negotiation closed."))
    return redirect("chat:room", room_id=room.pk)


@login_required
@require_POST
@_staff_only
def update_admin_note(request, room_id):
    room = get_object_or_404(ChatRoom, pk=room_id)
    form = AdminNoteForm(request.POST, instance=room)
    if form.is_valid():
        services.update_admin_note(room, request.user, form.cleaned_data["admin_note"])
        messages.success(request, _("Oversight note saved."))
    else:
        _add_form_errors(request, form)
    return redirect("chat:room", room_id=room.pk)
