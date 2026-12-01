from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _


class User(AbstractUser):
    ROLE_CHOICES = [
        ("farmer", _("Farmer")),
        ("buyer", _("Buyer")),
    ]
    role = models.CharField(_("role"), max_length=10, choices=ROLE_CHOICES, default="buyer")
    email = models.EmailField(_("email"), blank=True)
    username = models.CharField(_("username"), max_length=150, unique=True)
    middle_name = models.CharField(_("middle name"), max_length=150, blank=True)
    bio = models.TextField(_("bio"), blank=True, null=True)
    crops_grown = models.TextField(_("crops grown"), blank=True, null=True)
    favorite_crops = models.TextField(_("favorite crops"), blank=True, null=True)
    farm_size = models.CharField(_("farm size"), max_length=50, blank=True, null=True)
    location = models.CharField(_("location"), max_length=255, blank=True, null=True)
    phone_number = models.CharField(_("phone number"), max_length=15, blank=True, null=True)
    profile_picture = models.ImageField(_("profile picture"), upload_to="profile_pics/", default="default-pics.png", blank=True, null=True)

    def __str__(self):
        return self.username


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    image = models.ImageField(_("image"), upload_to="profile_pics/", blank=True, null=True)

    def __str__(self):
        return f"Profile: {self.user.username}"
