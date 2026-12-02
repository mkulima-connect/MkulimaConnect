from django.urls import path

from . import views

app_name = "dashboards"

urlpatterns = [
    path("", views.home, name="home"),
    path("farmer/", views.farmer_dashboard, name="farmer"),
    path("buyer/", views.buyer_dashboard, name="buyer"),
    path("admin/", views.admin_dashboard, name="admin"),
]
