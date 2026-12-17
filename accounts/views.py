from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _

from .forms import CustomUserCreationForm, UserUpdateForm
from .models import PlatformTerms, TermsAcceptance
from .terms_forms import PlatformTermsForm, TermsAcceptanceForm


def _safe_next(request, fallback='dashboards:home'):
    next_url = request.POST.get('next') or request.GET.get('next') or ''
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return next_url
    return reverse(fallback)


def signup(request):
    terms = PlatformTerms.current()
    if request.method == 'POST':
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            if terms:
                TermsAcceptance.objects.get_or_create(user=user, terms=terms, defaults={'accepted_at': timezone.now()})
            login(request, user)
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
