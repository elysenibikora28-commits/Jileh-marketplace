from django.contrib import admin

from .models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product_name", "unit_price", "quantity")
    can_delete = False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("id", "customer", "owner", "total", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("customer__name", "customer__phone")
    list_editable = ("status",)
    readonly_fields = (
        "customer",
        "owner",
        "shipping_address",
        "total",
        "created_at",
        "updated_at",
    )
    inlines = (OrderItemInline,)

    def has_add_permission(self, request):
        return False
