from django.urls import path
from . import views

app_name = 'products'

urlpatterns = [
    path('', views.product_list, name='product_list'),
    path('create/', views.product_create, name='product_create'),
    path('suppliers/<int:pk>/', views.supplier_detail, name='supplier_detail'),
    path('<int:pk>/', views.product_detail, name='product_detail'),
]
