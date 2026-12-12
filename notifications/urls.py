from django.urls import path

from . import views

app_name = "notifications"

urlpatterns = [
    path("", views.notification_list, name="list"),
    path("<int:pk>/delete/", views.notification_delete, name="delete"),
    path("<int:pk>/email/", views.notification_email, name="email"),
]
