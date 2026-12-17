from django.contrib import admin, messages
from .models import AccountPhone, Customer, EmailVerification, WhatsAppVerification
from .services import generate_admin_verification_code


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "created_at")
    search_fields = ("name", "phone")
    readonly_fields = ("created_at", "updated_at")


@admin.register(AccountPhone)
class AccountPhoneAdmin(admin.ModelAdmin):
    list_display = ("user", "phone_number", "verified_at", "whatsapp_opt_in_at")
    search_fields = ("user__email", "phone_number")
    readonly_fields = ("user", "phone_number", "verified_at", "whatsapp_opt_in_at")

    def has_add_permission(self, request):
        return False


@admin.register(WhatsAppVerification)
class WhatsAppVerificationAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "phone_number",
        "sent_at",
        "expires_at",
        "attempts",
        "resend_count",
    )
    list_filter = ("sent_at", "expires_at")
    search_fields = ("user__email", "user__username", "phone_number")
    readonly_fields = (
        "user",
        "phone_number",
        "code_hash",
        "created_at",
        "sent_at",
        "expires_at",
        "attempts",
        "resend_count",
        "resend_window_started_at",
        "whatsapp_opt_in_at",
    )

    def has_add_permission(self, request):
        return False


@admin.register(EmailVerification)
class EmailVerificationAdmin(admin.ModelAdmin):
    change_form_template = (
        "admin/accounts/emailverification/change_form.html"
    )
    list_display = (
        "user",
        "account_email",
        "account_type",
        "sent_at",
        "expires_at",
        "attempts",
        "resend_count",
    )
    list_filter = ("sent_at", "expires_at")
    search_fields = ("user__email", "user__username")
    readonly_fields = (
        "user",
        "code_hash",
        "created_at",
        "sent_at",
        "expires_at",
        "attempts",
        "resend_count",
        "resend_window_started_at",
    )
    actions = ("generate_and_send_code",)

    def response_change(self, request, obj):
        if "_generate_verification_code" in request.POST:
            if obj.user.is_active:
                self.message_user(
                    request,
                    "This account is already active; no verification code was generated.",
                    level=messages.WARNING,
                )
            else:
                code, sent_by_email = generate_admin_verification_code(obj)
                message = (
                    f"Verification code for {obj.user.email}: {code}. "
                    "It expires in 10 minutes."
                )
                if sent_by_email:
                    message += " A copy was emailed to the user and admin inbox."
                    level = messages.SUCCESS
                else:
                    message += " Email delivery is unavailable."
                    level = messages.WARNING
                self.message_user(request, message, level=level)
            return super().response_change(request, obj)

        return super().response_change(request, obj)

    @admin.display(description="Email address", ordering="user__email")
    def account_email(self, verification):
        return verification.user.email

    @admin.display(description="Account type")
    def account_type(self, verification):
        return "Seller" if hasattr(verification.user, "seller_profile") else "Customer"

    @admin.action(
        description="Generate a code and send/share it for selected accounts"
    )
    def generate_and_send_code(self, request, queryset):
        shared = []
        for verification in queryset.select_related("user").filter(
            user__is_active=False,
        ):
            code, sent_by_email = generate_admin_verification_code(verification)
            if sent_by_email:
                shared.append(
                    f"{verification.user.email}: manual code {code} "
                    "(email sent)"
                )
            else:
                shared.append(
                    f"{verification.user.email}: manual code {code} "
                    "(email delivery unavailable)"
                )

        if shared:
            self.message_user(
                request,
                "Codes generated. "
                + " | ".join(shared),
                level=messages.WARNING,
            )
        else:
            self.message_user(
                request,
                "No active pending verification requests were selected.",
                level=messages.WARNING,
            )
