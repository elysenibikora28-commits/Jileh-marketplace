import json
import math
import secrets
from datetime import timedelta
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import EmailMessage
from django.utils import timezone

from .models import EmailVerification, WhatsAppVerification

CODE_LENGTH = 6
CODE_LIFETIME = timedelta(minutes=10)
RESEND_COOLDOWN = timedelta(seconds=30)
RESEND_WINDOW = timedelta(days=1)
MAX_ATTEMPTS = 5
MAX_RESENDS = 5


class EmailVerificationDeliveryError(Exception):
    pass


class WhatsAppDeliveryError(Exception):
    pass


class VerificationRateLimitError(Exception):
    pass


def resend_wait_seconds(verification, now=None):
    now = now or timezone.now()
    remaining = RESEND_COOLDOWN.total_seconds() - (
        now - verification.sent_at
    ).total_seconds()
    return max(0, math.ceil(remaining))


def _send_code(user, code):
    body = (
        f"Hello {user.first_name},\n\n"
        f"Your verification code is {code}.\n"
        "It expires in 10 minutes. Do not share this code with anyone.\n\n"
        "If you did not request this account, you can ignore this email."
    )
    api_key = settings.RESEND_API_KEY
    from_address = settings.EMAIL_FROM_ADDRESS

    if not api_key or not from_address:
        if settings.DEBUG:
            message = EmailMessage(
                subject="Your Jileh Marketplace verification code",
                body=body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[user.email],
            )
            try:
                sent = message.send(fail_silently=False)
            except OSError as error:
                raise EmailVerificationDeliveryError from error
            if sent != 1:
                raise EmailVerificationDeliveryError(
                    "The verification email was not sent."
                )
            return
        raise EmailVerificationDeliveryError("Email delivery is not configured.")

    payload = {
        "from": from_address,
        "to": [user.email],
        "subject": "Your Jileh Marketplace verification code",
        "text": body,
    }
    request = Request(
        "https://api.resend.com/emails",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=10) as response:
            if response.status >= 300:
                raise EmailVerificationDeliveryError(
                    f"Resend returned HTTP {response.status}."
                )
            response.read()
    except HTTPError as error:
        raise EmailVerificationDeliveryError(
            f"Resend returned HTTP {error.code}."
        ) from error
    except OSError as error:
        raise EmailVerificationDeliveryError(
            "Could not connect to Resend."
        ) from error


def _send_whatsapp_code(phone_number, code):
    access_token = settings.WHATSAPP_ACCESS_TOKEN
    phone_number_id = settings.WHATSAPP_PHONE_NUMBER_ID
    if not access_token or not phone_number_id:
        if settings.DEBUG and settings.WHATSAPP_DELIVERY_MODE == "console":
            print(f"WhatsApp verification code for {phone_number}: {code}")
            return
        raise WhatsAppDeliveryError("WhatsApp Cloud API is not configured.")

    url = (
        f"https://graph.facebook.com/{settings.WHATSAPP_API_VERSION}/"
        f"{phone_number_id}/messages"
    )
    payload = {
        "messaging_product": "whatsapp",
        "to": phone_number.lstrip("+"),
        "type": "template",
        "template": {
            "name": settings.WHATSAPP_TEMPLATE_NAME,
            "language": {"code": settings.WHATSAPP_TEMPLATE_LANGUAGE},
            "components": [
                {
                    "type": "body",
                    "parameters": [{"type": "text", "text": code}],
                },
                {
                    "type": "button",
                    "sub_type": "url",
                    "index": "0",
                    "parameters": [{"type": "text", "text": code}],
                },
            ],
        },
    }
    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=10) as response:
            if response.status >= 300:
                raise WhatsAppDeliveryError(
                    f"Meta WhatsApp returned HTTP {response.status}."
                )
            response.read()
    except HTTPError as error:
        raise WhatsAppDeliveryError(
            f"Meta WhatsApp returned HTTP {error.code}."
        ) from error
    except OSError as error:
        raise WhatsAppDeliveryError(
            "Could not connect to Meta WhatsApp."
        ) from error


def create_email_verification(user):
    code = f"{secrets.randbelow(10 ** CODE_LENGTH):0{CODE_LENGTH}d}"
    now = timezone.now()
    verification = EmailVerification.objects.create(
        user=user,
        code_hash=make_password(code),
        created_at=now,
        sent_at=now,
        expires_at=now + CODE_LIFETIME,
        resend_window_started_at=now,
    )
    try:
        _send_code(user, code)
    except EmailVerificationDeliveryError:
        verification.delete()
        raise
    return verification


def create_whatsapp_verification(user, phone_number):
    code = f"{secrets.randbelow(10 ** CODE_LENGTH):0{CODE_LENGTH}d}"
    now = timezone.now()
    verification = WhatsAppVerification.objects.create(
        user=user,
        phone_number=phone_number,
        code_hash=make_password(code),
        created_at=now,
        sent_at=now,
        expires_at=now + CODE_LIFETIME,
        resend_window_started_at=now,
        whatsapp_opt_in_at=now,
    )
    try:
        _send_whatsapp_code(phone_number, code)
    except WhatsAppDeliveryError:
        verification.delete()
        raise
    return verification


def resend_email_verification(verification):
    now = timezone.now()
    wait_seconds = resend_wait_seconds(verification, now)
    if wait_seconds:
        unit = "second" if wait_seconds == 1 else "seconds"
        raise VerificationRateLimitError(
            f"Please wait {wait_seconds} {unit} before requesting another code."
        )

    window_started_at = verification.resend_window_started_at
    resend_count = verification.resend_count
    if now - window_started_at >= RESEND_WINDOW:
        window_started_at = now
        resend_count = 0
    if resend_count >= MAX_RESENDS:
        raise VerificationRateLimitError(
            "You have reached the daily code resend limit. Try again tomorrow."
        )

    code = f"{secrets.randbelow(10 ** CODE_LENGTH):0{CODE_LENGTH}d}"
    _send_code(verification.user, code)
    verification.code_hash = make_password(code)
    verification.created_at = now
    verification.sent_at = now
    verification.expires_at = now + CODE_LIFETIME
    verification.attempts = 0
    verification.resend_count = resend_count + 1
    verification.resend_window_started_at = window_started_at
    verification.save(
        update_fields=(
            "code_hash",
            "created_at",
            "sent_at",
            "expires_at",
            "attempts",
            "resend_count",
            "resend_window_started_at",
        )
    )


def resend_whatsapp_verification(verification):
    now = timezone.now()
    wait_seconds = resend_wait_seconds(verification, now)
    if wait_seconds:
        unit = "second" if wait_seconds == 1 else "seconds"
        raise VerificationRateLimitError(
            f"Please wait {wait_seconds} {unit} before requesting another code."
        )

    window_started_at = verification.resend_window_started_at
    resend_count = verification.resend_count
    if now - window_started_at >= RESEND_WINDOW:
        window_started_at = now
        resend_count = 0
    if resend_count >= MAX_RESENDS:
        raise VerificationRateLimitError(
            "You have reached the daily code resend limit. Try again tomorrow."
        )

    code = f"{secrets.randbelow(10 ** CODE_LENGTH):0{CODE_LENGTH}d}"
    _send_whatsapp_code(verification.phone_number, code)
    verification.code_hash = make_password(code)
    verification.created_at = now
    verification.sent_at = now
    verification.expires_at = now + CODE_LIFETIME
    verification.attempts = 0
    verification.resend_count = resend_count + 1
    verification.resend_window_started_at = window_started_at
    verification.save(
        update_fields=(
            "code_hash",
            "created_at",
            "sent_at",
            "expires_at",
            "attempts",
            "resend_count",
            "resend_window_started_at",
        )
    )


def generate_admin_verification_code(verification):
    """Generate a replacement code for an administrator to share manually."""
    code = f"{secrets.randbelow(10 ** CODE_LENGTH):0{CODE_LENGTH}d}"
    now = timezone.now()
    verification.code_hash = make_password(code)
    verification.created_at = now
    verification.sent_at = now
    verification.expires_at = now + CODE_LIFETIME
    verification.attempts = 0
    verification.resend_count = 0
    verification.resend_window_started_at = now
    verification.save(
        update_fields=(
            "code_hash",
            "created_at",
            "sent_at",
            "expires_at",
            "attempts",
            "resend_count",
            "resend_window_started_at",
        )
    )
    try:
        _send_code(verification.user, code)
    except EmailVerificationDeliveryError:
        return code, False
    return code, True


def verify_email_code(verification, code):
    now = timezone.now()
    if verification.expires_at <= now:
        raise ValueError("This code has expired. Request a new code.")
    if verification.attempts >= MAX_ATTEMPTS:
        raise ValueError("Too many incorrect attempts. Request a new code.")

    valid_format = len(code) == CODE_LENGTH and code.isascii() and code.isdigit()
    if not valid_format or not check_password(code, verification.code_hash):
        verification.attempts += 1
        verification.save(update_fields=("attempts",))
        if verification.attempts >= MAX_ATTEMPTS:
            raise ValueError("Too many incorrect attempts. Request a new code.")
        raise ValueError("That code is not correct. Please check the email and try again.")

    return verification.user


def verify_whatsapp_code(verification, code):
    now = timezone.now()
    if verification.expires_at <= now:
        raise ValueError("This code has expired. Request a new code.")
    if verification.attempts >= MAX_ATTEMPTS:
        raise ValueError("Too many incorrect attempts. Request a new code.")

    valid_format = len(code) == CODE_LENGTH and code.isascii() and code.isdigit()
    if not valid_format or not check_password(code, verification.code_hash):
        verification.attempts += 1
        verification.save(update_fields=("attempts",))
        if verification.attempts >= MAX_ATTEMPTS:
            raise ValueError("Too many incorrect attempts. Request a new code.")
        raise ValueError("That code is not correct. Please check WhatsApp and try again.")

    return verification.user
