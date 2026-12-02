from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.utils.translation import gettext_lazy as _

from .models import User


class CustomUserCreationForm(UserCreationForm):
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
            "registration_number": _("Registration/license number"),
            "bio": _("Bio"),
            "crops_grown": _("Crops grown"),
            "favorite_crops": _("Favorite crops"),
            "farm_size": _("Farm size"),
            "region": _("Region"),
            "location": _("Location"),
            "phone_number": _("Phone number"),
            "profile_picture": _("Profile picture"),
            "verification_document": _("Verification document"),
        }
