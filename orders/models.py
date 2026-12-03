from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from products.models import Product


class Order(models.Model):
    STATUS_PENDING = "pending"
    STATUS_PAID = "paid"
    STATUS_CANCELLED = "cancelled"
    STATUS_COMPLETED = "completed"
    STATUS_CHOICES = [
        (STATUS_PENDING, _("Pending")),
        (STATUS_PAID, _("Paid")),
        (STATUS_CANCELLED, _("Cancelled")),
        (STATUS_COMPLETED, _("Completed")),
    ]

    FULFILMENT_PENDING = "pending"
    FULFILMENT_PACKED = "packed"
    FULFILMENT_SHIPPED = "shipped"
    FULFILMENT_DELIVERED = "delivered"
    FULFILMENT_CHOICES = [
        (FULFILMENT_PENDING, _("Awaiting dispatch")),
        (FULFILMENT_PACKED, _("Packed")),
        (FULFILMENT_SHIPPED, _("Shipped")),
        (FULFILMENT_DELIVERED, _("Delivered")),
    ]
    FULFILMENT_ORDER = [FULFILMENT_PENDING, FULFILMENT_PACKED, FULFILMENT_SHIPPED, FULFILMENT_DELIVERED]

    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="orders")
    farmer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sales")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="orders")
    quantity = models.PositiveIntegerField(_("quantity"), default=1)
    total_price = models.DecimalField(_("total price"), max_digits=10, decimal_places=2)
    external_id = models.CharField(max_length=100, unique=True)
    status = models.CharField(_("status"), max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    stock_reserved = models.BooleanField(
        _("stock reserved"),
        default=False,
        help_text=_("Stock has been deducted for this order and is held until payment or cancellation."),
    )
    fulfilment_status = models.CharField(
        _("fulfilment status"),
        max_length=20,
        choices=FULFILMENT_CHOICES,
        default=FULFILMENT_PENDING,
    )
    fulfilment_updated_at = models.DateTimeField(_("fulfilment updated at"), null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Order {self.id} - {self.product.name}"

    @property
    def is_payable(self):
        return self.status == self.STATUS_PENDING

    @property
    def fulfilment_index(self):
        try:
            return self.FULFILMENT_ORDER.index(self.fulfilment_status)
        except ValueError:
            return 0

    @property
    def next_fulfilment(self):
        index = self.fulfilment_index + 1
        if index < len(self.FULFILMENT_CHOICES):
            return self.FULFILMENT_CHOICES[index]
        return None

    @property
    def fulfilment_steps(self):
        current_index = self.fulfilment_index
        return [
            {
                "value": value,
                "label": label,
                "done": index <= current_index,
                "current": index == current_index,
            }
            for index, (value, label) in enumerate(self.FULFILMENT_CHOICES)
        ]
