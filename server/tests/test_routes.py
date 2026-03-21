import pytest
from unittest.mock import AsyncMock, MagicMock, patch


async def test_list_messages_inbox(async_client, mock_nylas):
    mock_nylas.messages.list.return_value = MagicMock(
        data=[
            MagicMock(
                id="msg1",
                subject="Hello",
                date=1700000000,
                from_=[MagicMock(name="Alice", email="alice@example.com")],
                attachments=[MagicMock(id="att1", filename="report.pdf")],
            )
        ],
        count=None,
    )
    resp = await async_client.get("/messages?in_folder=inbox")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["messages"]) == 1
    assert data["messages"][0]["attachments"][0]["filename"] == "report.pdf"


async def test_get_message(async_client, mock_nylas):
    mock_nylas.messages.find.return_value = MagicMock(
        data=MagicMock(
            id="msg1",
            subject="Hello",
            body="<p>Hi</p>",
            from_=[MagicMock(name="Alice", email="alice@example.com")],
            to=[MagicMock(name="Bob", email="bob@example.com")],
            cc=[],
            bcc=[],
            date=1700000000,
            attachments=[],
        )
    )
    resp = await async_client.get("/messages/msg1")
    assert resp.status_code == 200
    assert resp.json()["body"] == "<p>Hi</p>"


async def test_delete_message(async_client, mock_nylas):
    mock_nylas.messages.destroy.return_value = None
    resp = await async_client.delete("/messages/msg1")
    assert resp.status_code == 204
    mock_nylas.messages.destroy.assert_called_once()


async def test_send_message(async_client, mock_nylas):
    mock_nylas.messages.send.return_value = MagicMock(data=MagicMock(id="msg2", subject="Meeting"))
    payload = {
        "to": [{"name": "Bob", "email": "bob@example.com"}],
        "cc": [],
        "bcc": [],
        "subject": "Meeting",
        "body": "Let's meet.",
    }
    resp = await async_client.post("/messages", json=payload)
    assert resp.status_code == 201
    mock_nylas.messages.send.assert_called_once()


async def test_attachment_query(async_client):
    with patch("server.main.run_attachment_agent", new=AsyncMock(return_value="Q3 was $5M.")):
        resp = await async_client.post(
            "/attachments/query",
            json={"attachment_id": "att1", "message_id": "msg1", "query": "What were Q3 revenues?"},
        )
    assert resp.status_code == 200
    assert resp.json()["answer"] == "Q3 was $5M."


async def test_get_message_not_found(async_client, mock_nylas):
    mock_nylas.messages.find.side_effect = Exception("Not found")
    resp = await async_client.get("/messages/missing")
    assert resp.status_code == 404
