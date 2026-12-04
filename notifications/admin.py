from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("title", "recipient", "audience", "region", "is_read", "created_by", "created_at")
    list_filter = ("audience", "region", "read_at", "created_at")
    search_fields = ("title", "message", "region", "recipient__username")

    @admin.display(boolean=True, description="read")
    def is_read(self, obj):
        return obj.read_at is not None
