from django import forms
from django.utils.translation import gettext_lazy as _


class OtpTokenForm(forms.Form):
    otp_token = forms.CharField(
        label=_("Authentication code"),
        min_length=6,
        max_length=8,
        strip=True,
        widget=forms.TextInput(
            attrs={
                "autocomplete": "one-time-code",
                "inputmode": "numeric",
                "placeholder": "000000",
            }
        ),
        error_messages={"required": _("Enter the code from your authenticator app.")},
    )
