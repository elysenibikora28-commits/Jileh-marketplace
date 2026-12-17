from django.contrib import admin
from django.utils.html import format_html

from .models import Product


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "image_preview",
        "name",
        "seller",
        "category",
        "price",
        "stock",
        "active",
    )
    list_filter = ("active", "category", "seller")
    search_fields = ("name", "description", "seller__shop_name")
    list_editable = ("price", "stock", "active")
    readonly_fields = ("image_preview", "created_at", "updated_at")

    @admin.display(description="Photo")
    def image_preview(self, product):
        if not product.image:
            return "No photo"
        return format_html(
            '<img src="{}" alt="" style="max-width: 96px; max-height: 64px; object-fit: cover;">',
            product.image.url,
        )
