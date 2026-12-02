from django.contrib import admin

from .models import ChatRoom, Message, NegotiationOffer


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0
    readonly_fields = ("sender", "content", "timestamp")
    can_delete = False


@admin.register(ChatRoom)
class ChatRoomAdmin(admin.ModelAdmin):
    list_display = ("__str__", "product", "buyer", "farmer", "status", "agreed_price", "agreed_quantity", "updated_at")
    list_filter = ("status", "created_at", "updated_at")
    search_fields = (
        "name",
        "product__name",
        "buyer__username",
        "buyer__business_name",
        "farmer__username",
        "farmer__business_name",
    )
    readonly_fields = ("name", "created_at", "updated_at", "order")
    inlines = [MessageInline]


@admin.register(NegotiationOffer)
class NegotiationOfferAdmin(admin.ModelAdmin):
    list_display = ("room", "proposed_by", "unit_price", "quantity", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("room__product__name", "proposed_by__username", "note")


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("chat_room", "sender", "content", "timestamp")
    list_filter = ("timestamp",)
    search_fields = ("sender__username", "content", "chat_room__product__name")
