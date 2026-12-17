from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from common.upload_validation import validate_document_upload, validate_image_upload


class User(AbstractUser):
    ROLE_CHOICES = [
        ("farmer", _("Farmer")),
        ("buyer", _("Buyer")),
    ]
    BUSINESS_TYPE_CHOICES = [
        ("individual", _("Individual farmer")),
        ("cooperative", _("Cooperative")),
        ("supplier", _("Supplier")),
        ("aggregator", _("Aggregator")),
        ("buyer_company", _("Buyer company")),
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
    profile_picture = models.ImageField(
        _("profile picture"),
        upload_to="profile_pics/",
        default="default-pics.png",
        blank=True,
        null=True,
        validators=[validate_image_upload],
    )

    # B2B profile fields
    business_name = models.CharField(_("business name"), max_length=255, blank=True, default="")
    business_type = models.CharField(_("business type"), max_length=20, choices=BUSINESS_TYPE_CHOICES, blank=True, default="")
    region = models.CharField(_("region"), max_length=100, blank=True, default="")
    contact_person = models.CharField(_("contact person"), max_length=150, blank=True, default="")
    registration_number = models.CharField(_("registration/license number"), max_length=100, blank=True, default="")
    verification_document = models.FileField(
        _("verification document"),
        upload_to="verification_docs/",
        blank=True,
        null=True,
        validators=[validate_document_upload],
    )
    is_verified = models.BooleanField(_("verified"), default=False)

    def __str__(self):
        return self.username


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    image = models.ImageField(
        _("image"),
        upload_to="profile_pics/",
        blank=True,
        null=True,
        validators=[validate_image_upload],
    )

    def __str__(self):
        return f"Profile: {self.user.username}"


class PlatformTerms(models.Model):
    """Editable platform terms that users must accept before using the site."""

    body = models.TextField(_("terms and conditions"))
    is_active = models.BooleanField(_("active"), default=True)
    effective_at = models.DateTimeField(_("effective at"), default=timezone.now)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_platform_terms",
        verbose_name=_("created by"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]
        verbose_name = _("platform terms")
        verbose_name_plural = _("platform terms")

    def __str__(self):
        return f"Terms updated {self.updated_at:%Y-%m-%d %H:%M}"

    @classmethod
    def current(cls):
        terms = cls.objects.filter(is_active=True).order_by("-updated_at", "-id").first()
        if terms:
            return terms
        return cls.objects.order_by("-updated_at", "-id").first()

    @classmethod
    def default_body(cls):
        return "\n".join([
            "TERMS AND CONDITIONS GOVERNING USERS OF MAVUNO DIGITAL PLATFORM",
            "",
            "The following terms and conditions apply exclusively to the Mavuno Digital and all users are deemed to have read, understood and accepted.",
            "",
            "Use of Personal Data",
            "",
            "Owner of the Platform shall have the right to store the personal information entered onto the Mavuno Digital by farmers and buyers purely for direct private contact marketing or research purposes, all the while respecting and retaining the privacy of the farmers and buyers unless required to be disclosed by competent authority strictly under the confines of the relevant empowering law.",
            "",
            "General Terms and Conditions of the Mavuno Digital",
            "",
            "1. Farmers only allowed to post picture related to agrobusiness products.",
            "2. Any picture that violate Tanzania social media laws and regulations are strictly not allowed in this platform.",
            "3. Legal actions will be taken to any user of platform that violate rules and condition of this platform.",
            "4. At Mavuno Digital we value your privacy and are committed to protecting and processing your personal information responsibly.",
        ])


class TermsAcceptance(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="terms_acceptances",
        verbose_name=_("user"),
    )
    terms = models.ForeignKey(
        PlatformTerms,
        on_delete=models.PROTECT,
        related_name="acceptances",
        verbose_name=_("terms"),
    )
    accepted_at = models.DateTimeField(_("accepted at"), default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "terms"], name="unique_terms_acceptance")
        ]
        ordering = ["-accepted_at"]
        verbose_name = _("terms acceptance")
        verbose_name_plural = _("terms acceptances")

    def __str__(self):
        return f"{self.user} accepted terms {self.terms_id}"
