import nylas
import os
from datetime import datetime
from dotenv import load_dotenv

load_dotenv(override=True)

client = nylas.Client(api_key=os.getenv("NYLAS_API_KEY"))


def download_attachment(attachment_id: str, message_id: str, grant_id: str) -> bytes:
    attachment_data = client.attachments.download_bytes(
        grant_id,
        attachment_id,
        query_params={"message_id": message_id},
    )
    return attachment_data


def _format_email_address(addr) -> dict:
    return {"name": addr.get("name") or "", "email": addr.get("email") or ""}


def _format_attachment_full(att) -> dict:
    return {
        "id": att.id,
        "filename": att.filename or "",
        "size": att.size or 0,
        "content_type": att.content_type or "",
    }


def _ts_to_iso(ts) -> str:
    if ts is None:
        return ""
    try:
        return datetime.utcfromtimestamp(int(ts)).isoformat() + "Z"
    except Exception:
        return str(ts)


def list_messages(
    grant_id: str,
    limit: int = 10,
    page_token: str | None = None,
    subject: str | None = None,
    from_address: str | None = None,
    to_address: str | None = None,
    in_folder: str | None = None,
    unread: bool | None = None,
    starred: bool | None = None,
) -> dict:
    query_params: dict = {"limit": limit}
    if subject:
        query_params["subject"] = subject
    if from_address:
        query_params["from"] = from_address
    if to_address:
        query_params["to"] = to_address
    if in_folder:
        query_params["in"] = in_folder.upper()
    if unread is not None:
        query_params["unread"] = unread
    if starred is not None:
        query_params["starred"] = starred
    if page_token:
        query_params["page_token"] = page_token

    result = client.messages.list(grant_id, query_params=query_params)
    messages = []
    for m in result.data:
        messages.append({
            "id": m.id,
            "subject": m.subject or "",
            "from": [_format_email_address(a) for a in (m.from_ or [])],
            "date": _ts_to_iso(m.date),
            "attachments": [_format_attachment_full(a) for a in (m.attachments or [])],
        })
    return {"messages": messages, "next_cursor": result.next_cursor}


def get_message(grant_id: str, message_id: str) -> dict:
    result = client.messages.find(grant_id, message_id)
    m = result.data
    return {
        "id": m.id,
        "subject": m.subject or "",
        "from": [_format_email_address(a) for a in (m.from_ or [])],
        "to": [_format_email_address(a) for a in (m.to or [])],
        "cc": [_format_email_address(a) for a in (m.cc or [])],
        "bcc": [_format_email_address(a) for a in (m.bcc or [])],
        "date": _ts_to_iso(m.date),
        "body": m.body or "",
        "attachments": [_format_attachment_full(a) for a in (m.attachments or [])],
    }


def send_email(
    grant_id: str,
    to: list,
    cc: list,
    bcc: list,
    subject: str,
    body: str,
) -> dict:
    request_body = {
        "to": to,
        "cc": cc,
        "bcc": bcc,
        "subject": subject,
        "body": body,
    }
    result = client.messages.send(grant_id, request_body=request_body)
    m = result.data
    return {"id": m.id, "subject": m.subject or ""}


def delete_email(grant_id: str, message_id: str) -> None:
    client.messages.destroy(grant_id, message_id)
