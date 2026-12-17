from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from common.upload_validation import validate_image_upload


class Product(models.Model):
    UNIT_KG = "kg"
    UNIT_TONNE = "tonne"
    UNIT_BAG = "bag"
    UNIT_CRATE = "crate"
    UNIT_LITRE = "litre"
    UNIT_PIECE = "piece"
    UNIT_CHOICES = [
        (UNIT_KG, _("Kilogram (kg)")),
        (UNIT_TONNE, _("Tonne")),
        (UNIT_BAG, _("Bag")),
        (UNIT_CRATE, _("Crate")),
        (UNIT_LITRE, _("Litre")),
        (UNIT_PIECE, _("Piece")),
    ]

    GRADE_A = "A"
    GRADE_B = "B"
    GRADE_C = "C"
    GRADE_MIXED = "mixed"
    GRADE_CHOICES = [
        (GRADE_A, _("Grade A")),
        (GRADE_B, _("Grade B")),
        (GRADE_C, _("Grade C")),
        (GRADE_MIXED, _("Mixed grades")),
    ]

    farmer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='products')
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='purchases')
    name = models.CharField(_("name"), max_length=255)
    description = models.TextField(_("description"))
    price = models.DecimalField(_("price"), max_digits=10, decimal_places=2)
    image = models.ImageField(
        _("image"),
        upload_to='products/',
        blank=True,
        null=True,
        validators=[validate_image_upload],
    )
    location = models.CharField(_("location"), max_length=255)
    category = models.CharField(_("category"), max_length=100, blank=True, default='')
    quantity = models.PositiveIntegerField(_("quantity"), default=1)
    unit = models.CharField(_("unit"), max_length=10, choices=UNIT_CHOICES, default=UNIT_KG)
    min_order_quantity = models.PositiveIntegerField(_("minimum order quantity"), default=1)
    grade = models.CharField(_("grade"), max_length=10, choices=GRADE_CHOICES, blank=True, default='')
    packaging = models.CharField(_("packaging"), max_length=120, blank=True, default='')
    delivery_terms = models.CharField(_("delivery terms"), max_length=200, blank=True, default='')
    payment_terms = models.CharField(_("payment terms"), max_length=200, blank=True, default='')
    available_until = models.DateField(_("available until"), null=True, blank=True)
    sold = models.BooleanField(default=False)
    sold_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

    @classmethod
    def available(cls):
        today = timezone.localdate()
        return cls.objects.filter(sold=False, quantity__gt=0).filter(
            models.Q(available_until__isnull=True) | models.Q(available_until__gte=today)
        )

    @property
    def is_available(self):
        if self.sold or self.quantity <= 0:
            return False
        if self.available_until and self.available_until < timezone.localdate():
            return False
        return True

    @property
    def minimum_order_value(self):
        return self.price * self.min_order_quantity


class Review(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='reviews')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    rating = models.PositiveSmallIntegerField(_("rating"))
    comment = models.CharField(_("comment"), max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["product", "user"],
                name="unique_review_per_product_user",
            )
        ]

    def __str__(self):
        return f"{self.product.name} - {self.rating}"


class FavoriteSupplier(models.Model):
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="favorite_suppliers",
        verbose_name=_("buyer"),
    )
    supplier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="favorited_by",
        verbose_name=_("supplier"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["buyer", "supplier"],
                name="unique_favorite_supplier",
            )
        ]
        verbose_name = _("saved supplier")
        verbose_name_plural = _("saved suppliers")

    def __str__(self):
        return f"{self.buyer} -> {self.supplier}"


class SavedSearch(models.Model):
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="saved_searches",
        verbose_name=_("buyer"),
    )
    query = models.CharField(_("search terms"), max_length=255, blank=True, default="")
    category = models.CharField(_("category"), max_length=100, blank=True, default="")
    location = models.CharField(_("location"), max_length=255, blank=True, default="")
    unit = models.CharField(_("unit"), max_length=10, blank=True, default="")
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    last_matched_at = models.DateTimeField(_("last matched at"), null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["buyer", "query", "category", "location", "unit"],
                name="unique_saved_search_per_buyer",
            )
        ]
        verbose_name = _("saved search")
        verbose_name_plural = _("saved searches")

    def __str__(self):
        return self.label

    @property
    def label(self):
        unit_label = ""
        if self.unit:
            unit_label = str(dict(Product.UNIT_CHOICES).get(self.unit, self.unit))
        parts = [self.query, self.category, self.location, unit_label]
        return " · ".join(part for part in parts if part) or str(_("All offers"))

    def filters(self):
        return {
            "q": self.query,
            "category": self.category,
            "location": self.location,
            "unit": self.unit,
        }

    def query_string(self):
        from urllib.parse import urlencode

        return urlencode({key: value for key, value in self.filters().items() if value})
