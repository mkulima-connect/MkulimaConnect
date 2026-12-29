from django.conf import settings
from django.test import SimpleTestCase


class I18nTests(SimpleTestCase):
    def test_landing_has_language_switcher(self):
        res = self.client.get("/")
        self.assertContains(res, 'name="language"')
        self.assertContains(res, 'action="/i18n/setlang/"')

    def test_selector_shows_sw_then_en_with_sw_selected_by_default(self):
        res = self.client.get("/")
        self.assertContains(res, '<option value="sw" selected>SW</option>')
        self.assertContains(res, '<option value="en">EN</option>')
        content = res.content.decode("utf-8")
        self.assertLess(content.index('<option value="sw"'), content.index('<option value="en"'))

    def test_default_language_is_kiswahili(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get("Content-Language"), "sw")
        self.assertContains(res, '<html lang="sw">')
        self.assertContains(res, "Soko la kibiashara la kilimo")
        self.assertContains(res, "Jisajili")
        self.assertContains(res, "Ingia")

    def test_kiswahili_default_ignores_english_browser_header(self):
        res = self.client.get("/", HTTP_ACCEPT_LANGUAGE="en-US,en;q=0.9")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get("Content-Language"), "sw")
        self.assertContains(res, "Soko la kibiashara la kilimo")
        self.assertContains(res, "Jisajili")

    def test_switch_to_swahili(self):
        self.client.post("/i18n/setlang/", {"language": "en", "next": "/"})
        res = self.client.post("/i18n/setlang/", {"language": "sw", "next": "/"}, follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get("Content-Language"), "sw")
        self.assertContains(res, "Karibu Mavuno Digital")
        self.assertContains(res, "Jisajili")
        self.assertEqual(self.client.cookies[settings.LANGUAGE_COOKIE_NAME].value, "sw")

    def test_english_second_language_switch_and_persist(self):
        res = self.client.post("/i18n/setlang/", {"language": "en", "next": "/"}, follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get("Content-Language"), "en")
        self.assertContains(res, '<html lang="en">')
        self.assertContains(res, "Welcome to Mavuno Digital")
        self.assertContains(res, "Sign Up")
        self.assertContains(res, "Log In")
        self.assertContains(res, '<option value="sw">SW</option>')
        self.assertContains(res, '<option value="en" selected>EN</option>')
        cookie = self.client.cookies[settings.LANGUAGE_COOKIE_NAME]
        self.assertEqual(cookie.value, "en")
        self.assertTrue(int(cookie["max-age"]) > 0)

        res2 = self.client.get("/", HTTP_ACCEPT_LANGUAGE="sw")
        self.assertContains(res2, "Welcome to Mavuno Digital")
        self.assertContains(res2, "Sign Up")

    def test_login_page_defaults_to_kiswahili_and_switches_to_english(self):
        res = self.client.get("/accounts/login/", HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(res, "Karibu tena")
        self.assertContains(res, "Umesahau nenosiri?")

        self.client.post("/i18n/setlang/", {"language": "en", "next": "/accounts/login/"})
        res2 = self.client.get("/accounts/login/")
        self.assertContains(res2, "Welcome back")
        self.assertContains(res2, "Forgot password?")
        self.assertContains(res2, '<html lang="en">')

    def test_invalid_cookie_falls_back_to_kiswahili(self):
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "fr"
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get("Content-Language"), "sw")
        self.assertContains(res, "Jisajili")
