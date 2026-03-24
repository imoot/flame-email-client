import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

import server.bot_tools as bot_tools
from server.bot_tools import (
    ListViewController,
    send_message,
    delete_message,
    ask_attachment_agent,
    set_grant_id,
    _pending_confirmations,
    _confirmation_results,
)

TEST_GRANT_ID = "test-grant-id"


async def test_show_list_view_calls_backend_and_pushes_frame():
    set_grant_id(TEST_GRANT_ID)
    params = MagicMock()
    params.llm.queue_frame = AsyncMock()
    params.result_callback = AsyncMock()

    mock_response = {"messages": [{"id": "m1", "subject": "Hello"}], "next_cursor": None}
    with patch("server.bot_tools.httpx.AsyncClient") as mock_http:
        mock_get = AsyncMock(
            return_value=MagicMock(json=lambda: mock_response, raise_for_status=lambda: None)
        )
        mock_http.return_value.__aenter__.return_value.get = mock_get
        controller = ListViewController()
        await controller.show_list_view(params, query_label="Inbox", in_folder="inbox")

    # Verify X-Grant-ID header was passed
    call_kwargs = mock_get.call_args[1]
    assert call_kwargs.get("headers", {}).get("X-Grant-ID") == TEST_GRANT_ID

    params.llm.queue_frame.assert_called_once()
    pushed = params.llm.queue_frame.call_args[0][0]
    assert pushed.data["type"] == "navigate"
    assert pushed.data["data"]["view"] == "list"
    assert pushed.data["data"]["page"] == 1
    assert pushed.data["data"]["has_more"] is False
    params.result_callback.assert_called_once_with({"messages": [{"id": "m1", "subject": "Hello"}], "page": 1, "has_more": False})


async def test_send_message_confirmed():
    set_grant_id(TEST_GRANT_ID)
    params = MagicMock()
    params.llm.queue_frame = AsyncMock()
    params.result_callback = AsyncMock()

    async def simulate_confirm():
        await asyncio.sleep(0.01)
        confirm_id = list(_pending_confirmations.keys())[0]
        _confirmation_results[confirm_id] = True
        _pending_confirmations[confirm_id].set()

    with patch("server.bot_tools.httpx.AsyncClient") as mock_http:
        mock_http.return_value.__aenter__.return_value.post = AsyncMock(
            return_value=MagicMock(raise_for_status=lambda: None)
        )
        asyncio.create_task(simulate_confirm())
        await send_message(params, to="bob@example.com", subject="Hi", body="Hello")

    calls = [
        c[0][0].data["type"]
        for c in params.llm.queue_frame.call_args_list
        if hasattr(c[0][0], "data") and isinstance(c[0][0].data, dict) and "type" in c[0][0].data
    ]
    assert "confirm_send" in calls
    params.result_callback.assert_called_once_with({"result": "Message sent successfully.", "instruction": "This action may have caused the current view to become stale.  Update the current view for the user."})


async def test_delete_message_cancelled():
    set_grant_id(TEST_GRANT_ID)
    params = MagicMock()
    params.llm.queue_frame = AsyncMock()
    params.result_callback = AsyncMock()

    async def simulate_cancel():
        await asyncio.sleep(0.01)
        confirm_id = list(_pending_confirmations.keys())[0]
        _confirmation_results[confirm_id] = False
        _pending_confirmations[confirm_id].set()

    asyncio.create_task(simulate_cancel())
    await delete_message(params, message_id="m1", subject="Re: Lunch")

    params.result_callback.assert_called_once_with({"result": "Delete message action cancelled."})


async def test_delete_message_confirmed():
    set_grant_id(TEST_GRANT_ID)
    params = MagicMock()
    params.llm.queue_frame = AsyncMock()
    params.result_callback = AsyncMock()

    async def simulate_confirm():
        await asyncio.sleep(0.01)
        confirm_id = list(_pending_confirmations.keys())[0]
        _confirmation_results[confirm_id] = True
        _pending_confirmations[confirm_id].set()

    with patch("server.bot_tools.httpx.AsyncClient") as mock_http:
        mock_http.return_value.__aenter__.return_value.delete = AsyncMock(
            return_value=MagicMock(raise_for_status=lambda: None)
        )
        asyncio.create_task(simulate_confirm())
        await delete_message(params, message_id="m1", subject="Re: Lunch")

    calls = [
        c[0][0].data["type"]
        for c in params.llm.queue_frame.call_args_list
        if hasattr(c[0][0], "data") and isinstance(c[0][0].data, dict) and "type" in c[0][0].data
    ]
    assert "confirm_delete" in calls
    params.result_callback.assert_called_once_with({"result": "Message deleted successfully.", "instruction": "This action may have caused the current view to become stale.  Update the current view for the user."})


async def test_ask_attachment_agent_returns_answer_via_callback():
    params = MagicMock()
    params.result_callback = AsyncMock()

    with patch("server.bot_tools.run_attachment_agent", return_value="doc summary"):
        await ask_attachment_agent(params, attachment_id="att1", message_id="msg1", query="summarize")

    params.result_callback.assert_called_once_with({"result": "doc summary"})
