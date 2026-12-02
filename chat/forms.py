from decimal import Decimal

from django import forms
from django.utils.translation import gettext_lazy as _

from .models import ChatRoom, NegotiationOffer
from .services import NegotiationError, _validate_terms


class NegotiationOfferForm(forms.ModelForm):
    class Meta:
        model = NegotiationOffer
        fields = ["unit_price", "quantity", "note"]
        labels = {
            "unit_price": _("Your unit price (TZS)"),
            "quantity": _("Quantity"),
            "note": _("Message to the other party"),
        }
        help_texts = {
            "unit_price": _("Propose the price you are willing to trade at."),
            "quantity": _("Must meet the offer's minimum order quantity."),
            "note": _("Optional note explaining your offer."),
        }
        widgets = {
            "note": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, room=None, **kwargs):
        self.room = room
        super().__init__(*args, **kwargs)
        self.fields["unit_price"].min_value = Decimal("0.01")
        self.fields["quantity"].min_value = 1
        if not self.is_bound and room and room.product_id:
            self.fields["unit_price"].initial = room.product.price
            self.fields["quantity"].initial = max(room.product.min_order_quantity, 1)

    def clean(self):
        cleaned_data = super().clean()
        if not self.room:
            return cleaned_data
        unit_price = cleaned_data.get("unit_price")
        quantity = cleaned_data.get("quantity")
        if unit_price is not None and quantity is not None:
            try:
                _validate_terms(self.room, unit_price, quantity)
            except NegotiationError as exc:
                raise forms.ValidationError(str(exc))
        return cleaned_data


class AdminNoteForm(forms.ModelForm):
    class Meta:
        model = ChatRoom
        fields = ["admin_note"]
        labels = {"admin_note": _("Internal oversight note")}
        widgets = {
            "admin_note": forms.Textarea(attrs={"rows": 3}),
        }
