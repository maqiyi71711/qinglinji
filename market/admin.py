from django.contrib import admin

from django.db import transaction
from django.db.models import Subquery
from django.utils import timezone
from orders.models import Order
from .models import Product


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("title", "seller", "price", "category", "campus", "status", "created_at")
    list_filter = ("category", "status", "campus")
    search_fields = ("title", "description", "seller__username")
    list_select_related = ("seller",)
    readonly_fields = tuple(field.name for field in Product._meta.fields)
    actions = ("safe_off_shelf",)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        # Keep the guarded changelist action, but reject object form POSTs.
        # Even a readonly ModelForm would otherwise save a stale Product instance.
        return obj is None and super().has_change_permission(request, obj)

    @admin.action(description="安全下架所选在售商品", permissions=["change"])
    def safe_off_shelf(self, request, queryset):
        active_products = Order.objects.filter(status__in=("PENDING", "CONFIRMED")).values("product_id")
        with transaction.atomic():
            count = queryset.filter(status="ON_SALE").exclude(
                pk__in=Subquery(active_products),
            ).update(status="OFF_SHELF", updated_at=timezone.now())
        self.message_user(request, f"已安全下架 {count} 件商品；非在售或存在进行中订单的商品保持原状。")
