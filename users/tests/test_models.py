# users/tests/test_models.py
import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError

User = get_user_model()


@pytest.mark.django_db
def test_creating_a_user_auto_creates_a_profile():
    user = User.objects.create_user(email="ada@example.com", password="testpass123")
    assert hasattr(user, "profile")
    assert user.profile.country is None


@pytest.mark.django_db
def test_email_must_be_unique():
    User.objects.create_user(email="dup@example.com", password="testpass123")
    with pytest.raises(IntegrityError):
        User.objects.create_user(email="dup@example.com", password="testpass456")


@pytest.mark.django_db
def test_user_str_is_email():
    user = User.objects.create_user(email="ada@example.com", password="testpass123")
    assert str(user) == "ada@example.com"
