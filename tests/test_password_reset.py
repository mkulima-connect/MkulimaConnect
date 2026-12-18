from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.forms import CustomUserCreationForm
from accounts.models import PlatformTerms
from tests import ModelTestMixin

User = get_user_model()


class PasswordResetTests(ModelTestMixin, TestCase):
    def test_login_page_shows_forgot_password_link(self):
        response = self.client.get(reverse("accounts:login"))
        self.assertContains(response, reverse("accounts:password_reset"))
        self.assertContains(response, "Forgot password?")

    def test_signup_requires_email(self):
        form = CustomUserCreationForm(
            data={
                "username": "newuser",
                "email": "",
                "role": "buyer",
                "password1": "StrongPass123!",
                "password2": "StrongPass123!",
                "accept_terms": True,
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)

    def test_signup_rejects_duplicate_email(self):
        self.create_user("existing", role="buyer")
        User.objects.filter(username="existing").update(email="dup@example.com")
        form = CustomUserCreationForm(
            data={
                "username": "newuser",
                "email": "DUP@example.com",
                "role": "buyer",
                "password1": "StrongPass123!",
                "password2": "StrongPass123!",
                "accept_terms": True,
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_password_reset_sends_email_for_known_address(self):
        user = self.create_user("resetme", role="buyer", password="OldPass123!")
        user.email = "resetme@example.com"
        user.save(update_fields=["email"])

        response = self.client.post(
            reverse("accounts:password_reset"),
            {"email": "resetme@example.com"},
        )
        self.assertRedirects(response, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("reset", mail.outbox[0].body.lower())

        # follow the reset link
        body = mail.outbox[0].body
        start = body.find("http")
        self.assertNotEqual(start, -1)
        reset_url = body[start:].split()[0]
        # convert absolute to path
        from urllib.parse import urlsplit

        path = urlsplit(reset_url).path
        response = self.client.get(path, follow=True)
        self.assertEqual(response.status_code, 200)
        # Django redirects to set-password token URL
        final_url = response.request["PATH_INFO"]
        response = self.client.post(
            final_url,
            {"new_password1": "NewStrongPass123!", "new_password2": "NewStrongPass123!"},
            follow=True,
        )
        self.assertContains(response, "Password updated")

        user.refresh_from_db()
        self.assertTrue(user.check_password("NewStrongPass123!"))

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_password_reset_unknown_email_is_silent(self):
        response = self.client.post(
            reverse("accounts:password_reset"),
            {"email": "nobody@example.com"},
        )
        self.assertRedirects(response, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 0)
