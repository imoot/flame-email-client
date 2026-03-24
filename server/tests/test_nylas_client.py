import pytest
from unittest.mock import MagicMock, patch


def test_nylas_client_initialized():
    """Nylas client module exports client and download_attachment."""
    with patch("server.nylas_client.nylas") as mock_nylas_module:
        mock_client = MagicMock()
        mock_nylas_module.Client.return_value = mock_client
        import importlib
        import server.nylas_client
        importlib.reload(server.nylas_client)
        # Just verify the module is importable and exports expected names
        assert hasattr(server.nylas_client, "client")
        assert hasattr(server.nylas_client, "download_attachment")
