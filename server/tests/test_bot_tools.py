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


async def test_show_list_view_calls_nylas_and_pushes_frame():
    set_grant_id(TEST_GRANT_ID)
    params = MagicMock()
    params.llm.queue_frame = AsyncMock()
    params.result_callback = AsyncMock()

    mock_response = {"messages": [{"id": "m1", "subject": "Hello"}], "next_cursor": None}
    with patch("server.nylas_client.client") as mock_client:
        mock_result = MagicMock()
        mock_result.data = []
        mock_result.next_cursor = None
        mock_client.messages.list.return_value = mock_result

        with patch("server.bot_tools.list_messages", return_value=mock_response) as mock_list:
            controller = ListViewController()
            await controller.show_list_view(params, query_label="Inbox", in_folder="inbox")

        # Verify grant_id was passed
        call_args = mock_list.call_args
        assert call_args[0][0] == TEST_GRANT_ID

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

    with patch("server.bot_tools.send_email") as mock_send:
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

    with patch("server.bot_tools.delete_email") as mock_delete:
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
