import re

from django.core.exceptions import ValidationError


def normalize_whatsapp_number(value):
    number = re.sub(r"[\s().-]", "", value)
    if not re.fullmatch(r"\+[1-9]\d{7,14}", number):
        raise ValidationError(
            "Enter a WhatsApp number in international format, such as +257 79 123 456."
        )
    return number
