from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models

from .validators import validate_product_image


def product_image_upload_to(instance, filename):
    extension = Path(filename).suffix.lower()
    return f"products/{uuid4().hex}{extension}"


class Product(models.Model):
    seller = models.ForeignKey(
        "sellers.Seller",
        on_delete=models.PROTECT,
        related_name="products",
    )
    name = models.CharField(max_length=150)
    description = models.CharField(max_length=255)
    category = models.CharField(max_length=100)
    price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    stock = models.PositiveIntegerField(default=0)
    icon = models.CharField(max_length=40, blank=True, default="")
    image = models.ImageField(
        upload_to=product_image_upload_to,
        blank=True,
        validators=[
            FileExtensionValidator(("jpg", "jpeg", "png", "webp")),
            validate_product_image,
        ],
        help_text="Optional JPEG, PNG, or WebP image. Maximum size: 5 MB.",
    )
    city = models.CharField(max_length=100, default="Bujumbura")
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name",)
        constraints = (
            models.CheckConstraint(
                condition=models.Q(price__gt=0),
                name="products_product_price_positive",
            ),
        )

    def __str__(self):
        return self.name
