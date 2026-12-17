"""Require a verified TOTP device for Django admin access."""

from __future__ import annotations

from urllib.parse import quote

from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.functional import SimpleLazyObject
from django.utils.http import url_has_allowed_host_and_scheme
from django_otp import DEVICE_ID_SESSION_KEY, user_has_device
from django_otp.models import Device


class OTPDeviceMiddleware:
    """Attach the verified OTP device without shadowing the User.is_verified field.

    django-otp's default middleware installs a method named ``is_verified`` on
    the user. This project already has a boolean field with that name for
    business verification, so we use the private OTP session state directly.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None:
            request.user = SimpleLazyObject(lambda: self._attach_device(request, user))
        return self.get_response(request)

    @staticmethod
    def _attach_device(request, user):
        user.otp_device = None
        if not user.is_authenticated:
            return user

        persistent_id = request.session.get(DEVICE_ID_SESSION_KEY)
        if not persistent_id:
            return user

        device = Device.from_persistent_id(persistent_id)
        if (
            device is not None
            and device.user_id == user.pk
            and device.confirmed
        ):
            user.otp_device = device
        else:
            request.session.pop(DEVICE_ID_SESSION_KEY, None)
        return user


class AdminTwoFactorMiddleware:
    """Send unverified admin users through TOTP setup/verification."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path or "/"
        if not getattr(settings, "ADMIN_2FA_REQUIRED", True) or not path.startswith("/admin/"):
            return self.get_response(request)

        if path.startswith("/admin/login/") or path.startswith("/admin/logout/"):
            return self.get_response(request)

        user = getattr(request, "user", None)
        if not user or not user.is_authenticated or not user.is_staff:
            return self.get_response(request)

        if getattr(user, "otp_device", None) is not None:
            return self.get_response(request)

        setup_url = reverse("accounts:admin_2fa_setup")
        verify_url = reverse("accounts:admin_2fa_verify")
        next_url = request.get_full_path()
        if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
            next_url = reverse("admin:index")

        if not user_has_device(user, confirmed=True):
            return redirect(f"{setup_url}?next={quote(next_url)}")
        return redirect(f"{verify_url}?next={quote(next_url)}")
