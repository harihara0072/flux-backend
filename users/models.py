from django.contrib.auth.models import AbstractUser
from django.db import models

from .managers import UserManager


class User(AbstractUser):
    username = None
    email = models.EmailField(unique=True)
    date_of_birth = models.DateField(null=True, blank=True)
    primary_currency = models.CharField(
        max_length=3,
        choices=[("USD", "USD"), ("CAD", "CAD")],
        default="USD",
    )

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    def __str__(self):
        return self.email


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    country = models.CharField(max_length=2, null=True, blank=True)
    phone_number = models.CharField(max_length=20, null=True, blank=True)
    timezone = models.CharField(max_length=64, null=True, blank=True)
    avatar_url = models.URLField(null=True, blank=True)

    def __str__(self):
        return f"Profile<{self.user.email}>"
