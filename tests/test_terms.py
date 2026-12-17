from django.urls import reverse
from django.contrib.auth import get_user_model

from accounts.models import PlatformTerms, TermsAcceptance
from tests import ModelTestMixin

User = get_user_model()


class TermsAcceptanceTests(ModelTestMixin):
    def test_login_redirects_to_terms_until_accepted(self):
        user = User.objects.create_user(username="termsuser", password="pass12345", role="buyer")
        # no terms acceptance created
        logged_in = self.client.login(username="termsuser", password="pass12345")
        self.assertTrue(logged_in)
        res = self.client.get(reverse("dashboards:buyer"), follow=False)
        self.assertEqual(res.status_code, 302)
        self.assertIn(reverse("accounts:accept_terms"), res.url)

    def test_user_can_accept_terms_and_continue(self):
        user = User.objects.create_user(username="acceptuser", password="pass12345", role="buyer")
        self.client.login(username="acceptuser", password="pass12345")
        terms = PlatformTerms.current()
        res = self.client.post(reverse("accounts:accept_terms"), {"accept": "on", "next": reverse("dashboards:buyer")})
        self.assertEqual(res.status_code, 302)
        self.assertEqual(res.url, reverse("dashboards:buyer"))
        self.assertTrue(TermsAcceptance.objects.filter(user=user, terms=terms).exists())

        dash = self.client.get(reverse("dashboards:buyer"))
        self.assertEqual(dash.status_code, 200)

    def test_new_terms_version_requires_reacceptance(self):
        user = User.objects.create_user(username="reaccept", password="pass12345", role="buyer")
        self.client.login(username="reaccept", password="pass12345")
        terms = PlatformTerms.current()
        self.client.post(reverse("accounts:accept_terms"), {"accept": "on"})
        self.assertTrue(TermsAcceptance.objects.filter(user=user, terms=terms).exists())

        PlatformTerms.objects.create(body="New terms v2", is_active=True)
        res = self.client.get(reverse("dashboards:buyer"), follow=False)
        self.assertEqual(res.status_code, 302)
        self.assertIn(reverse("accounts:accept_terms"), res.url)

    def test_admin_can_update_terms(self):
        admin = User.objects.create_superuser(username="termsadmin", password="pass12345", email="a@example.com")
        self.accept_current_terms(admin)
        self.client.force_login(admin)
        res = self.client.post(reverse("accounts:manage_terms"), {
            "body": "Updated Mavuno Digital terms",
            "effective_at": "2026-12-16T12:00",
        })
        self.assertEqual(res.status_code, 302)
        current = PlatformTerms.current()
        self.assertEqual(current.body, "Updated Mavuno Digital terms")
        self.assertTrue(current.is_active)

    def test_non_admin_cannot_manage_terms(self):
        user = self.create_user("normal", role="buyer")
        self.client.force_login(user)
        res = self.client.get(reverse("accounts:manage_terms"))
        self.assertEqual(res.status_code, 302)
