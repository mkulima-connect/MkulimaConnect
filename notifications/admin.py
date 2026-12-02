from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("title", "audience", "created_by", "created_at")
    list_filter = ("audience", "created_at")
    search_fields = ("title", "message")
