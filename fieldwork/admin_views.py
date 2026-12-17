from decimal import Decimal

from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Sum
from django.shortcuts import render

from accounts.models import Customer, WhatsAppVerification
from orders.models import Order
from products.models import Product
from sellers.models import Seller


@staff_member_required
def admin_dashboard(request):
    delivered_total = Order.objects.filter(
        status=Order.Status.DELIVERED
    ).aggregate(total=Sum("total"))["total"] or Decimal("0")
    context = admin.site.each_context(request)
    context.update(
        {
            "title": "Marketplace overview",
            "customer_count": Customer.objects.count(),
            "seller_count": Seller.objects.count(),
            "pending_seller_count": Seller.objects.filter(
                status=Seller.Status.PENDING
            ).count(),
            "product_count": Product.objects.count(),
            "active_product_count": Product.objects.filter(active=True).count(),
            "order_count": Order.objects.count(),
            "pending_order_count": Order.objects.filter(
                status=Order.Status.PENDING
            ).count(),
            "delivered_total": delivered_total,
            "pending_phone_count": WhatsAppVerification.objects.count(),
            "recent_orders": Order.objects.select_related(
                "customer",
                "owner",
            )[:6],
            "pending_sellers": Seller.objects.filter(
                status=Seller.Status.PENDING
            ).select_related("user")[:5],
        }
    )
    return render(request, "admin/dashboard.html", context)
