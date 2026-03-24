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
        assert hasattr(server.nylas_client, "client")
        assert hasattr(server.nylas_client, "download_attachment")


def test_list_messages_returns_formatted_dict():
    from server.nylas_client import list_messages

    mock_msg = MagicMock()
    mock_msg.id = "m1"
    mock_msg.subject = "Hello"
    mock_msg.date = 1700000000
    mock_msg.from_ = [{"name": "Alice", "email": "alice@example.com"}]
    mock_msg.attachments = []

    mock_result = MagicMock()
    mock_result.data = [mock_msg]
    mock_result.next_cursor = None

    with patch("server.nylas_client.client") as mock_client:
        mock_client.messages.list.return_value = mock_result
        result = list_messages("grant-123", in_folder="inbox")

    assert result["next_cursor"] is None
    assert len(result["messages"]) == 1
    assert result["messages"][0]["id"] == "m1"
    assert result["messages"][0]["subject"] == "Hello"
    mock_client.messages.list.assert_called_once_with(
        "grant-123", query_params={"limit": 10, "in": "INBOX"}
    )


def test_get_message_returns_full_message():
    from server.nylas_client import get_message

    mock_msg = MagicMock()
    mock_msg.id = "m1"
    mock_msg.subject = "Hello"
    mock_msg.body = "<p>Hi</p>"
    mock_msg.date = 1700000000
    mock_msg.from_ = [{"name": "Alice", "email": "alice@example.com"}]
    mock_msg.to = [{"name": "Bob", "email": "bob@example.com"}]
    mock_msg.cc = []
    mock_msg.bcc = []
    mock_msg.attachments = []

    mock_result = MagicMock()
    mock_result.data = mock_msg

    with patch("server.nylas_client.client") as mock_client:
        mock_client.messages.find.return_value = mock_result
        result = get_message("grant-123", "m1")

    assert result["id"] == "m1"
    assert result["body"] == "<p>Hi</p>"
    mock_client.messages.find.assert_called_once_with("grant-123", "m1")


def test_send_email_calls_nylas_send():
    from server.nylas_client import send_email

    mock_sent = MagicMock()
    mock_sent.id = "m2"
    mock_sent.subject = "Meeting"

    mock_result = MagicMock()
    mock_result.data = mock_sent

    with patch("server.nylas_client.client") as mock_client:
        mock_client.messages.send.return_value = mock_result
        result = send_email(
            "grant-123",
            to=[{"name": "Bob", "email": "bob@example.com"}],
            cc=[],
            bcc=[],
            subject="Meeting",
            body="Let's meet.",
        )

    assert result["id"] == "m2"
    mock_client.messages.send.assert_called_once()


def test_delete_email_calls_nylas_destroy():
    from server.nylas_client import delete_email

    with patch("server.nylas_client.client") as mock_client:
        mock_client.messages.destroy.return_value = None
        delete_email("grant-123", "m1")

    mock_client.messages.destroy.assert_called_once_with("grant-123", "m1")
