from django.urls import path

from . import views

app_name = "dashboards"

urlpatterns = [
    path("", views.home, name="home"),
    path("farmer/", views.farmer_dashboard, name="farmer"),
    path("buyer/", views.buyer_dashboard, name="buyer"),
    path("admin/", views.admin_dashboard, name="admin"),
    path("reports/", views.reports, name="reports"),
    path("reports/orders.csv", views.order_report_csv, name="order_report_csv"),
    path("security/", views.security_attempts, name="security_attempts"),
]
