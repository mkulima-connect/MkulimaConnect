from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .models import Product, Review
from .moderation import moderate_product_image


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            "name",
            "description",
            "price",
            "image",
            "location",
            "category",
            "quantity",
            "unit",
            "min_order_quantity",
            "grade",
            "packaging",
            "delivery_terms",
            "payment_terms",
            "available_until",
        ]
        labels = {
            "name": _("Product Name"),
            "description": _("Description"),
            "price": _("Price per unit (TZS)"),
            "image": _("Crop Image"),
            "location": _("Location"),
            "category": _("Category"),
            "quantity": _("Available quantity"),
            "unit": _("Unit"),
            "min_order_quantity": _("Minimum order quantity"),
            "grade": _("Grade"),
            "packaging": _("Packaging"),
            "delivery_terms": _("Delivery terms"),
            "payment_terms": _("Payment terms"),
            "available_until": _("Available until"),
        }
        help_texts = {
            "price": _("Price charged for one unit of this offer."),
            "unit": _("The trading unit buyers use when ordering."),
            "min_order_quantity": _("Smallest quantity a buyer can order."),
            "packaging": _("Example: 50 kg bags, 20 kg crates, or bulk."),
            "delivery_terms": _("Example: Delivery included within the region."),
            "payment_terms": _("Example: 50% deposit on confirmation."),
            "available_until": _("Optional date when this offer expires."),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Keep older clients and imports working when these fields are omitted.
        self.fields["unit"].required = False
        self.fields["min_order_quantity"].required = False
        if not self.is_bound:
            self.fields["unit"].initial = Product.UNIT_KG
            self.fields["min_order_quantity"].initial = 1

    def clean_price(self):
        price = self.cleaned_data["price"]
        if price <= 0:
            raise forms.ValidationError(_("Price must be greater than zero."))
        return price

    def clean_quantity(self):
        qty = self.cleaned_data["quantity"]
        if qty < 1:
            raise forms.ValidationError(_("Quantity must be at least one unit."))
        return qty

    def clean_unit(self):
        return self.cleaned_data.get("unit") or Product.UNIT_KG

    def clean_min_order_quantity(self):
        return self.cleaned_data.get("min_order_quantity") or 1

    def clean_available_until(self):
        available_until = self.cleaned_data.get("available_until")
        if available_until and available_until < timezone.localdate():
            raise forms.ValidationError(_("Available until cannot be in the past."))
        return available_until

    def clean_image(self):
        image = self.cleaned_data.get("image")
        if image:
            moderate_product_image(image)
        return image

    def clean(self):
        cleaned_data = super().clean()
        min_order_quantity = cleaned_data.get("min_order_quantity")
        quantity = cleaned_data.get("quantity")
        if min_order_quantity and quantity is not None and min_order_quantity > quantity:
            self.add_error(
                "min_order_quantity",
                _("Minimum order quantity cannot exceed the available quantity."),
            )
        return cleaned_data


class ReviewForm(forms.ModelForm):
    RATING_CHOICES = [(i, f"{i} ★") for i in range(1, 6)]
    COMMENT_CHOICES = [
        ("Very Poor", _("Very Poor")),
        ("Poor", _("Poor")),
        ("Satisfied", _("Satisfied")),
        ("Good", _("Good")),
        ("Best", _("Best")),
    ]

    rating = forms.ChoiceField(label=_("Rating"), choices=RATING_CHOICES, widget=forms.RadioSelect)
    comment = forms.ChoiceField(label=_("Comment"), choices=COMMENT_CHOICES, widget=forms.Select)

    class Meta:
        model = Review
        fields = ["rating", "comment"]
