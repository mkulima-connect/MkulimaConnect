from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import User, Profile


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    fieldsets = BaseUserAdmin.fieldsets + (
        ('B2B profile', {'fields': ('role', 'business_name', 'business_type', 'contact_person', 'registration_number', 'region', 'location', 'phone_number')}),
        ('Farm details', {'fields': ('bio', 'crops_grown', 'favorite_crops', 'farm_size', 'profile_picture')}),
        ('Verification', {'fields': ('verification_document', 'is_verified')}),
    )
    list_display = ('username', 'email', 'role', 'business_name', 'is_verified', 'is_staff', 'is_active')
    list_filter = ('role', 'business_type', 'is_verified', 'is_staff', 'is_active')


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user',)
