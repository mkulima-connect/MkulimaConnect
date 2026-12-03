from .models import Notification


def unread_notifications(request):
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {"unread_notification_count": 0}
    count = Notification.objects.filter(recipient=user, read_at__isnull=True).count()
    return {"unread_notification_count": count}
