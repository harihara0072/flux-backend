# users/tests/test_register.py
import pytest
from django.contrib.auth import get_user_model

User = get_user_model()


@pytest.mark.django_db
def test_register_creates_user_and_returns_it(api_client):
    payload = {
        "email": "new@flux.app",
        "password": "Sup3r$ecure!",
        "first_name": "Ada",
        "last_name": "Lovelace",
        "date_of_birth": "1994-04-17",
        "primary_currency": "USD",
    }
    response = api_client.post("/api/auth/register/", payload)
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["user"]["id"], str)
    assert body["user"]["email"] == "new@flux.app"
    assert body["user"]["date_of_birth"] == "1994-04-17"
    assert body["user"]["profile"]["country"] is None
    assert User.objects.filter(email="new@flux.app").exists()


@pytest.mark.django_db
def test_register_rejects_weak_common_password(api_client):
    payload = {
        "email": "weak@flux.app",
        "password": "password1",
        "first_name": "A",
        "last_name": "B",
        "date_of_birth": "1994-04-17",
        "primary_currency": "USD",
    }
    response = api_client.post("/api/auth/register/", payload)
    assert response.status_code == 400
    assert not User.objects.filter(email="weak@flux.app").exists()


@pytest.mark.django_db
def test_register_rejects_duplicate_email(api_client):
    payload = {
        "email": "dup@flux.app",
        "password": "Sup3r$ecure!",
        "first_name": "A",
        "last_name": "B",
        "date_of_birth": "1994-04-17",
        "primary_currency": "USD",
    }
    api_client.post("/api/auth/register/", payload)
    response = api_client.post("/api/auth/register/", payload)
    assert response.status_code == 400
