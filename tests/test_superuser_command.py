from io import StringIO
from unittest.mock import patch

from django.core.management import CommandError, call_command
from django.test import TestCase

from accounts.bootstrap import bootstrap_superuser
from accounts.models import User


class EnsureSuperuserCommandTests(TestCase):
    def _run(self, **kwargs):
        out = StringIO()
        err = StringIO()
        call_command("ensure_superuser", stdout=out, stderr=err, **kwargs)
        return out.getvalue(), err.getvalue()

    def test_creates_superuser_with_password(self):
        out, _ = self._run(
            username="Habibu",
            email="ntapalahabibu@gmail.com",
            password="strong-temporary-pass",
        )
        user = User.objects.get(username__iexact="Habibu")
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.is_active)
        self.assertTrue(user.is_verified)
        self.assertEqual(user.email, "ntapalahabibu@gmail.com")
        self.assertTrue(user.check_password("strong-temporary-pass"))
        self.assertIn("Created superuser", out)

    def test_promotes_existing_user_without_changing_password(self):
        user = User.objects.create_user(
            username="Habibu",
            email="ntapalahabibu@gmail.com",
            password="my-own-password",
            role="buyer",
        )
        out, _ = self._run(
            username="Habibu",
            email="ntapalahabibu@gmail.com",
            password="different-password",
        )
        user.refresh_from_db()
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.check_password("my-own-password"))
        self.assertFalse(user.check_password("different-password"))
        self.assertIn("Promoted superuser", out)

    def test_is_idempotent(self):
        self._run(username="Habibu", email="ntapalahabibu@gmail.com", password="secret-1")
        self._run(username="Habibu", email="ntapalahabibu@gmail.com", password="secret-2")
        self.assertEqual(User.objects.filter(username__iexact="Habibu").count(), 1)

    def test_existing_user_without_usable_password_gets_one(self):
        user = User.objects.create(username="Habibu", email="ntapalahabibu@gmail.com")
        user.set_unusable_password()
        user.save()
        self._run(
            username="Habibu",
            email="ntapalahabibu@gmail.com",
            password="new-password",
        )
        user.refresh_from_db()
        self.assertTrue(user.check_password("new-password"))

    def test_refuses_to_promote_account_with_different_email(self):
        user = User.objects.create_user(
            username="Habibu",
            email="someone-else@example.com",
            password="their-password",
        )
        _, err = self._run(
            username="Habibu",
            email="ntapalahabibu@gmail.com",
            password="attacker-password",
        )
        user.refresh_from_db()
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertIn("different email", err)

    def test_requires_a_username(self):
        with self.assertRaises(CommandError):
            self._run(username="", email="ntapalahabibu@gmail.com")


class BootstrapSuperuserTests(TestCase):
    def test_does_nothing_without_username(self):
        with patch.dict("os.environ", {}, clear=True):
            bootstrap_superuser()
        self.assertFalse(User.objects.filter(is_superuser=True).exists())

    def test_creates_superuser_from_environment(self):
        env = {
            "SUPERUSER_USERNAME": "Habibu",
            "SUPERUSER_EMAIL": "ntapalahabibu@gmail.com",
            "SUPERUSER_PASSWORD": "env-password",
        }
        with patch.dict("os.environ", env, clear=False):
            bootstrap_superuser()

        user = User.objects.get(username__iexact="Habibu")
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.is_staff)
        self.assertTrue(user.check_password("env-password"))

    def test_creates_account_without_password_when_missing(self):
        env = {
            "SUPERUSER_USERNAME": "Habibu",
            "SUPERUSER_EMAIL": "ntapalahabibu@gmail.com",
        }
        with patch.dict("os.environ", env, clear=False):
            bootstrap_superuser()

        user = User.objects.get(username__iexact="Habibu")
        self.assertTrue(user.is_superuser)
        self.assertFalse(user.has_usable_password())

    def test_promotes_existing_account_and_keeps_password(self):
        User.objects.create_user(
            username="Habibu",
            email="ntapalahabibu@gmail.com",
            password="owner-password",
        )
        env = {
            "SUPERUSER_USERNAME": "Habibu",
            "SUPERUSER_EMAIL": "ntapalahabibu@gmail.com",
            "SUPERUSER_PASSWORD": "env-password",
        }
        with patch.dict("os.environ", env, clear=False):
            bootstrap_superuser()

        user = User.objects.get(username__iexact="Habibu")
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.check_password("owner-password"))
