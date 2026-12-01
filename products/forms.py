from django import forms
from django.utils.translation import gettext_lazy as _

from .models import Product, Review


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ["name", "description", "price", "image", "location", "category", "quantity"]
        labels = {
            "name": _("Product Name"),
            "description": _("Description"),
            "price": _("Price (TZS)"),
            "image": _("Crop Image"),
            "location": _("Location"),
            "category": _("Category"),
            "quantity": _("Quantity"),
        }

    def clean_price(self):
        price = self.cleaned_data["price"]
        if price <= 0:
            raise forms.ValidationError(_("Price must be greater than zero."))
        return price

    def clean_quantity(self):
        qty = self.cleaned_data["quantity"]
        if qty < 0:
            raise forms.ValidationError(_("Quantity cannot be negative."))
        return qty


class ReviewForm(forms.ModelForm):
    RATING_CHOICES = [(i, f"{i} ?") for i in range(1, 6)]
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
