from django.contrib import admin

from .models import Order, Review


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("id", "product", "buyer", "seller", "total_price", "meetup_time", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("=id", "product__title", "product__seller__username", "buyer__username", "meetup_location")
    list_select_related = ("product__seller", "buyer")
    readonly_fields = tuple(field.name for field in Order._meta.fields)
    actions = None
    date_hierarchy = "created_at"

    @admin.display(description="卖家", ordering="product__seller__username")
    def seller(self, obj):
        return obj.product.seller

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False



@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("id", "order", "author", "recipient", "stars", "hidden")
    list_filter = ("hidden", "stars")
    readonly_fields = ("order", "author", "recipient", "stars", "body", "created_at")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
