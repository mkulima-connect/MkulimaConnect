from django.urls import reverse
from django.contrib.auth import get_user_model
from tests import ModelTestMixin

User = get_user_model()


class AccountsTests(ModelTestMixin):
    def test_signup_creates_user(self):
        res = self.client.post(reverse("accounts:signup"), {
            "username": "newbuyer",
            "email": "newbuyer@example.com",
            "role": "buyer",
            "password1": "StrongPass123!",
            "password2": "StrongPass123!",
            "accept_terms": "on",
        })
        self.assertEqual(res.status_code, 302)
        self.assertTrue(User.objects.filter(username="newbuyer").exists())

    def test_signup_stores_business_profile_fields(self):
        res = self.client.post(reverse("accounts:signup"), {
            "username": "newfarmer",
            "email": "newfarmer@example.com",
            "role": "farmer",
            "business_type": "cooperative",
            "password1": "StrongPass123!",
            "password2": "StrongPass123!",
            "accept_terms": "on",
        })
        self.assertEqual(res.status_code, 302)
        user = User.objects.get(username="newfarmer")
        self.assertEqual(user.business_type, "cooperative")

    def test_profile_requires_login(self):
        res = self.client.get(reverse("accounts:profile"))
        self.assertEqual(res.status_code, 302)
        self.assertIn("/accounts/login/", res.url)

    def test_login_remember_me_sets_long_session(self):
        self.create_user("remembered", password="StrongPass123!")
        res = self.client.post(reverse("accounts:login"), {
            "username": "remembered",
            "password": "StrongPass123!",
            "remember_me": "on",
        })
        self.assertEqual(res.status_code, 302)
        self.assertGreaterEqual(self.client.session.get_expiry_age(), 60 * 60 * 24 * 29)

    def test_login_without_remember_me_expires_on_browser_close(self):
        self.create_user("shortsession", password="StrongPass123!")
        res = self.client.post(reverse("accounts:login"), {
            "username": "shortsession",
            "password": "StrongPass123!",
        })
        self.assertEqual(res.status_code, 302)
        self.assertTrue(self.client.session.get_expire_at_browser_close())

    def test_profile_update_hides_farmer_only_fields(self):
        user = self.create_user("profilebuyer", role="buyer")
        self.client.force_login(user)
        res = self.client.get(reverse("accounts:profile_update"))
        self.assertEqual(res.status_code, 200)
        self.assertNotContains(res, 'name="crops_grown"')
        self.assertNotContains(res, 'name="farm_size"')
        self.assertNotContains(res, "Crops Grown")
        self.assertNotContains(res, "Farm Size")
