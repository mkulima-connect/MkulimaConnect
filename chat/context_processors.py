from django.db.models import Q

from .models import ChatRoom


def unread_negotiations(request):
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated or user.is_staff or user.is_superuser:
        return {"unread_negotiation_count": 0}

    rooms = ChatRoom.objects.filter(Q(buyer=user) | Q(farmer=user))
    count = sum(room.unread_message_count(user) for room in rooms)
    return {"unread_negotiation_count": count}
