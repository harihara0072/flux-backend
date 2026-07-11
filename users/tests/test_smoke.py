# users/tests/test_smoke.py
import pytest
from django.contrib.auth import get_user_model

User = get_user_model()


@pytest.mark.django_db
def test_database_is_reachable():
    assert User.objects.count() == 0
