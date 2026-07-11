# users/tests/test_me.py
import pytest
from django.contrib.auth import get_user_model

User = get_user_model()


@pytest.mark.django_db
def test_me_requires_authentication(api_client):
    response = api_client.get("/api/auth/me/")
    assert response.status_code == 401


@pytest.mark.django_db
def test_me_returns_current_user_after_login(api_client):
    User.objects.create_user(email="demo@flux.app", password="password123")
    api_client.post("/api/auth/login/", {"email": "demo@flux.app", "password": "password123"})
    response = api_client.get("/api/auth/me/")
    assert response.status_code == 200
    assert response.json()["user"]["email"] == "demo@flux.app"


@pytest.mark.django_db
def test_patch_me_updates_core_and_profile_fields(api_client):
    User.objects.create_user(email="new@flux.app", password="password123")
    api_client.post("/api/auth/login/", {"email": "new@flux.app", "password": "password123"})
    response = api_client.patch(
        "/api/auth/me/",
        {"date_of_birth": "1994-04-17", "primary_currency": "CAD", "timezone": "America/Toronto"},
    )
    assert response.status_code == 200
    body = response.json()["user"]
    assert body["date_of_birth"] == "1994-04-17"
    assert body["primary_currency"] == "CAD"
    assert body["profile"]["timezone"] == "America/Toronto"


@pytest.mark.django_db
def test_patch_me_requires_authentication(api_client):
    response = api_client.patch("/api/auth/me/", {"date_of_birth": "1994-04-17"})
    assert response.status_code == 401
