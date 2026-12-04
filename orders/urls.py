from django.urls import path
from . import views

app_name = "orders"

urlpatterns = [
    path("", views.order_list, name="order_list"),
    path("digest/", views.order_digest, name="order_digest"),
    path("place/<int:pk>/", views.place_order, name="place_order"),
    path("<int:order_id>/", views.order_detail, name="order_detail"),
    path("<int:order_id>/cancel/", views.cancel_order, name="cancel_order"),
    path("<int:order_id>/reorder/", views.reorder, name="reorder"),
    path("<int:order_id>/decline/", views.decline_order, name="decline_order"),
    path("<int:order_id>/complete/", views.complete_order, name="complete_order"),
    path("<int:order_id>/fulfilment/", views.update_fulfilment, name="update_fulfilment"),
]
