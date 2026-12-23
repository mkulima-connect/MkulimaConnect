import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .forms import NotificationForm
from .models import Notification
from .services import email_notification, visible_notifications

logger = logging.getLogger(__name__)


def _is_admin(user):
    return user.is_authenticated and (user.is_staff or user.is_superuser)


@login_required
def notification_list(request):
    qs = visible_notifications(request.user)

    form = NotificationForm()
    if request.method == "POST":
        if not _is_admin(request.user):
            messages.error(request, _("You do not have permission to post notifications."))
            return redirect("notifications:list")
        form = NotificationForm(request.POST, request.FILES)
        if form.is_valid():
            notification = form.save(commit=False)
            notification.created_by = request.user
            notification.save()
            messages.success(request, _("Notification posted."))
            return redirect("notifications:list")

    notifications = list(qs)
    if request.method == "GET":
        Notification.objects.filter(recipient=request.user, read_at__isnull=True).update(
            read_at=timezone.now()
        )

    return render(
        request,
        "notifications/notification_list.html",
        {
            "notifications": notifications,
            "form": form,
            "is_admin": _is_admin(request.user),
            "is_superuser": request.user.is_superuser,
        },
    )


@login_required
@require_POST
def notification_delete(request, pk):
    if not _is_admin(request.user):
        messages.error(request, _("You do not have permission to remove notifications."))
        return redirect("notifications:list")

    notification = get_object_or_404(Notification, pk=pk)
    notification.delete()
    messages.success(request, _("Notification removed."))
    return redirect("notifications:list")


@login_required
@require_POST
def notification_email(request, pk):
    if not request.user.is_superuser:
        messages.error(request, _("You do not have permission to email users."))
        return redirect("notifications:list")

    notification = get_object_or_404(Notification, pk=pk)
    if notification.emailed_at:
        messages.info(request, _("This notification was already emailed to users."))
        return redirect("notifications:list")

    try:
        delivered = email_notification(notification)
    except Exception as exc:
        logger.exception(
            "Notification email delivery failed for %s (backend=%s host=%s port=%s user=%s from=%s tls=%s ssl=%s brevo_api=%s webhook=%s)",
            notification.pk,
            settings.EMAIL_BACKEND,
            settings.EMAIL_HOST,
            settings.EMAIL_PORT,
            settings.EMAIL_HOST_USER,
            settings.DEFAULT_FROM_EMAIL,
            settings.EMAIL_USE_TLS,
            settings.EMAIL_USE_SSL,
            bool(getattr(settings, "BREVO_API_KEY", "")),
            bool(settings.EMAIL_WEBHOOK_URL),
        )
        detail = f"{type(exc).__name__}: {exc}".strip()[:240]
        messages.error(
            request,
            _("Email delivery failed: %(detail)s") % {"detail": detail},
        )
        return redirect("notifications:list")

    if not delivered:
        messages.error(request, _("No users with an email address match this notification."))
        return redirect("notifications:list")

    notification.emailed_at = timezone.now()
    notification.emailed_count = delivered
    notification.save(update_fields=["emailed_at", "emailed_count"])
    messages.success(
        request,
        _("Emailed this notification to %(count)s users.") % {"count": delivered},
    )
    return redirect("notifications:list")
