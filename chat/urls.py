from django.urls import path

from . import views

app_name = "chat"

urlpatterns = [
    path("", views.inbox, name="inbox"),
    path("oversight/", views.oversight, name="oversight"),
    path("start/<int:product_id>/", views.start, name="start"),
    path("room/<int:room_id>/", views.room, name="room"),
    path("room/<int:room_id>/message/", views.send_message, name="send_message"),
    path("room/<int:room_id>/offer/", views.create_offer, name="create_offer"),
    path("room/<int:room_id>/offer/<int:offer_id>/accept/", views.accept_offer, name="accept_offer"),
    path("room/<int:room_id>/offer/<int:offer_id>/reject/", views.reject_offer, name="reject_offer"),
    path("room/<int:room_id>/close/", views.close_negotiation, name="close_negotiation"),
    path("room/<int:room_id>/note/", views.update_admin_note, name="update_admin_note"),
]
