import asyncio
import os
import uuid

import httpx
from loguru import logger
from pipecat.processors.frameworks.rtvi import RTVIServerMessageFrame
from pipecat.services.llm_service import FunctionCallParams
from server.attachment_agent import run_attachment_agent

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")

# Pending confirmation events keyed by confirm_id
_pending_confirmations: dict[str, asyncio.Event] = {}
_confirmation_results: dict[str, bool] = {}


async def show_list_view(
    params: FunctionCallParams,
    query_label: str,
    subject: str | None = None,
    from_address: str | None = None,
    to_address: str | None = None,
    in_folder: str | None = None,
    unread: bool | None = None,
    starred: bool | None = None,
    limit: int = 10,
) -> None:
    """Display a list of emails matching the given search criteria. Call this when the user asks to see emails, search, or browse their inbox.

    Args:
        query_label: Human-readable label for the header, e.g. 'Inbox' or 'From: john@google.com'
        subject: Filter by subject text
        from_address: Filter by sender address
        to_address: Filter by recipient address
        in_folder: Folder name, e.g. 'inbox', 'sent', 'trash'
        unread: Filter to unread messages only
        starred: Filter to starred messages only
        limit: Maximum number of messages to return
    """
    query_params: dict = {"limit": limit}
    if subject:
        query_params["subject"] = subject
    if from_address:
        query_params["from_address"] = from_address
    if to_address:
        query_params["to_address"] = to_address
    if in_folder:
        query_params["in_folder"] = in_folder
    if unread is not None:
        query_params["unread"] = unread
    if starred is not None:
        query_params["starred"] = starred

    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{BACKEND_URL}/messages", params=query_params)
            resp.raise_for_status()
            data = resp.json()
    except Exception as e:
        logger.error(f"show_list_view backend error: {e}")
        data = {"messages": [], "total": 0}

    await params.llm.queue_frame(RTVIServerMessageFrame(
        data={
            "type": "navigate",
            "data": {
                "view": "list",
                "query_label": query_label,
                "messages": data.get("messages", []),
                "total": data.get("total", 0),
            },
        },
    ))
    await params.result_callback(data)


async def show_message_view(
    params: FunctionCallParams,
    message_id: str,
) -> None:
    """Display the full content of a specific email message.

    Args:
        message_id: The ID of the message to display
    """
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{BACKEND_URL}/messages/{message_id}")
            resp.raise_for_status()
            message = resp.json()
    except Exception as e:
        logger.error(f"show_message_view backend error: {e}")
        message = {}

    await params.llm.queue_frame(RTVIServerMessageFrame(
        data={"type": "navigate", "data": {"view": "message", "message": message}},
    ))
    await params.result_callback(message)


async def show_composition_view(
    params: FunctionCallParams,
    to: str = "",
    cc: str = "",
    bcc: str = "",
    subject: str = "",
    body: str = "",
) -> None:
    """Open the email composition view, optionally pre-populated with recipient and content.

    Args:
        to: Recipient email address(es)
        cc: CC email address(es)
        bcc: BCC email address(es)
        subject: Email subject line
        body: Email body text
    """
    draft = {"to": to, "cc": cc, "bcc": bcc, "subject": subject, "body": body}
    await params.llm.queue_frame(RTVIServerMessageFrame(
        data={"type": "navigate", "data": {"view": "composition", "draft": draft}},
    ))
    await params.result_callback(draft)


async def update_composition(
    params: FunctionCallParams,
    field: str,
    value: str,
) -> None:
    """Update a single field in the currently open composition view. Use this as the user dictates parts of their email.

    Args:
        field: The field to update. One of: to, cc, bcc, subject, body
        value: The new value for the field
    """
    data={"type": "update_draft", "data": {"field": field, "value": value}}
    await params.llm.queue_frame(RTVIServerMessageFrame(
        data=data,
    ))
    await params.result_callback(data)


async def send_message(
    params: FunctionCallParams,
    to: str,
    subject: str,
    body: str,
    cc: str = "",
    bcc: str = "",
) -> None:
    """Send the currently composed email. This will show a confirmation dialog the user must accept.

    Args:
        to: Recipient email address(es)
        subject: Email subject line
        body: Email body text
        cc: CC email address(es)
        bcc: BCC email address(es)
    """
    confirm_id = str(uuid.uuid4())
    event = asyncio.Event()
    _pending_confirmations[confirm_id] = event

    await params.llm.queue_frame(RTVIServerMessageFrame(
        data={
            "type": "confirm_send",
            "data": {"to": to, "cc": cc, "bcc": bcc, "subject": subject, "body": body, "confirm_id": confirm_id},
        },
    ))
    await event.wait()
    confirmed = _confirmation_results.pop(confirm_id, False)
    _pending_confirmations.pop(confirm_id, None)

    if confirmed:
        def parse_recipients(field_val: str) -> list:
            if not field_val:
                return []
            return [{"name": "", "email": e.strip()} for e in field_val.split(",") if e.strip()]

        payload = {
            "to": parse_recipients(to),
            "cc": parse_recipients(cc),
            "bcc": parse_recipients(bcc),
            "subject": subject,
            "body": body,
        }
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(f"{BACKEND_URL}/messages", json=payload)
                resp.raise_for_status()
        except Exception as e:
            logger.error(f"send_message backend error: {e}")
        await params.result_callback({"result": "Message sent successfully.", "instruction": "This action may have caused the current view to become stale.  Update the current view for the user."})
    else:
        await params.result_callback({"result": "Send message action cancelled."})


async def delete_message(
    params: FunctionCallParams,
    message_id: str,
    subject: str,
) -> None:
    """Delete a specific email message after user confirmation.

    Args:
        message_id: The ID of the message to delete
        subject: Subject line of the message, shown in confirmation dialog
    """
    confirm_id = str(uuid.uuid4())
    event = asyncio.Event()
    _pending_confirmations[confirm_id] = event

    await params.llm.queue_frame(RTVIServerMessageFrame(
        data={"type": "confirm_delete", "data": {"message_id": message_id, "subject": subject, "confirm_id": confirm_id}},
    ))
    await event.wait()
    confirmed = _confirmation_results.pop(confirm_id, False)
    _pending_confirmations.pop(confirm_id, None)

    if confirmed:
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.delete(f"{BACKEND_URL}/messages/{message_id}")
                resp.raise_for_status()
        except Exception as e:
            logger.error(f"delete_message backend error: {e}")
        await params.result_callback({"result": "Message deleted successfully.", "instruction": "This action may have caused the current view to become stale.  Update the current view for the user."})
    else:
        await params.result_callback({"result": "Delete message action cancelled."})


async def ask_attachment_agent(
    params: FunctionCallParams,
    attachment_id: str,
    message_id: str,
    query: str,
) -> None:
    """Ask a question about the content of an email attachment. Use this when the user wants to know what is inside an attached file.

    Args:
        attachment_id: The ID of the attachment to analyze. This is NOT the filename. This is the ID assigned in the attachment metadata.
        message_id: The ID of the message that contains the attachment
        query: The user's question about the attachment content
    """
    try:
        loop = asyncio.get_running_loop()
        answer = await loop.run_in_executor(
            None, run_attachment_agent, attachment_id, message_id, query
        )
    except Exception as e:
        logger.error(f"ask_attachment_agent error: {e}")
        answer = "I encountered an error while analyzing the document."

    logger.debug(f"ask_attachment_agent: answer={answer}")
    await params.result_callback({"result": answer})
