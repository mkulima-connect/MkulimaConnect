import base64
import io
import logging
from urllib.parse import quote

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.signals import user_login_failed
from django.contrib.auth.views import LoginView as DjangoLoginView
from django.contrib.auth.views import PasswordResetView as DjangoPasswordResetView
from django.shortcuts import render, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django_otp import devices_for_user, user_has_device, verify_token
from django_otp import login as otp_login
from django_otp.plugins.otp_totp.models import TOTPDevice

from .forms import CustomUserCreationForm, LoginForm, PlatformPasswordResetForm, UserUpdateForm
from .mfa_forms import OtpTokenForm
from .models import PlatformTerms, TermsAcceptance
from .terms_forms import PlatformTermsForm, TermsAcceptanceForm


REMEMBER_ME_SESSION_AGE = 60 * 60 * 24 * 30  # 30 days


def _safe_next(request, fallback='dashboards:home'):
    next_url = request.POST.get('next') or request.GET.get('next') or ''
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return next_url
    return reverse(fallback)


logger = logging.getLogger(__name__)


class RememberLoginView(DjangoLoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        response = super().form_valid(form)
        if form.cleaned_data.get("remember_me"):
            self.request.session.set_expiry(REMEMBER_ME_SESSION_AGE)
        else:
            self.request.session.set_expiry(0)  # expire on browser close
        return response


class PlatformPasswordResetView(DjangoPasswordResetView):
    """Password recovery email sent through the active email backend (Brevo)."""

    form_class = PlatformPasswordResetForm
    template_name = "accounts/password_reset_form.html"
    email_template_name = "accounts/password_reset_email.txt"
    subject_template_name = "accounts/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")

    def form_valid(self, form):
        try:
            return super().form_valid(form)
        except Exception:
            logger.exception(
                "Password reset email delivery failed (backend=%s, brevo_api=%s)",
                settings.EMAIL_BACKEND,
                bool(getattr(settings, "BREVO_API_KEY", "")),
            )
            messages.error(
                self.request,
                _("We could not send the password reset email right now. Please try again later."),
            )
            return self.form_invalid(form)


def signup(request):
    terms = PlatformTerms.current()
    if request.method == 'POST':
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            if terms:
                TermsAcceptance.objects.get_or_create(user=user, terms=terms, defaults={'accepted_at': timezone.now()})
            login(
                request,
                user,
                backend="django.contrib.auth.backends.ModelBackend",
            )
            return redirect('dashboards:home')
    else:
        form = CustomUserCreationForm()
    return render(request, 'accounts/signup.html', {'form': form, 'terms': terms})


@login_required
def profile(request):
    return render(request, 'accounts/profile.html')


@login_required
def profile_update(request):
    if request.method == 'POST':
        form = UserUpdateForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, _("Profile updated."))
            return redirect('accounts:profile')
    else:
        form = UserUpdateForm(instance=request.user)
    return render(request, 'accounts/profile_update.html', {'form': form})


@login_required
def accept_terms(request):
    terms = PlatformTerms.current()
    if not terms:
        return redirect(_safe_next(request))

    already = TermsAcceptance.objects.filter(user=request.user, terms=terms).exists()
    if already:
        return redirect(_safe_next(request))

    if request.method == 'POST':
        form = TermsAcceptanceForm(request.POST)
        if form.is_valid():
            TermsAcceptance.objects.get_or_create(
                user=request.user,
                terms=terms,
                defaults={'accepted_at': timezone.now()},
            )
            messages.success(request, _("Thank you. You have accepted the Terms and Conditions."))
            return redirect(_safe_next(request))
    else:
        form = TermsAcceptanceForm()

    return render(request, 'accounts/accept_terms.html', {
        'form': form,
        'terms': terms,
        'next': request.POST.get('next') or request.GET.get('next', ''),
    })


@login_required
def manage_terms(request):
    if not request.user.is_superuser:
        messages.error(request, _("You do not have permission to manage terms."))
        return redirect('dashboards:home')

    current = PlatformTerms.current()
    if request.method == 'POST':
        form = PlatformTermsForm(request.POST)
        if form.is_valid():
            PlatformTerms.objects.filter(is_active=True).update(is_active=False)
            new_terms = form.save(commit=False)
            new_terms.is_active = True
            new_terms.created_by = request.user
            if not new_terms.effective_at:
                new_terms.effective_at = timezone.now()
            new_terms.save()
            messages.success(request, _("Terms and Conditions updated. Users will be asked to accept the new version."))
            return redirect('accounts:manage_terms')
    else:
        form = PlatformTermsForm(initial={
            'body': current.body if current else PlatformTerms.default_body(),
            'effective_at': timezone.now(),
        })

    history = PlatformTerms.objects.order_by('-updated_at', '-id')[:10]
    return render(request, 'accounts/manage_terms.html', {
        'form': form,
        'current_terms': current,
        'history': history,
    })


def _qr_data_url(uri):
    import qrcode

    image = qrcode.make(uri)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def _pending_totp_device(user):
    for device in devices_for_user(user, confirmed=False):
        return device
    return TOTPDevice.objects.create(
        user=user,
        name="Mavuno Digital admin",
        confirmed=False,
    )


def _record_otp_failure(request, user):
    user_login_failed.send(
        sender=__name__,
        credentials={"username": user.get_username()},
        request=request,
    )


@login_required
def admin_2fa_setup(request):
    """Enroll a superuser's authenticator app before admin access is allowed."""
    user = request.user
    if not user.is_superuser:
        messages.error(request, _("You do not have permission to use admin security settings."))
        return redirect("dashboards:home")

    next_url = _safe_next(request, fallback="admin:index")
    if user_has_device(user, confirmed=True):
        verify_url = reverse("accounts:admin_2fa_verify")
        return redirect(f"{verify_url}?next={quote(next_url)}")

    device = _pending_totp_device(user)
    form = OtpTokenForm(request.POST or None)

    if request.method == "POST":
        if "regenerate" in request.POST:
            TOTPDevice.objects.filter(user=user, confirmed=False).delete()
            device = _pending_totp_device(user)
            form = OtpTokenForm()
            messages.info(request, _("A new authentication key was generated. Scan it again."))
        elif form.is_valid():
            verified = verify_token(user, device.persistent_id, form.cleaned_data["otp_token"])
            if verified:
                verified.confirmed = True
                verified.save(update_fields=["confirmed"])
                otp_login(request, verified)
                messages.success(request, _("Two-factor authentication is enabled."))
                return redirect(next_url)
            _record_otp_failure(request, user)
            form.add_error(
                "otp_token",
                _("That code was not valid. Check the time on your device and try again."),
            )

    return render(request, "accounts/admin_2fa_setup.html", {
        "form": form,
        "next": next_url,
        "secret": device.config_url.split("secret=")[1].split("&")[0],
        "qr_data_url": _qr_data_url(device.config_url),
    })


@login_required
def admin_2fa_verify(request):
    """Ask for a TOTP code once per Django admin login session."""
    user = request.user
    if not user.is_superuser:
        messages.error(request, _("You do not have permission to use admin security settings."))
        return redirect("dashboards:home")

    next_url = _safe_next(request, fallback="admin:index")
    devices = list(devices_for_user(user, confirmed=True))
    if not devices:
        setup_url = reverse("accounts:admin_2fa_setup")
        return redirect(f"{setup_url}?next={quote(next_url)}")

    form = OtpTokenForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        token = form.cleaned_data["otp_token"]
        for device in devices:
            verified = verify_token(user, device.persistent_id, token)
            if verified:
                otp_login(request, verified)
                messages.success(request, _("Admin access verified."))
                return redirect(next_url)
        _record_otp_failure(request, user)
        form.add_error("otp_token", _("That code was not valid. Please try again."))

    return render(request, "accounts/admin_2fa_verify.html", {
        "form": form,
        "next": next_url,
        "device_count": len(devices),
    })
