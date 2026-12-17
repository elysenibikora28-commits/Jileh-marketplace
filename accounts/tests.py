import json
import os
import re
from datetime import timedelta
from urllib.error import URLError
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import AccountPhone, EmailVerification
from accounts.services import (
    EmailVerificationDeliveryError,
    WhatsAppDeliveryError,
    _send_code,
    _send_whatsapp_code,
    generate_admin_verification_code,
)


class BootstrapAdminCommandTests(TestCase):
    @patch.dict(
        os.environ,
        {
            "DJANGO_SUPERUSER_USERNAME": "deployment-admin",
            "DJANGO_SUPERUSER_EMAIL": "admin@example.com",
            "DJANGO_SUPERUSER_PASSWORD": "A-unique-deployment-password-2035!",
        },
    )
    def test_creates_admin_idempotently(self):
        call_command("bootstrap_admin")
        call_command("bootstrap_admin")

        User = get_user_model()
        admin_user = User.objects.get(username="deployment-admin")
        self.assertTrue(admin_user.is_superuser)
        self.assertTrue(
            admin_user.check_password("A-unique-deployment-password-2035!")
        )
        self.assertEqual(User.objects.filter(username="deployment-admin").count(), 1)

    @patch.dict(
        os.environ,
        {
            "DJANGO_SUPERUSER_USERNAME": "",
            "DJANGO_SUPERUSER_EMAIL": "",
            "DJANGO_SUPERUSER_PASSWORD": "",
        },
    )
    def test_skips_when_credentials_are_missing(self):
        call_command("bootstrap_admin")

        self.assertFalse(get_user_model().objects.exists())


@override_settings(
    DEBUG=True,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="Jileh Marketplace <no-reply@example.com>",
    RESEND_API_KEY="",
    EMAIL_FROM_ADDRESS="",
    EMAIL_DELIVERY_MODE="console",
    WHATSAPP_DELIVERY_MODE="console",
)
class CustomerEmailVerificationTests(TestCase):
    def test_registration_verifies_email_before_activating_account(self):
        response = self.client.post(
            reverse("register"),
            {
                "full_name": "Maya Example",
                "email": "maya@gmail.com",
                "password1": "Strong-Test-password-982!",
                "password2": "Strong-Test-password-982!",
            },
        )

        self.assertRedirects(response, reverse("verify_email"))
        user = get_user_model().objects.get(email="maya@gmail.com")
        self.assertFalse(user.is_active)
        self.assertEqual(user.username, "maya@gmail.com")
        self.assertEqual(AccountPhone.objects.filter(user=user).count(), 0)
        self.assertEqual(mail.outbox[-1].to, ["maya@gmail.com"])
        self.assertEqual(mail.outbox[-1].bcc, [])
        code_match = re.search(r"verification code is (\d{6})", mail.outbox[-1].body)
        self.assertIsNotNone(code_match)
        code = code_match.group(1)

        invalid_response = self.client.post(
            reverse("verify_email"),
            {"code": "00000"},
        )
        self.assertEqual(invalid_response.status_code, 200)
        user.refresh_from_db()
        self.assertFalse(user.is_active)

        verified_response = self.client.post(
            reverse("verify_email"),
            {"code": code},
        )
        self.assertRedirects(verified_response, reverse("home"))
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertFalse(AccountPhone.objects.filter(user=user).exists())

    @patch(
        "accounts.services._send_code",
        side_effect=EmailVerificationDeliveryError("provider unavailable"),
    )
    def test_delivery_failure_does_not_leave_an_unverified_account(self, _send_code):
        response = self.client.post(
            reverse("register"),
            {
                "full_name": "Email Delivery Failure",
                "email": "delivery-failure@gmail.com",
                "password1": "Strong-Test-password-982!",
                "password2": "Strong-Test-password-982!",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context["form"].non_field_errors()),
            ["We couldn't send a verification email. Please try again later."],
        )
        self.assertFalse(
            get_user_model().objects.filter(email="delivery-failure@gmail.com").exists()
        )
        self.assertFalse(EmailVerification.objects.exists())

    def test_admin_can_generate_replacement_code(self):
        user = get_user_model().objects.create_user(
            username="admin-help@gmail.com",
            email="admin-help@gmail.com",
            password="Strong-Test-password-982!",
            is_active=False,
        )
        verification = EmailVerification.objects.create(
            user=user,
            code_hash="old-code",
            expires_at=timezone.now() + timedelta(minutes=10),
        )

        code, sent_by_email = generate_admin_verification_code(verification)

        self.assertEqual(len(code), 6)
        self.assertTrue(code.isdigit())
        self.assertTrue(sent_by_email)
        self.assertEqual(mail.outbox[-1].to, ["admin-help@gmail.com"])
        self.assertEqual(mail.outbox[-1].bcc, [])

    def test_change_page_button_generates_and_displays_verification_code(self):
        admin_user = get_user_model().objects.create_superuser(
            username="verification-admin",
            email="admin@juleh.example",
            password="Strong-Test-password-982!",
        )
        user = get_user_model().objects.create_user(
            username="pending-customer@gmail.com",
            email="pending-customer@gmail.com",
            password="Strong-Test-password-982!",
            is_active=False,
        )
        verification = EmailVerification.objects.create(
            user=user,
            code_hash="old-code",
            expires_at=timezone.now() + timedelta(minutes=10),
        )
        self.client.force_login(admin_user)
        change_url = reverse(
            "admin:accounts_emailverification_change",
            args=(verification.pk,),
        )

        page = self.client.get(change_url)

        self.assertContains(page, "Generate and send verification code")
        response = self.client.post(
            change_url,
            {"_generate_verification_code": "1"},
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Verification code for pending-customer@gmail.com:")
        self.assertEqual(mail.outbox[-1].to, ["pending-customer@gmail.com"])


@override_settings(
    DEBUG=False,
    RESEND_API_KEY="test-resend-key",
    EMAIL_FROM_ADDRESS="Jileh Marketplace <verify@example.com>",
)
class ResendEmailApiTests(TestCase):
    @patch("accounts.services.urlopen")
    def test_sends_code_to_user_through_resend(self, mocked_urlopen):
        response = mocked_urlopen.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = b'{"id":"email-id"}'
        user = get_user_model().objects.create_user(
            username="customer@example.org",
            email="customer@example.org",
            password="Strong-Test-password-982!",
            first_name="Customer",
        )

        _send_code(user, "123456")

        request = mocked_urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.resend.com/emails")
        self.assertEqual(request.headers["Authorization"], "Bearer test-resend-key")
        payload = json.loads(request.data)
        self.assertEqual(payload["from"], "Jileh Marketplace <verify@example.com>")
        self.assertEqual(payload["to"], ["customer@example.org"])
        self.assertIn("123456", payload["text"])
        self.assertNotIn("bcc", payload)
        self.assertEqual(mocked_urlopen.call_args.kwargs["timeout"], 10)

    @patch("accounts.services.urlopen")
    def test_resend_api_failure_is_reported(self, mocked_urlopen):
        response = mocked_urlopen.return_value.__enter__.return_value
        response.status = 422
        user = get_user_model().objects.create_user(
            username="customer@example.org",
            email="customer@example.org",
            password="Strong-Test-password-982!",
        )

        with self.assertRaises(EmailVerificationDeliveryError):
            _send_code(user, "123456")


@override_settings(
    DEBUG=False,
    WHATSAPP_ACCESS_TOKEN="test-access-token",
    WHATSAPP_PHONE_NUMBER_ID="test-phone-number-id",
    WHATSAPP_API_VERSION="v27.0",
    WHATSAPP_TEMPLATE_NAME="verification_code",
    WHATSAPP_TEMPLATE_LANGUAGE="en_US",
)
class WhatsAppCloudApiTests(TestCase):
    @patch("accounts.services.urlopen")
    def test_posts_authentication_template_to_meta(self, mocked_urlopen):
        response = mocked_urlopen.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = b"{}"

        _send_whatsapp_code("+25779123456", "123456")

        request = mocked_urlopen.call_args.args[0]
        self.assertEqual(
            request.full_url,
            "https://graph.facebook.com/v27.0/test-phone-number-id/messages",
        )
        self.assertEqual(
            request.headers["Authorization"],
            "Bearer test-access-token",
        )
        payload = json.loads(request.data)
        self.assertEqual(payload["messaging_product"], "whatsapp")
        self.assertEqual(payload["to"], "25779123456")
        self.assertEqual(payload["template"]["name"], "verification_code")
        self.assertEqual(
            payload["template"]["components"][0]["parameters"][0]["text"],
            "123456",
        )
        self.assertEqual(
            payload["template"]["components"][1]["parameters"][0]["text"],
            "123456",
        )

    @patch("accounts.services.urlopen", side_effect=URLError("unavailable"))
    def test_reports_provider_connection_failure(self, mocked_urlopen):
        with self.assertRaises(WhatsAppDeliveryError):
            _send_whatsapp_code("+25779123456", "123456")
