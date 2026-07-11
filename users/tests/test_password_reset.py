# users/tests/test_password_reset.py
import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

User = get_user_model()


@pytest.mark.django_db
def test_password_reset_request_always_returns_202(api_client):
    response = api_client.post("/api/auth/password-reset/", {"email": "nobody@flux.app"})
    assert response.status_code == 202
    assert len(mail.outbox) == 0


@pytest.mark.django_db
def test_password_reset_request_sends_email_for_a_real_user(api_client):
    User.objects.create_user(email="demo@flux.app", password="oldpassword123")
    response = api_client.post("/api/auth/password-reset/", {"email": "demo@flux.app"})
    assert response.status_code == 202
    assert len(mail.outbox) == 1
    assert "demo@flux.app" in mail.outbox[0].to


@pytest.mark.django_db
def test_confirm_with_valid_token_resets_the_password(api_client):
    user = User.objects.create_user(email="reset@flux.app", password="oldpassword123")
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    response = api_client.post(
        "/api/auth/password-reset/confirm/",
        {"token": f"{uid}.{token}", "new_password": "newpassword456"},
    )
    assert response.status_code == 200
    user.refresh_from_db()
    assert user.check_password("newpassword456")


@pytest.mark.django_db
def test_confirm_with_an_invalid_token_fails(api_client):
    response = api_client.post(
        "/api/auth/password-reset/confirm/",
        {"token": "bogus.token", "new_password": "whatever123"},
    )
    assert response.status_code == 400


@pytest.mark.django_db
def test_confirm_with_missing_new_password_fails_and_does_not_change_password(api_client):
    user = User.objects.create_user(email="nopassword@flux.app", password="oldpassword123")
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    response = api_client.post(
        "/api/auth/password-reset/confirm/",
        {"token": f"{uid}.{token}"},
    )
    assert response.status_code == 400
    user.refresh_from_db()
    assert user.check_password("oldpassword123")
    assert user.has_usable_password()


@pytest.mark.django_db
def test_confirm_with_too_short_new_password_fails_and_does_not_change_password(api_client):
    user = User.objects.create_user(email="shortpassword@flux.app", password="oldpassword123")
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    response = api_client.post(
        "/api/auth/password-reset/confirm/",
        {"token": f"{uid}.{token}", "new_password": "short"},
    )
    assert response.status_code == 400
    user.refresh_from_db()
    assert user.check_password("oldpassword123")
    assert not user.check_password("short")


@pytest.mark.django_db
def test_confirm_with_weak_common_new_password_fails_and_does_not_change_password(api_client):
    user = User.objects.create_user(email="weakpassword@flux.app", password="oldpassword123")
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    response = api_client.post(
        "/api/auth/password-reset/confirm/",
        {"token": f"{uid}.{token}", "new_password": "password"},
    )
    assert response.status_code == 400
    user.refresh_from_db()
    assert user.check_password("oldpassword123")
    assert not user.check_password("password")
