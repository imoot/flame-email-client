import pytest
from httpx import AsyncClient, ASGITransport
from unittest.mock import AsyncMock, MagicMock, patch


@pytest.fixture
def mock_nylas():
    """Return a fully mocked Nylas client."""
    with patch("server.nylas_client.client") as mock:
        yield mock


@pytest.fixture
async def async_client(mock_nylas):
    from server.main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client
