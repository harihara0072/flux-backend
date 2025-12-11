# users/urls.py
from django.urls import path
from .views import UserRegistrationView

urlpatterns = [
    # Custom endpoint for registration
    path('register/', UserRegistrationView.as_view(), name='user_register'),
]