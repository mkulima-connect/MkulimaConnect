from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .forms import NotificationForm
from .models import Notification
from .services import visible_notifications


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
        {"notifications": notifications, "form": form, "is_admin": _is_admin(request.user)},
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
