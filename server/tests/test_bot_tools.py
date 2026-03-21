import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from server.bot import (
    show_list_view,
    send_message,
    delete_message,
    ask_attachment_agent,
    _pending_confirmations,
    _confirmation_results,
)


async def test_show_list_view_calls_backend_and_pushes_frame():
    params = MagicMock()
    params.arguments = {"query_label": "Inbox", "in_folder": "inbox"}
    params.llm.queue_frame = AsyncMock()

    mock_response = {"messages": [{"id": "m1", "subject": "Hello"}], "total": 1}
    with patch("server.bot.httpx.AsyncClient") as mock_http:
        mock_http.return_value.__aenter__.return_value.get = AsyncMock(
            return_value=MagicMock(json=lambda: mock_response, raise_for_status=lambda: None)
        )
        await show_list_view(params)

    params.llm.queue_frame.assert_called_once()
    pushed = params.llm.queue_frame.call_args[0][0]
    assert pushed.type == "navigate"
    assert pushed.data["view"] == "list"


async def test_send_message_confirmed():
    params = MagicMock()
    params.arguments = {"to": "bob@example.com", "subject": "Hi", "body": "Hello"}
    params.llm.queue_frame = AsyncMock()

    async def simulate_confirm():
        await asyncio.sleep(0.01)
        confirm_id = list(_pending_confirmations.keys())[0]
        _confirmation_results[confirm_id] = True
        _pending_confirmations[confirm_id].set()

    with patch("server.bot.httpx.AsyncClient") as mock_http:
        mock_http.return_value.__aenter__.return_value.post = AsyncMock(
            return_value=MagicMock(raise_for_status=lambda: None)
        )
        asyncio.create_task(simulate_confirm())
        await send_message(params)

    calls = [c[0][0].type for c in params.llm.queue_frame.call_args_list if hasattr(c[0][0], "type")]
    assert "confirm_send" in calls


async def test_delete_message_cancelled():
    params = MagicMock()
    params.arguments = {"message_id": "m1", "subject": "Re: Lunch"}
    params.llm.queue_frame = AsyncMock()

    async def simulate_cancel():
        await asyncio.sleep(0.01)
        confirm_id = list(_pending_confirmations.keys())[0]
        _confirmation_results[confirm_id] = False
        _pending_confirmations[confirm_id].set()

    asyncio.create_task(simulate_cancel())
    await delete_message(params)

    tts_frames = [
        c[0][0]
        for c in params.llm.queue_frame.call_args_list
        if hasattr(c[0][0], "__class__") and "TTSSpeakFrame" in type(c[0][0]).__name__
    ]
    assert any("cancelled" in f.text.lower() for f in tts_frames)


async def test_ask_attachment_agent_pushes_tts_first():
    params = MagicMock()
    params.arguments = {"attachment_id": "att1", "message_id": "msg1", "query": "summarize"}
    frames_pushed = []
    params.llm.queue_frame = AsyncMock(side_effect=lambda f: frames_pushed.append(f))

    with patch("server.bot.httpx.AsyncClient") as mock_http:
        mock_http.return_value.__aenter__.return_value.post = AsyncMock(
            return_value=MagicMock(
                json=lambda: {"answer": "doc summary"}, raise_for_status=lambda: None
            )
        )
        await ask_attachment_agent(params)

    assert "analyze" in frames_pushed[0].text.lower()
