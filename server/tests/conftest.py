import pytest
from unittest.mock import MagicMock, patch


@pytest.fixture
def mock_nylas():
    """Return a fully mocked Nylas client."""
    with patch("server.nylas_client.client") as mock:
        yield mock
