from django.test import SimpleTestCase
from django.urls import reverse


class LandingTests(SimpleTestCase):
    def test_root_is_signup_landing(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Jisajili")
        self.assertNotContains(response, "No products yet.")
        self.assertNotContains(response, ">Products<")

    def test_landing_url_name(self):
        self.assertEqual(reverse("landing"), "/")

    def test_logo_is_not_clickable(self):
        response = self.client.get("/")
        self.assertContains(response, '<span class="brand"')
        self.assertNotContains(response, '<a class="brand"')

    def test_landing_page_has_signup_and_login_for_anonymous(self):
        res = self.client.get("/")
        self.assertContains(res, 'href="/accounts/signup/"')
        self.assertContains(res, "Jisajili")
        self.assertContains(res, 'href="/accounts/login/"')
        self.assertContains(res, "Ingia")
        self.assertNotContains(res, 'href="/orders/"')
        self.assertNotContains(res, 'href="/payments/"')
        self.assertNotContains(res, 'href="/subscriptions/"')
        self.assertNotContains(res, 'href="/notifications/"')
        self.assertNotContains(res, 'href="/accounts/profile/"')
        self.assertNotContains(res, 'href="/products/create/"')

    def test_landing_page_b2b_sections_default_swahili_and_english_second(self):
        res = self.client.get("/")
        self.assertContains(res, "Soko la kibiashara la kilimo")
        self.assertContains(res, "Inavyofanya kazi")
        self.assertContains(res, "Jukwaa moja kwa wakulima na wanunuzi")

        self.client.post("/i18n/setlang/", {"language": "en", "next": "/"})
        res_en = self.client.get("/")
        self.assertContains(res_en, "Professional agribusiness marketplace")
        self.assertContains(res_en, "How it works")
        self.assertContains(res_en, "One platform for farmers and buyers")
        self.assertContains(res_en, "Sign Up")
        self.assertContains(res_en, "Log In")

    def test_landing_page_swahili_render(self):
        self.client.post("/i18n/setlang/", {"language": "en", "next": "/"})
        self.client.post("/i18n/setlang/", {"language": "sw", "next": "/"})
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Soko la kibiashara la kilimo")
        self.assertContains(res, "Inavyofanya kazi")
