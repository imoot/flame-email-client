import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from server.bot_tools import (
    show_list_view,
    send_message,
    delete_message,
    ask_attachment_agent,
    _pending_confirmations,
    _confirmation_results,
)


async def test_show_list_view_calls_backend_and_pushes_frame():
    params = MagicMock()
    params.llm.queue_frame = AsyncMock()
    params.result_callback = AsyncMock()

    mock_response = {"messages": [{"id": "m1", "subject": "Hello"}], "total": 1}
    with patch("server.bot_tools.httpx.AsyncClient") as mock_http:
        mock_http.return_value.__aenter__.return_value.get = AsyncMock(
            return_value=MagicMock(json=lambda: mock_response, raise_for_status=lambda: None)
        )
        await show_list_view(params, query_label="Inbox", in_folder="inbox")

    params.llm.queue_frame.assert_called_once()
    pushed = params.llm.queue_frame.call_args[0][0]
    assert pushed.data["type"] == "navigate"
    assert pushed.data["data"]["view"] == "list"
    params.result_callback.assert_called_once_with("success")


async def test_send_message_confirmed():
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
    params.result_callback.assert_called_once_with("Message sent.")


async def test_delete_message_cancelled():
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

    params.result_callback.assert_called_once_with("Deletion cancelled.")


async def test_ask_attachment_agent_returns_answer_via_callback():
    params = MagicMock()
    params.result_callback = AsyncMock()

    with patch("server.bot_tools.httpx.AsyncClient") as mock_http:
        mock_http.return_value.__aenter__.return_value.post = AsyncMock(
            return_value=MagicMock(
                json=lambda: {"answer": "doc summary"}, raise_for_status=lambda: None
            )
        )
        await ask_attachment_agent(params, attachment_id="att1", message_id="msg1", query="summarize")

    params.result_callback.assert_called_once_with("doc summary")
