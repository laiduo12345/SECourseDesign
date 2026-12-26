import pytest

from backend.tests.identity.helpers import login, register


@pytest.fixture
def author(client):
    register(client)
    login(client)
    return client
