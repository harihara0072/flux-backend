# users/tests/test_google.py
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model

User = get_user_model()


@pytest.mark.django_db
@patch("users.views.google_id_token.verify_oauth2_token")
def test_google_login_creates_a_new_user(mock_verify, api_client):
    mock_verify.return_value = {
        "email": "newgoogleuser@example.com",
        "given_name": "New",
        "family_name": "User",
        "picture": "https://example.com/pic.jpg",
        "email_verified": True,
    }
    response = api_client.post("/api/auth/google/", {"id_token": "fake-token"})
    assert response.status_code == 200
    body = response.json()
    assert body["is_new_user"] is True
    assert body["user"]["email"] == "newgoogleuser@example.com"
    user = User.objects.get(email="newgoogleuser@example.com")
    assert user.profile.avatar_url == "https://example.com/pic.jpg"
    assert user.date_of_birth is None


@pytest.mark.django_db
@patch("users.views.google_id_token.verify_oauth2_token")
def test_google_login_for_an_already_onboarded_user_is_not_new(mock_verify, api_client):
    User.objects.create_user(
        email="existing@example.com", password="irrelevant123", date_of_birth="1990-01-01"
    )
    mock_verify.return_value = {
        "email": "existing@example.com",
        "given_name": "E",
        "family_name": "U",
        "email_verified": True,
    }
    response = api_client.post("/api/auth/google/", {"id_token": "fake-token"})
    assert response.status_code == 200
    assert response.json()["is_new_user"] is False


@pytest.mark.django_db
@patch("users.views.google_id_token.verify_oauth2_token")
def test_google_login_with_an_invalid_token_fails(mock_verify, api_client):
    mock_verify.side_effect = ValueError("bad token")
    response = api_client.post("/api/auth/google/", {"id_token": "fake-token"})
    assert response.status_code == 400


@pytest.mark.django_db
@patch("users.views.google_id_token.verify_oauth2_token")
def test_google_login_with_unverified_email_fails(mock_verify, api_client):
    mock_verify.return_value = {
        "email": "unverified@example.com",
        "given_name": "Un",
        "family_name": "Verified",
        "email_verified": False,
    }
    response = api_client.post("/api/auth/google/", {"id_token": "fake-token"})
    assert response.status_code == 400
    assert not User.objects.filter(email="unverified@example.com").exists()


@pytest.mark.django_db
@patch("users.views.google_id_token.verify_oauth2_token")
def test_google_login_with_missing_email_verified_claim_fails(mock_verify, api_client):
    mock_verify.return_value = {
        "email": "noclaim@example.com",
        "given_name": "No",
        "family_name": "Claim",
    }
    response = api_client.post("/api/auth/google/", {"id_token": "fake-token"})
    assert response.status_code == 400


@pytest.mark.django_db
@patch("users.views.google_id_token.verify_oauth2_token")
def test_google_login_for_a_deactivated_user_is_forbidden(mock_verify, api_client):
    user = User.objects.create_user(email="disabled@example.com", password="irrelevant123")
    user.is_active = False
    user.save()
    mock_verify.return_value = {
        "email": "disabled@example.com",
        "given_name": "Dis",
        "family_name": "Abled",
        "email_verified": True,
    }
    response = api_client.post("/api/auth/google/", {"id_token": "fake-token"})
    assert response.status_code == 403
