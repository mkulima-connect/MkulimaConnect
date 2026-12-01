from django.test import SimpleTestCase


class I18nTests(SimpleTestCase):
    def test_landing_has_language_switcher(self):
        res = self.client.get("/")
        self.assertContains(res, 'name="language"')
        self.assertContains(res, 'action="/i18n/setlang/"')

    def test_switch_to_swahili(self):
        res = self.client.post("/i18n/setlang/", {"language": "sw", "next": "/"}, follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Karibu MkulimaConnect")
        self.assertContains(res, "Jisajili")

    def test_switch_back_to_english(self):
        self.client.post("/i18n/setlang/", {"language": "sw", "next": "/"})
        res = self.client.post("/i18n/setlang/", {"language": "en", "next": "/"}, follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Welcome to MkulimaConnect")
