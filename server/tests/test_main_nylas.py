"""Unit tests verifying that server/main.py calls the Nylas SDK correctly.

Each test asserts the exact positional arguments and keyword params forwarded
to the Nylas client so that any future regression in SDK usage fails immediately.
"""
import pytest
from unittest.mock import MagicMock

import server.main as main_module

TEST_GRANT_ID = "test-grant-id"
AUTH_HEADERS = {"X-Grant-ID": TEST_GRANT_ID}


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _make_nylas_message(
    id="msg1",
    subject="Test Subject",
    from_name="Alice",
    from_email="alice@example.com",
    date=1700000000,
    body="<p>Body</p>",
    to=None,
    cc=None,
    bcc=None,
    attachments=None,
):
    """Return a MagicMock that mimics a Nylas Message object."""
    m = MagicMock()
    m.id = id
    m.subject = subject
    # The Nylas SDK returns email address fields as plain dicts, not objects
    m.from_ = [{"name": from_name, "email": from_email}]
    m.to = to or []
    m.cc = cc or []
    m.bcc = bcc or []
    m.date = date
    m.body = body
    m.attachments = attachments or []
    return m


def _list_response(messages):
    """Return a MagicMock that mimics a Nylas ListResponse."""
    r = MagicMock()
    r.data = messages
    r.count = None  # Nylas v3 does not expose a total count field
    r.next_cursor = None  # None means no more pages
    return r


def _find_response(message):
    """Return a MagicMock that mimics a Nylas Response[Message]."""
    r = MagicMock()
    r.data = message
    return r


# ---------------------------------------------------------------------------
# GET /messages  — nylas.messages.list()
# ---------------------------------------------------------------------------

class TestListMessages:
    async def test_calls_nylas_list_with_grant_id(self, async_client, mock_nylas):
        mock_nylas.messages.list.return_value = _list_response([])

        resp = await async_client.get("/messages", headers=AUTH_HEADERS)

        assert resp.status_code == 200
        mock_nylas.messages.list.assert_called_once()
        # Grant ID is passed as the first positional argument
        args = mock_nylas.messages.list.call_args[0]
        assert args[0] == TEST_GRANT_ID

    async def test_returns_401_without_grant_id_header(self, async_client, mock_nylas):
        resp = await async_client.get("/messages")
        assert resp.status_code == 401

    async def test_default_folder_is_inbox_uppercased(self, async_client, mock_nylas):
        """Nylas requires folder names in uppercase (INBOX, not inbox)."""
        mock_nylas.messages.list.return_value = _list_response([])

        await async_client.get("/messages", headers=AUTH_HEADERS)

        qp = mock_nylas.messages.list.call_args[1]["query_params"]
        assert qp.get("in") == "INBOX"

    async def test_custom_folder_name_is_uppercased(self, async_client, mock_nylas):
        mock_nylas.messages.list.return_value = _list_response([])

        await async_client.get("/messages", params={"in_folder": "sent"}, headers=AUTH_HEADERS)

        qp = mock_nylas.messages.list.call_args[1]["query_params"]
        assert qp["in"] == "SENT"

    async def test_subject_filter_forwarded(self, async_client, mock_nylas):
        mock_nylas.messages.list.return_value = _list_response([])

        await async_client.get("/messages", params={"subject": "Invoice"}, headers=AUTH_HEADERS)

        qp = mock_nylas.messages.list.call_args[1]["query_params"]
        assert qp["subject"] == "Invoice"

    async def test_from_address_uses_nylas_from_key(self, async_client, mock_nylas):
        """The Nylas param is 'from', not 'from_address'."""
        mock_nylas.messages.list.return_value = _list_response([])

        await async_client.get("/messages", params={"from_address": "sender@example.com"}, headers=AUTH_HEADERS)

        qp = mock_nylas.messages.list.call_args[1]["query_params"]
        assert qp["from"] == "sender@example.com"
        assert "from_address" not in qp

    async def test_unread_filter_forwarded(self, async_client, mock_nylas):
        mock_nylas.messages.list.return_value = _list_response([])

        await async_client.get("/messages", params={"unread": "true"}, headers=AUTH_HEADERS)

        qp = mock_nylas.messages.list.call_args[1]["query_params"]
        assert qp["unread"] is True

    async def test_any_email_forwarded_as_list(self, async_client, mock_nylas):
        """Nylas ListMessagesQueryParams requires any_email: List[str], not str."""
        mock_nylas.messages.list.return_value = _list_response([])

        await async_client.get("/messages", params={"any_email": "alice@example.com"}, headers=AUTH_HEADERS)

        qp = mock_nylas.messages.list.call_args[1]["query_params"]
        assert isinstance(qp["any_email"], list), (
            "any_email must be List[str] per the Nylas API spec"
        )
        assert qp["any_email"] == ["alice@example.com"]

    async def test_filename_not_forwarded_to_nylas(self, async_client, mock_nylas):
        """'filename' is not a valid Nylas ListMessages query parameter.

        Passing it to the SDK silently makes the filter a no-op.  It must be
        stripped before the Nylas call.
        """
        mock_nylas.messages.list.return_value = _list_response([])

        await async_client.get("/messages", params={"filename": "report.pdf"}, headers=AUTH_HEADERS)

        qp = mock_nylas.messages.list.call_args[1]["query_params"]
        assert "filename" not in qp, (
            "'filename' is not a Nylas query param and must not be forwarded"
        )

    async def test_response_shape(self, async_client, mock_nylas):
        msg = _make_nylas_message()
        mock_nylas.messages.list.return_value = _list_response([msg])

        resp = await async_client.get("/messages", headers=AUTH_HEADERS)
        data = resp.json()

        assert "messages" in data
        assert "next_cursor" in data
        assert len(data["messages"]) == 1
        m = data["messages"][0]
        assert m["id"] == "msg1"
        assert m["subject"] == "Test Subject"
        assert m["from"] == [{"name": "Alice", "email": "alice@example.com"}]
        assert "date" in m
        assert "attachments" in m

    async def test_email_addresses_from_sdk_dicts_are_serialized(self, async_client, mock_nylas):
        """The Nylas SDK returns from_/to/cc/bcc as plain dicts, not objects.
        _format_email_address must use dict.get(), not attribute access."""
        msg = MagicMock()
        msg.id = "msg2"
        msg.subject = "Dict test"
        # Simulate what the real SDK returns: plain dicts
        msg.from_ = [{"name": "Bob", "email": "bob@example.com"}]
        msg.date = 1700000000
        msg.attachments = []
        mock_nylas.messages.list.return_value = _list_response([msg])

        resp = await async_client.get("/messages", headers=AUTH_HEADERS)

        assert resp.status_code == 200
        m = resp.json()["messages"][0]
        assert m["from"] == [{"name": "Bob", "email": "bob@example.com"}]


# ---------------------------------------------------------------------------
# GET /messages/{message_id}  — nylas.messages.find()
# ---------------------------------------------------------------------------

class TestGetMessage:
    async def test_calls_nylas_find_with_correct_positional_args(self, async_client, mock_nylas):
        msg = _make_nylas_message()
        mock_nylas.messages.find.return_value = _find_response(msg)

        resp = await async_client.get("/messages/msg1", headers=AUTH_HEADERS)

        assert resp.status_code == 200
        mock_nylas.messages.find.assert_called_once()
        args = mock_nylas.messages.find.call_args[0]
        assert args[0] == TEST_GRANT_ID
        assert args[1] == "msg1"

    async def test_response_includes_all_fields(self, async_client, mock_nylas):
        msg = _make_nylas_message()
        mock_nylas.messages.find.return_value = _find_response(msg)

        resp = await async_client.get("/messages/msg1", headers=AUTH_HEADERS)
        data = resp.json()

        for field in ("id", "subject", "from", "to", "cc", "bcc", "date", "body", "attachments"):
            assert field in data, f"Expected field '{field}' in response"

    async def test_returns_401_without_grant_id_header(self, async_client, mock_nylas):
        resp = await async_client.get("/messages/msg1")
        assert resp.status_code == 401

    async def test_returns_404_on_nylas_error(self, async_client, mock_nylas):
        mock_nylas.messages.find.side_effect = Exception("not found")

        resp = await async_client.get("/messages/bad_id", headers=AUTH_HEADERS)

        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# DELETE /messages/{message_id}  — nylas.messages.destroy()
# ---------------------------------------------------------------------------

class TestDeleteMessage:
    async def test_calls_nylas_destroy_with_correct_positional_args(self, async_client, mock_nylas):
        resp = await async_client.delete("/messages/msg1", headers=AUTH_HEADERS)

        assert resp.status_code == 204
        mock_nylas.messages.destroy.assert_called_once()
        args = mock_nylas.messages.destroy.call_args[0]
        assert args[0] == TEST_GRANT_ID
        assert args[1] == "msg1"

    async def test_returns_401_without_grant_id_header(self, async_client, mock_nylas):
        resp = await async_client.delete("/messages/msg1")
        assert resp.status_code == 401

    async def test_returns_404_on_nylas_error(self, async_client, mock_nylas):
        mock_nylas.messages.destroy.side_effect = Exception("not found")

        resp = await async_client.delete("/messages/bad_id", headers=AUTH_HEADERS)

        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# POST /messages  — nylas.messages.send()
# ---------------------------------------------------------------------------

class TestSendMessage:
    def _sent_response(self, id="sent1", subject="Hello"):
        sent = MagicMock()
        sent.id = id
        sent.subject = subject
        r = MagicMock()
        r.data = sent
        return r

    async def test_calls_nylas_send_with_grant_id_as_first_arg(self, async_client, mock_nylas):
        mock_nylas.messages.send.return_value = self._sent_response()

        resp = await async_client.post("/messages", json={
            "to": [{"name": "Bob", "email": "bob@example.com"}],
            "subject": "Hello",
            "body": "Hi there",
        }, headers=AUTH_HEADERS)

        assert resp.status_code == 201
        mock_nylas.messages.send.assert_called_once()
        args = mock_nylas.messages.send.call_args[0]
        assert args[0] == TEST_GRANT_ID

    async def test_returns_401_without_grant_id_header(self, async_client, mock_nylas):
        resp = await async_client.post("/messages", json={
            "to": [{"name": "Bob", "email": "bob@example.com"}],
            "subject": "Hello",
            "body": "Hi there",
        })
        assert resp.status_code == 401

    async def test_to_field_is_list_of_email_name_dicts(self, async_client, mock_nylas):
        """Nylas send requires to/cc/bcc as List[{"name": str, "email": str}]."""
        mock_nylas.messages.send.return_value = self._sent_response()

        resp = await async_client.post("/messages", json={
            "to": [{"name": "Alice", "email": "alice@example.com"}],
            "cc": [{"name": "Carol", "email": "carol@example.com"}],
            "bcc": [],
            "subject": "Subject",
            "body": "Body",
        }, headers=AUTH_HEADERS)

        assert resp.status_code == 201
        rb = mock_nylas.messages.send.call_args[1]["request_body"]
        assert rb["to"] == [{"name": "Alice", "email": "alice@example.com"}]
        assert rb["cc"] == [{"name": "Carol", "email": "carol@example.com"}]
        assert rb["bcc"] == []
        assert isinstance(rb["to"], list)

    async def test_subject_and_body_forwarded(self, async_client, mock_nylas):
        mock_nylas.messages.send.return_value = self._sent_response(subject="My Subject")

        await async_client.post("/messages", json={
            "to": [{"name": "Bob", "email": "bob@example.com"}],
            "subject": "My Subject",
            "body": "<p>My Body</p>",
        }, headers=AUTH_HEADERS)

        rb = mock_nylas.messages.send.call_args[1]["request_body"]
        assert rb["subject"] == "My Subject"
        assert rb["body"] == "<p>My Body</p>"

    async def test_returns_500_with_detail_on_nylas_error(self, async_client, mock_nylas):
        """A Nylas API error must return a structured 500, not an unhandled crash."""
        mock_nylas.messages.send.side_effect = Exception("Nylas send failed")

        resp = await async_client.post("/messages", json={
            "to": [{"name": "Bob", "email": "bob@example.com"}],
            "subject": "Hello",
            "body": "Hi",
        }, headers=AUTH_HEADERS)

        assert resp.status_code == 500
        assert resp.json().get("detail") == "Nylas send failed"
