# users/urls.py
from django.urls import path

from .views import CsrfView, LoginView, RegisterView

urlpatterns = [
    path("csrf/", CsrfView.as_view(), name="csrf"),
    path("register/", RegisterView.as_view(), name="register"),
    path("login/", LoginView.as_view(), name="login"),
]