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
            "business_name": "Dodoma Growers Cooperative",
            "business_type": "cooperative",
            "password1": "StrongPass123!",
            "password2": "StrongPass123!",
            "accept_terms": "on",
        })
        self.assertEqual(res.status_code, 302)
        user = User.objects.get(username="newfarmer")
        self.assertEqual(user.business_name, "Dodoma Growers Cooperative")
        self.assertEqual(user.business_type, "cooperative")

    def test_profile_requires_login(self):
        res = self.client.get(reverse("accounts:profile"))
        self.assertEqual(res.status_code, 302)
        self.assertIn("/accounts/login/", res.url)
