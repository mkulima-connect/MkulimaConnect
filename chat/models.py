import uuid
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


def _room_name():
    return uuid.uuid4().hex


class ChatRoom(models.Model):
    STATUS_OPEN = "open"
    STATUS_ACCEPTED = "accepted"
    STATUS_DECLINED = "declined"
    STATUS_CLOSED = "closed"
    STATUS_CHOICES = [
        (STATUS_OPEN, _("Open")),
        (STATUS_ACCEPTED, _("Accepted")),
        (STATUS_DECLINED, _("Declined")),
        (STATUS_CLOSED, _("Closed")),
    ]

    name = models.CharField(max_length=255, unique=True, default=_room_name, editable=False)
    product = models.ForeignKey(
        "products.Product",
        on_delete=models.CASCADE,
        related_name="negotiations",
        null=True,
        blank=True,
        verbose_name=_("product"),
    )
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="buyer_negotiations",
        null=True,
        blank=True,
        verbose_name=_("buyer"),
    )
    farmer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="farmer_negotiations",
        null=True,
        blank=True,
        verbose_name=_("farmer"),
    )
    status = models.CharField(_("status"), max_length=20, choices=STATUS_CHOICES, default=STATUS_OPEN)
    agreed_price = models.DecimalField(
        _("agreed unit price"),
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    agreed_quantity = models.PositiveIntegerField(_("agreed quantity"), null=True, blank=True)
    order = models.ForeignKey(
        "orders.Order",
        on_delete=models.SET_NULL,
        related_name="negotiations",
        null=True,
        blank=True,
        verbose_name=_("order"),
    )
    admin_note = models.TextField(_("admin note"), blank=True, default="")
    buyer_last_read_at = models.DateTimeField(_("buyer last read at"), null=True, blank=True)
    farmer_last_read_at = models.DateTimeField(_("farmer last read at"), null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["product", "buyer", "farmer"],
                name="unique_negotiation_room",
            )
        ]
        verbose_name = _("negotiation")
        verbose_name_plural = _("negotiations")

    def __str__(self):
        if self.product_id:
            return f"{self.product.name} - {self.buyer} / {self.farmer}"
        return self.name

    def get_absolute_url(self):
        return reverse("chat:room", args=[self.pk])

    def is_participant(self, user):
        if not getattr(user, "is_authenticated", False):
            return False
        return user.id in {self.buyer_id, self.farmer_id}

    def can_access(self, user):
        if not getattr(user, "is_authenticated", False):
            return False
        return self.is_participant(user) or user.is_staff or user.is_superuser

    def counterpart_for(self, user):
        if user.id == self.buyer_id:
            return self.farmer
        if user.id == self.farmer_id:
            return self.buyer
        return None

    def last_read_at_for(self, user):
        if user.id == self.buyer_id:
            return self.buyer_last_read_at
        if user.id == self.farmer_id:
            return self.farmer_last_read_at
        return None

    def mark_read(self, user, when=None):
        """Record that a participant has seen the conversation up to now."""
        if user.id == self.buyer_id:
            field = "buyer_last_read_at"
        elif user.id == self.farmer_id:
            field = "farmer_last_read_at"
        else:
            return None
        setattr(self, field, when or timezone.now())
        self.save(update_fields=[field])
        return getattr(self, field)

    def unread_message_count(self, user):
        """Count messages from the other party since the user last opened the room."""
        if not self.is_participant(user):
            return 0
        messages = self.messages.exclude(sender=user)
        cutoff = self.last_read_at_for(user)
        if cutoff is not None:
            messages = messages.filter(timestamp__gt=cutoff)
        return messages.count()

    @property
    def is_open(self):
        return self.status == self.STATUS_OPEN

    @property
    def has_agreed_terms(self):
        return self.agreed_price is not None and self.agreed_quantity is not None

    @property
    def agreed_total(self):
        if not self.has_agreed_terms:
            return Decimal("0.00")
        return (self.agreed_price * self.agreed_quantity).quantize(Decimal("0.01"))


class NegotiationOffer(models.Model):
    STATUS_PENDING = "pending"
    STATUS_ACCEPTED = "accepted"
    STATUS_DECLINED = "declined"
    STATUS_WITHDRAWN = "withdrawn"
    STATUS_CHOICES = [
        (STATUS_PENDING, _("Pending")),
        (STATUS_ACCEPTED, _("Accepted")),
        (STATUS_DECLINED, _("Declined")),
        (STATUS_WITHDRAWN, _("Withdrawn")),
    ]

    room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name="offers", verbose_name=_("negotiation"))
    proposed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="negotiation_offers",
        verbose_name=_("proposed by"),
    )
    unit_price = models.DecimalField(_("unit price"), max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField(_("quantity"))
    note = models.TextField(_("note"), blank=True, default="")
    status = models.CharField(_("status"), max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("negotiation offer")
        verbose_name_plural = _("negotiation offers")

    def __str__(self):
        return f"{self.room_id} - {self.unit_price} x {self.quantity}"

    @property
    def total_price(self):
        return (self.unit_price * self.quantity).quantize(Decimal("0.01"))


class Message(models.Model):
    chat_room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name="messages", verbose_name=_("negotiation"))
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name=_("sender"))
    content = models.TextField(_("content"))
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["timestamp"]

    def __str__(self):
        return f"{self.sender}: {self.content[:30]}"
