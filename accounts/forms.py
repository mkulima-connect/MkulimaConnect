from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.utils.translation import gettext_lazy as _

from .models import User


class CustomUserCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email", "role")
        labels = {
            "username": _("Username"),
            "email": _("Email"),
            "role": _("Role"),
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
            "bio",
            "crops_grown",
            "favorite_crops",
            "farm_size",
            "location",
            "phone_number",
            "profile_picture",
        ]
        labels = {
            "first_name": _("First name"),
            "middle_name": _("Middle name"),
            "last_name": _("Last name"),
            "username": _("Username"),
            "email": _("Email"),
            "bio": _("Bio"),
            "crops_grown": _("Crops grown"),
            "favorite_crops": _("Favorite crops"),
            "farm_size": _("Farm size"),
            "location": _("Location"),
            "phone_number": _("Phone number"),
            "profile_picture": _("Profile picture"),
        }
