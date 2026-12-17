from PIL import Image, UnidentifiedImageError
from django.core.exceptions import ValidationError

MAX_PRODUCT_IMAGE_BYTES = 5 * 1024 * 1024
MAX_PRODUCT_IMAGE_PIXELS = 25_000_000
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}


def validate_product_image(image):
    if not image:
        return
    if image.size > MAX_PRODUCT_IMAGE_BYTES:
        raise ValidationError("Product photos must be 5 MB or smaller.")

    try:
        image.seek(0)
        with Image.open(image) as photo:
            if photo.format not in ALLOWED_IMAGE_FORMATS:
                raise ValidationError("Upload a JPEG, PNG, or WebP photo.")
            if photo.width * photo.height > MAX_PRODUCT_IMAGE_PIXELS:
                raise ValidationError(
                    "Product photos must be 25 megapixels or smaller."
                )
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValidationError("Upload a valid JPEG, PNG, or WebP photo.") from error
    finally:
        image.seek(0)
