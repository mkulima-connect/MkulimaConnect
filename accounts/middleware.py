from django.conf import settings
from django.middleware.locale import LocaleMiddleware
from django.shortcuts import redirect
from django.urls import resolve, reverse
from django.utils import translation
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import check_for_language

from .models import PlatformTerms, TermsAcceptance


class DefaultLocaleMiddleware(LocaleMiddleware):
    """Use Kiswahili by default unless the user explicitly picked a language.

    Browser Accept-Language headers (commonly English) are ignored so first-time
    visitors always land on Kiswahili. Choosing SW or EN in the selector stores
    a language cookie via Django's set_language view, which is honored here.
    """

    def process_request(self, request):
        lang_code = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME)
        allowed = {code for code, _label in settings.LANGUAGES}
        if lang_code and lang_code in allowed and check_for_language(lang_code):
            language = lang_code
        else:
            language = settings.LANGUAGE_CODE
        translation.activate(language)
        request.LANGUAGE_CODE = translation.get_language()


EXEMPT_PREFIXES = (
    '/static/',
    '/media/',
    '/i18n/',
)

EXEMPT_URL_NAMES = {
    'accounts:login',
    'accounts:logout',
    'accounts:signup',
    'accounts:accept_terms',
}

EXEMPT_PATHS = {
    '/favicon.ico',
}


class TermsAcceptanceMiddleware:
    """Require authenticated users to accept the current terms before using the platform."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, 'user', None)
        if not user or not user.is_authenticated:
            return self.get_response(request)

        path = request.path or '/'
        if path in EXEMPT_PATHS or path.startswith(EXEMPT_PREFIXES):
            return self.get_response(request)

        try:
            match = resolve(path)
            view_name = f"{match.namespace}:{match.url_name}" if match.namespace else (match.url_name or '')
        except Exception:
            view_name = ''

        if view_name in EXEMPT_URL_NAMES:
            return self.get_response(request)

        terms = PlatformTerms.current()
        if not terms:
            return self.get_response(request)

        accepted = TermsAcceptance.objects.filter(user=user, terms=terms).exists()
        request.current_terms = terms
        request.terms_accepted = accepted
        if accepted:
            return self.get_response(request)

        accept_url = reverse('accounts:accept_terms')
        if path == accept_url:
            return self.get_response(request)

        next_url = request.get_full_path()
        if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
            next_url = reverse('dashboards:home')
        return redirect(f"{accept_url}?next={next_url}")
