import json

from asgiref.sync import async_to_sync
from channels.generic.websocket import WebsocketConsumer
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied

from . import services
from .models import ChatRoom


class ChatConsumer(WebsocketConsumer):
    def connect(self):
        user = self.scope.get("user")
        if isinstance(user, AnonymousUser) or not user.is_authenticated:
            self.close()
            return

        self.room_name = self.scope["url_route"]["kwargs"]["room_name"]
        try:
            room = ChatRoom.objects.select_related("buyer", "farmer").get(name=self.room_name)
        except ChatRoom.DoesNotExist:
            self.close()
            return

        if not room.can_access(user):
            self.close()
            return

        self.room_id = room.pk
        self.room_group_name = f"chat_{self.room_name}"
        async_to_sync(self.channel_layer.group_add)(self.room_group_name, self.channel_name)
        self.accept()

    def disconnect(self, close_code):
        if hasattr(self, "room_group_name"):
            async_to_sync(self.channel_layer.group_discard)(self.room_group_name, self.channel_name)

    def receive(self, text_data=None, bytes_data=None):
        user = self.scope.get("user")
        if not user or not user.is_authenticated or not text_data:
            return
        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            return
        content = (data.get("message") or "").strip()
        if not content:
            return

        try:
            room = ChatRoom.objects.get(pk=self.room_id)
            message = services.send_message(room, user, content)
        except (ChatRoom.DoesNotExist, services.NegotiationError, PermissionDenied):
            return

        async_to_sync(self.channel_layer.group_send)(
            self.room_group_name,
            {
                "type": "chat_message",
                "message": message.content,
                "sender": message.sender.username,
                "timestamp": message.timestamp.strftime("%H:%M"),
            },
        )

    def chat_message(self, event):
        self.send(
            text_data=json.dumps(
                {
                    "message": event["message"],
                    "sender": event["sender"],
                    "timestamp": event["timestamp"],
                }
            )
        )
