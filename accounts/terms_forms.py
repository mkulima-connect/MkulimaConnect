from django import forms
from django.utils.translation import gettext_lazy as _

from .models import PlatformTerms


class TermsAcceptanceForm(forms.Form):
    accept = forms.BooleanField(
        label=_("I have read, understood, and accept the Terms and Conditions."),
        required=True,
        error_messages={"required": _("You must accept the Terms and Conditions to continue.")},
    )


class PlatformTermsForm(forms.ModelForm):
    class Meta:
        model = PlatformTerms
        fields = ["body", "effective_at"]
        labels = {
            "body": _("Terms and conditions"),
            "effective_at": _("Effective date/time"),
        }
        widgets = {
            "body": forms.Textarea(attrs={"rows": 20}),
            "effective_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
        }
