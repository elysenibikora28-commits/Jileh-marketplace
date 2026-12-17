from django import forms
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.exceptions import ValidationError

from sellers.models import Seller

User = get_user_model()


class CustomerRegistrationForm(UserCreationForm):
    username = None
    full_name = forms.CharField(
        max_length=150,
        label="Full name",
        widget=forms.TextInput(
            attrs={"autocomplete": "name", "placeholder": "e.g. Amina Niyonzima"}
        ),
    )
    email = forms.EmailField(
        required=True,
        max_length=150,
        label="Email address",
        widget=forms.EmailInput(
            attrs={"autocomplete": "email", "placeholder": "you@example.com"}
        ),
        help_text="Use an email address you can access. Your verification code will be sent here.",
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("full_name", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].help_text = (
            "Use at least 8 characters. Avoid common or numeric-only passwords."
        )
        self.fields["password1"].widget.attrs.update(
            {"autocomplete": "new-password", "placeholder": "Create a password"}
        )
        self.fields["password2"].help_text = "Enter the same password again."
        self.fields["password2"].widget.attrs.update(
            {"autocomplete": "new-password", "placeholder": "Confirm your password"}
        )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account already uses this email address.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = self.cleaned_data["email"]
        name_parts = self.cleaned_data["full_name"].strip().split(maxsplit=1)
        user.first_name = name_parts[0]
        user.last_name = name_parts[1] if len(name_parts) > 1 else ""
        user.email = self.cleaned_data["email"]
        user.is_active = False
        if commit:
            user.save()
        return user


class CustomerAuthenticationForm(AuthenticationForm):
    username = forms.EmailField(
        max_length=150,
        label="Email address",
        widget=forms.EmailInput(
            attrs={"autocomplete": "username", "placeholder": "you@example.com"}
        ),
    )

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if Seller.objects.filter(user=user).exists():
            raise ValidationError(
                "This is a seller account. Please use the seller sign-in page."
            )

    def clean(self):
        email = self.cleaned_data.get("username")
        password = self.cleaned_data.get("password")
        if email and password:
            user = authenticate(self.request, username=email, password=password)
            if user is None:
                try:
                    account = User.objects.get(email__iexact=email)
                except User.DoesNotExist:
                    account = None
                if account is not None:
                    user = authenticate(
                        self.request,
                        username=account.get_username(),
                        password=password,
                    )
            if user is None:
                raise self.get_invalid_login_error()
            self.confirm_login_allowed(user)
            self.user_cache = user
        return self.cleaned_data
