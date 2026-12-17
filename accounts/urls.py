from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

app_name = 'accounts'

urlpatterns = [
    path('signup/', views.signup, name='signup'),
    path('login/', auth_views.LoginView.as_view(template_name='accounts/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('profile/', views.profile, name='profile'),
    path('profile/update/', views.profile_update, name='profile_update'),
    path('terms/accept/', views.accept_terms, name='accept_terms'),
    path('terms/manage/', views.manage_terms, name='manage_terms'),
    path('security/2fa/setup/', views.admin_2fa_setup, name='admin_2fa_setup'),
    path('security/2fa/verify/', views.admin_2fa_verify, name='admin_2fa_verify'),
]
