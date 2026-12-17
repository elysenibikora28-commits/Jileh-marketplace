from django.contrib import messages
from django.contrib.auth import login
from django.conf import settings
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.utils import timezone

from .forms import CustomerRegistrationForm
from .models import AccountPhone, EmailVerification, WhatsAppVerification
from .services import (
    EmailVerificationDeliveryError,
    VerificationRateLimitError,
    create_email_verification,
    resend_email_verification,
    resend_whatsapp_verification,
    resend_wait_seconds,
    verify_email_code,
    verify_whatsapp_code,
)
from sellers.models import Seller


def register(request):
    if request.user.is_authenticated:
        return redirect("home")

    form = CustomerRegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        try:
            create_email_verification(user)
        except EmailVerificationDeliveryError:
            user.delete()
            form.add_error(
                None,
                "We couldn't send a verification email. Please try again later.",
            )
        else:
            request.session["pending_email_verification_user_id"] = user.pk
            return redirect("verify_email")

    return render(request, "accounts/register.html", {"form": form})


def verify_phone(request):
    if request.user.is_authenticated:
        return redirect("home")

    user_id = request.session.get("pending_whatsapp_verification_user_id")
    if not user_id:
        messages.info(request, "Create an account to receive a WhatsApp code.")
        return redirect("register")

    try:
        verification = WhatsAppVerification.objects.select_related("user").get(
            user_id=user_id,
            user__is_active=False,
        )
    except WhatsAppVerification.DoesNotExist:
        request.session.pop("pending_whatsapp_verification_user_id", None)
        messages.error(request, "This verification request is no longer available.")
        return redirect("register")

    if request.method == "POST" and "resend_code" in request.POST:
        try:
            resend_whatsapp_verification(verification)
        except VerificationRateLimitError as error:
            messages.error(request, str(error))
        except WhatsAppDeliveryError:
            messages.error(
                request,
                "We couldn't send a new WhatsApp code. Please try again later.",
            )
        else:
            messages.success(request, "A new verification code was sent on WhatsApp.")
        return redirect("verify_phone")

    error_message = ""
    if request.method == "POST":
        code = request.POST.get("code", "").strip()
        try:
            verified_user = verify_whatsapp_code(verification, code)
        except ValueError as error:
            error_message = str(error)
        else:
            phone_number = verification.phone_number
            try:
                with transaction.atomic():
                    if AccountPhone.objects.filter(
                        phone_number=phone_number
                    ).exclude(user=verified_user).exists():
                        error_message = (
                            "This WhatsApp number is already connected to an account."
                        )
                    else:
                        AccountPhone.objects.update_or_create(
                            user=verified_user,
                            defaults={
                                "phone_number": phone_number,
                                "verified_at": timezone.now(),
                                "whatsapp_opt_in_at": verification.whatsapp_opt_in_at,
                            },
                        )
            except IntegrityError:
                if AccountPhone.objects.filter(
                    phone_number=phone_number
                ).exclude(user=verified_user).exists():
                    error_message = (
                        "This WhatsApp number is already connected to an account."
                    )
                else:
                    raise

            if not error_message:
                seller = Seller.objects.filter(user=verified_user).first()
                verification.delete()
                request.session.pop("pending_whatsapp_verification_user_id", None)
                if seller:
                    seller.phone_verified = True
                    if seller.status in {
                        Seller.Status.PHONE_UNVERIFIED,
                        Seller.Status.EMAIL_UNVERIFIED,
                    }:
                        seller.status = Seller.Status.PENDING
                    seller.save(update_fields=("phone_verified", "status"))
                    request.session["seller_application_id"] = seller.pk
                    if seller.status == Seller.Status.APPROVED:
                        login(request, verified_user)
                        return redirect("seller_dashboard")
                    messages.success(
                        request,
                        "Your WhatsApp number is verified. Your application is waiting for admin approval.",
                    )
                    return redirect("seller_application_received")

                verified_user.is_active = True
                verified_user.save(update_fields=("is_active",))
                login(request, verified_user)
                messages.success(
                    request,
                    "Your WhatsApp number is verified. Welcome!",
                )
                return redirect("home")

    return render(
        request,
        "accounts/verify_phone.html",
        {
            "phone_number": verification.phone_number,
            "error_message": error_message,
            "can_resend": verification.resend_count < 5,
            "resend_seconds_remaining": resend_wait_seconds(
                verification, timezone.now()
            ),
            "delivery_mode": settings.WHATSAPP_DELIVERY_MODE,
            "is_seller_application": Seller.objects.filter(
                user=verification.user
            ).exists(),
        },
    )


def verify_email(request):
    if request.user.is_authenticated:
        return redirect("home")

    user_id = request.session.get("pending_email_verification_user_id")
    if not user_id:
        messages.info(request, "Create an account to receive a verification code.")
        return redirect("register")

    try:
        verification = EmailVerification.objects.select_related("user").get(
            user_id=user_id,
            user__is_active=False,
        )
    except EmailVerification.DoesNotExist:
        request.session.pop("pending_email_verification_user_id", None)
        messages.error(request, "This verification request is no longer available.")
        return redirect("register")

    if request.method == "POST" and "resend_code" in request.POST:
        try:
            resend_email_verification(verification)
        except VerificationRateLimitError as error:
            messages.error(request, str(error))
        except EmailVerificationDeliveryError:
            messages.error(
                request,
                "We couldn't send a new code. Please try again later.",
            )
        else:
            messages.success(request, "A new verification code was sent to your email.")
        return redirect("verify_email")

    error_message = ""
    if request.method == "POST":
        code = request.POST.get("code", "").strip()
        try:
            verified_user = verify_email_code(verification, code)
        except ValueError as error:
            error_message = str(error)
        else:
            seller = Seller.objects.filter(user=verified_user).first()
            verification.delete()
            request.session.pop("pending_email_verification_user_id", None)
            if seller:
                seller.email_verified = True
                if seller.status == Seller.Status.EMAIL_UNVERIFIED:
                    seller.status = Seller.Status.PENDING
                seller.save(update_fields=("email_verified", "status"))
                request.session["seller_application_id"] = seller.pk
                if seller.status == Seller.Status.APPROVED:
                    login(request, verified_user)
                    return redirect("seller_dashboard")
                messages.success(
                    request,
                    "Your email is verified. Your application is waiting for admin approval.",
                )
                return redirect("seller_application_received")

            verified_user.is_active = True
            verified_user.save(update_fields=("is_active",))
            login(request, verified_user)
            messages.success(request, "Your email is verified. Welcome!")
            return redirect("home")

    return render(
        request,
        "accounts/verify_email.html",
        {
            "email": verification.user.email,
            "error_message": error_message,
            "can_resend": verification.resend_count < 5,
            "resend_seconds_remaining": resend_wait_seconds(
                verification, timezone.now()
            ),
            "delivery_mode": settings.EMAIL_DELIVERY_MODE,
            "is_seller_application": Seller.objects.filter(
                user=verification.user
            ).exists(),
        },
    )
