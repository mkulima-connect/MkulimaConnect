from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.utils.translation import gettext_lazy as _

from common.upload_validation import validate_document_upload, validate_image_upload

from .models import User


class CustomUserCreationForm(UserCreationForm):
    accept_terms = forms.BooleanField(
        label=_("I have read, understood, and accept the Terms and Conditions."),
        required=True,
        error_messages={"required": _("You must accept the Terms and Conditions to create an account.")},
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email", "role", "business_name", "business_type")
        labels = {
            "username": _("Username"),
            "email": _("Email"),
            "role": _("Role"),
            "business_name": _("Farm, cooperative, or company name"),
            "business_type": _("Business type"),
        }


class UserUpdateForm(forms.ModelForm):
    class Meta:
        model = User
        fields = [
            "first_name",
            "middle_name",
            "last_name",
            "username",
            "email",
            "contact_person",
            "business_name",
            "business_type",
            "registration_number",
            "bio",
            "crops_grown",
            "favorite_crops",
            "farm_size",
            "region",
            "location",
            "phone_number",
            "profile_picture",
            "verification_document",
        ]
        labels = {
            "first_name": _("First name"),
            "middle_name": _("Middle name"),
            "last_name": _("Last name"),
            "username": _("Username"),
            "email": _("Email"),
            "contact_person": _("Contact person"),
            "business_name": _("Farm, cooperative, or company name"),
            "business_type": _("Business type"),
            "registration_number": _("Business registration number"),
            "bio": _("Bio"),
            "crops_grown": _("Crops Grown"),
            "favorite_crops": _("Favorite Crops"),
            "farm_size": _("Farm Size"),
            "region": _("Region"),
            "location": _("Location"),
            "phone_number": _("Phone Number"),
            "profile_picture": _("Profile Picture"),
            "verification_document": _("Verification document"),
        }

    def clean_profile_picture(self):
        return validate_image_upload(self.cleaned_data.get("profile_picture"))

    def clean_verification_document(self):
        return validate_document_upload(self.cleaned_data.get("verification_document"))
