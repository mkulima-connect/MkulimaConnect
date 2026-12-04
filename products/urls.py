from django.urls import path
from . import views

app_name = 'products'

urlpatterns = [
    path('', views.product_list, name='product_list'),
    path('create/', views.product_create, name='product_create'),
    path('suppliers/<int:pk>/', views.supplier_detail, name='supplier_detail'),
    path('suppliers/<int:pk>/favorite/', views.toggle_favorite, name='toggle_favorite'),
    path('market-prices/', views.market_prices, name='market_prices'),
    path('<int:pk>/', views.product_detail, name='product_detail'),
]
