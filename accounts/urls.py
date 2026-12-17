from django.contrib.auth import views as auth_views
from django.urls import path

from .forms import CustomerAuthenticationForm
from . import views

urlpatterns = [
    path("register/", views.register, name="register"),
    path("verify-phone/", views.verify_phone, name="verify_phone"),
    path("verify-email/", views.verify_email, name="verify_email"),
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="accounts/login.html",
            authentication_form=CustomerAuthenticationForm,
        ),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
]
