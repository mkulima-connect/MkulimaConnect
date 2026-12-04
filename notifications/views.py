from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _

from .forms import NotificationForm
from .models import Notification


def _is_admin(user):
    return user.is_authenticated and (user.is_staff or user.is_superuser)


def _audiences_for(role):
    if role == "farmer":
        return [Notification.AUDIENCE_ALL, Notification.AUDIENCE_FARMERS]
    if role == "buyer":
        return [Notification.AUDIENCE_ALL, Notification.AUDIENCE_BUYERS]
    return [Notification.AUDIENCE_ALL]


def _visible_notifications(user):
    if _is_admin(user):
        return Notification.objects.all()
    audiences = _audiences_for(getattr(user, "role", ""))
    region = (getattr(user, "region", "") or "").strip()
    broadcast = Q(recipient__isnull=True, audience__in=audiences) & (
        Q(region="") | Q(region__iexact=region)
    )
    return Notification.objects.filter(Q(recipient=user) | broadcast).distinct()


@login_required
def notification_list(request):
    qs = _visible_notifications(request.user)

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
        {"notifications": notifications, "form": form, "is_admin": _is_admin(request.user)},
    )
