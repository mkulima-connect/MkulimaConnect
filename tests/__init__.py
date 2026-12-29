from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

User = get_user_model()


# Platform default is Kiswahili; feature tests asserting English labels run in English.
@override_settings(LANGUAGE_CODE="en")
class ModelTestMixin(TestCase):
    def setUp(self):
        super().setUp()
        original_force_login = self.client.force_login

        def _force_login(user, backend=None):
            self.accept_current_terms(user)
            if backend is None:
                return original_force_login(user)
            return original_force_login(user, backend=backend)

        self.client.force_login = _force_login

    def accept_current_terms(self, user):
        from accounts.models import PlatformTerms, TermsAcceptance

        terms = PlatformTerms.current()
        if terms and getattr(user, "is_authenticated", False):
            TermsAcceptance.objects.get_or_create(user=user, terms=terms)

    def create_user(self, username="user", role="buyer", password="pass12345"):
        user = User.objects.create_user(username=username, password=password, role=role, email=f"{username}@example.com")
        self.accept_current_terms(user)
        return user
