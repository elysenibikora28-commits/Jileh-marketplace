import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create the initial admin account from deployment environment variables."

    def handle(self, *args, **options):
        username = os.environ.get("DJANGO_SUPERUSER_USERNAME", "").strip()
        email = os.environ.get("DJANGO_SUPERUSER_EMAIL", "").strip()
        password = os.environ.get("DJANGO_SUPERUSER_PASSWORD", "")
        if not username or not email or not password:
            self.stdout.write("Admin bootstrap skipped; credentials are not configured.")
            return

        User = get_user_model()
        existing_user = User.objects.filter(username=username).first()
        if existing_user:
            if not existing_user.is_superuser:
                raise CommandError(
                    "The configured admin username already belongs to a non-admin user."
                )
            self.stdout.write("The configured admin account already exists.")
            return

        try:
            validate_password(password, user=User(username=username, email=email))
        except ValidationError as error:
            raise CommandError("; ".join(error.messages)) from error

        User.objects.create_superuser(
            username=username,
            email=email,
            password=password,
        )
        self.stdout.write("The initial admin account was created.")
