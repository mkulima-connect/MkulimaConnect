from django.contrib import admin

from .models import Product, Review


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "farmer",
        "price",
        "unit",
        "min_order_quantity",
        "quantity",
        "grade",
        "location",
        "sold",
        "created_at",
    )
    list_filter = ("unit", "grade", "sold", "location", "category", "created_at")
    search_fields = ("name", "description", "location", "farmer__username", "farmer__business_name", "category")
    list_select_related = ("farmer",)


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("product", "user", "rating", "comment", "created_at")
    list_filter = ("rating", "created_at")
    search_fields = ("product__name", "user__username", "comment")
    list_select_related = ("product", "user")
