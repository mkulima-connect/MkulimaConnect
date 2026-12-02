from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _

from .forms import NotificationForm
from .models import Notification


def _is_admin(user):
    return user.is_authenticated and (user.is_staff or user.is_superuser)


@login_required
def notification_list(request):
    qs = Notification.objects.all()
    user = request.user
    if not _is_admin(user):
        role = getattr(user, "role", "")
        if role == "farmer":
            qs = qs.filter(audience__in=[Notification.AUDIENCE_ALL, Notification.AUDIENCE_FARMERS])
        elif role == "buyer":
            qs = qs.filter(audience__in=[Notification.AUDIENCE_ALL, Notification.AUDIENCE_BUYERS])
        else:
            qs = qs.filter(audience=Notification.AUDIENCE_ALL)

    form = NotificationForm()
    if request.method == "POST":
        if not _is_admin(user):
            messages.error(request, _("You do not have permission to post notifications."))
            return redirect("notifications:list")
        form = NotificationForm(request.POST, request.FILES)
        if form.is_valid():
            notification = form.save(commit=False)
            notification.created_by = user
            notification.save()
            messages.success(request, _("Notification posted."))
            return redirect("notifications:list")

    return render(request, "notifications/notification_list.html", {"notifications": qs, "form": form, "is_admin": _is_admin(user)})
