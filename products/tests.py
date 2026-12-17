from decimal import Decimal

from django.db import IntegrityError, transaction
from django.test import TestCase

from products.models import Product
from sellers.models import Seller


class ProductIntegrityTests(TestCase):
    def test_product_price_must_be_positive(self):
        seller = Seller.objects.create(
            shop_name="Price Check Shop",
            phone="+257111222",
            category="Other",
            business_location="Bujumbura",
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Product.objects.create(
                    seller=seller,
                    name="Invalid priced product",
                    description="A product with an invalid price",
                    category="Other",
                    price=Decimal("0"),
                    stock=1,
                )
