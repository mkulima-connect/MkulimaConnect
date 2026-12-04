from django.contrib import admin

from .models import FavoriteSupplier, Product, Review, SavedSearch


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


@admin.register(FavoriteSupplier)
class FavoriteSupplierAdmin(admin.ModelAdmin):
    list_display = ("buyer", "supplier", "created_at")
    search_fields = ("buyer__username", "buyer__business_name", "supplier__username", "supplier__business_name")
    list_select_related = ("buyer", "supplier")


@admin.register(SavedSearch)
class SavedSearchAdmin(admin.ModelAdmin):
    list_display = ("buyer", "query", "category", "location", "unit", "last_matched_at", "created_at")
    list_filter = ("unit", "category")
    search_fields = ("buyer__username", "buyer__business_name", "query", "location")
    list_select_related = ("buyer",)
