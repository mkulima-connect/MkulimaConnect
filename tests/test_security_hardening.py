from datetime import timedelta
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django_otp import DEVICE_ID_SESSION_KEY
from django_otp.oath import TOTP
from django_otp.plugins.otp_totp.models import TOTPDevice
from PIL import Image

from accounts.forms import UserUpdateForm
from notifications.forms import NotificationForm
from tests import ModelTestMixin


def _png_upload(name="ok.png"):
    buffer = BytesIO()
    Image.new("RGB", (16, 16), (40, 90, 50)).save(buffer, "PNG")
    buffer.seek(0)
    return SimpleUploadedFile(name, buffer.read(), content_type="image/png")


def _totp_token(device):
    totp = TOTP(device.bin_key, device.step, device.t0, device.digits, device.drift)
    return f"{totp.token():0{device.digits}d}"


class BrowserSecurityHeaderTests(TestCase):
    def test_security_headers_are_added(self):
        response = self.client.get(reverse("landing"))
        self.assertIn("Content-Security-Policy", response.headers)
        self.assertIn("Permissions-Policy", response.headers)
        self.assertEqual(response.headers["X-Permitted-Cross-Domain-Policies"], "none")
        self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])


class AdminTwoFactorTests(ModelTestMixin):
    def setUp(self):
        super().setUp()
        self.admin = self.create_user("secadmin")
        self.admin.is_staff = True
        self.admin.is_superuser = True
        self.admin.save()
        self.client.force_login(self.admin)

    def test_admin_requires_totp_enrollment_then_verification(self):
        setup_url = reverse("accounts:admin_2fa_setup")
        response = self.client.get(f"{setup_url}?next=/admin/")
        self.assertEqual(response.status_code, 200)

        device = TOTPDevice.objects.get(user=self.admin, confirmed=False)
        response = self.client.post(
            f"{setup_url}?next=/admin/",
            {"otp_token": _totp_token(device), "next": "/admin/"},
        )
        self.assertEqual(
            response.status_code,
            302,
            response.context["form"].errors if response.context else "no form context",
        )

        device.refresh_from_db()
        self.assertTrue(device.confirmed)
        self.assertIn(DEVICE_ID_SESSION_KEY, self.client.session)
        self.assertEqual(self.client.get("/admin/").status_code, 200)

        # A new login session must ask for another code.
        self.client.logout()
        self.client.force_login(self.admin)
        # django-otp refuses to accept the same time-step twice.
        TOTPDevice.objects.filter(pk=device.pk).update(last_t=0, drift=0)
        device.refresh_from_db()
        response = self.client.get("/admin/")
        self.assertRedirects(
            response,
            f"{reverse('accounts:admin_2fa_verify')}?next=%2Fadmin%2F",
            fetch_redirect_response=False,
        )

        response = self.client.post(
            f"{reverse('accounts:admin_2fa_verify')}?next=/admin/",
            {"otp_token": _totp_token(device), "next": "/admin/"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get("/admin/").status_code, 200)

    @override_settings(ADMIN_2FA_REQUIRED=False)
    def test_admin_2fa_can_be_disabled_by_configuration(self):
        self.assertEqual(self.client.get("/admin/").status_code, 200)


class LoginThrottlingTests(ModelTestMixin):
    @override_settings(AXES_FAILURE_LIMIT=3, AXES_COOLOFF_TIME=timedelta(minutes=15))
    def test_repeated_bad_passwords_lock_out_login(self):
        user = self.create_user("throttleuser", password="CorrectHorse9")
        url = reverse("accounts:login")
        for _ in range(3):
            self.client.post(
                url,
                {"username": user.username, "password": "WrongPass9"},
                REMOTE_ADDR="203.0.113.77",
            )

        response = self.client.post(
            url,
            {"username": user.username, "password": "CorrectHorse9"},
            REMOTE_ADDR="203.0.113.77",
        )
        self.assertIn(response.status_code, (200, 403, 429))
        self.assertNotIn("_auth_user_id", self.client.session)

    @override_settings(AXES_FAILURE_LIMIT=3, AXES_COOLOFF_TIME=timedelta(minutes=15))
    def test_admin_security_attempts_report_shows_failures(self):
        user = self.create_user("probeuser", password="CorrectHorse9")
        for _ in range(2):
            self.client.post(
                reverse("accounts:login"),
                {"username": user.username, "password": "WrongPass9"},
                REMOTE_ADDR="198.51.100.44",
            )

        admin = self.create_user("secreportadmin")
        admin.is_staff = True
        admin.is_superuser = True
        admin.save()
        self.client.force_login(admin)
        with override_settings(ADMIN_2FA_REQUIRED=False):
            response = self.client.get(reverse("dashboards:security_attempts"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "198.51.100.44")
        self.assertContains(response, "probeuser")
        self.assertContains(response, "Security attempts")


class UploadValidationTests(ModelTestMixin):
    def test_profile_document_must_match_its_extension(self):
        user = self.create_user("uploaduser")
        form = UserUpdateForm(
            {"username": user.username},
            {
                "verification_document": SimpleUploadedFile(
                    "fake.pdf", b"not-a-real-pdf", content_type="application/pdf"
                )
            },
            instance=user,
        )
        self.assertFalse(form.is_valid())
        self.assertIn("verification_document", form.errors)

    def test_valid_profile_image_is_still_accepted(self):
        user = self.create_user("imageuser")
        form = UserUpdateForm(
            {"username": user.username},
            {"profile_picture": _png_upload()},
            instance=user,
        )
        self.assertTrue(form.is_valid(), form.errors)

    def test_notification_video_must_be_a_real_video(self):
        form = NotificationForm(
            {"title": "Update", "message": "Hello"},
            {
                "video": SimpleUploadedFile(
                    "fake.mp4", b"not-a-video", content_type="video/mp4"
                )
            },
        )
        self.assertFalse(form.is_valid())
        self.assertIn("video", form.errors)
