import asyncio
import os
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

import aiohttp
from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pipecat.transports.daily.utils import DailyRESTHelper, DailyRoomParams, DailyRoomProperties

from .nylas_client import client as nylas, GRANT_ID
from .attachment_agent import run_attachment_agent

load_dotenv(override=True)

MAX_SESSION_TIME = 5 * 60  # seconds
daily_helpers: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    aiohttp_session = aiohttp.ClientSession()
    daily_helpers["rest"] = DailyRESTHelper(
        daily_api_key=os.getenv("DAILY_API_KEY", ""),
        daily_api_url=os.getenv("DAILY_API_URL", "https://api.daily.co/v1"),
        aiohttp_session=aiohttp_session,
    )
    yield
    await aiohttp_session.close()


app = FastAPI(title="Flame API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/start")
async def start_bot(background_tasks: BackgroundTasks):
    from .bot import run_bot_session

    room = await daily_helpers["rest"].create_room(
        DailyRoomParams(properties=DailyRoomProperties())
    )
    bot_token = await daily_helpers["rest"].get_token(room.url, MAX_SESSION_TIME)
    user_token = await daily_helpers["rest"].get_token(room.url, MAX_SESSION_TIME)

    background_tasks.add_task(run_bot_session, room.url, bot_token)

    return {"room_url": room.url, "token": user_token}


def _format_email_address(addr) -> dict:
    return {"name": addr.name or "", "email": addr.email or ""}


def _format_attachment_summary(att) -> dict:
    return {"id": att.id, "filename": att.filename or ""}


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


@app.get("/messages")
async def list_messages(
    subject: Optional[str] = None,
    from_address: Optional[str] = None,
    to_address: Optional[str] = None,
    cc_address: Optional[str] = None,
    bcc_address: Optional[str] = None,
    in_folder: Optional[str] = "inbox",
    unread: Optional[bool] = None,
    starred: Optional[bool] = None,
    filename: Optional[str] = None,
    any_email: Optional[str] = None,
    limit: int = Query(default=10, le=50),
    offset: int = Query(default=0),
):
    query_params = {"limit": limit, "offset": offset}
    if subject:
        query_params["subject"] = subject
    if from_address:
        query_params["from"] = from_address
    if to_address:
        query_params["to"] = to_address
    if cc_address:
        query_params["cc"] = cc_address
    if bcc_address:
        query_params["bcc"] = bcc_address
    if in_folder:
        query_params["in"] = in_folder
    if unread is not None:
        query_params["unread"] = unread
    if starred is not None:
        query_params["starred"] = starred
    if filename:
        query_params["filename"] = filename
    if any_email:
        query_params["any_email"] = any_email

    result = nylas.messages.list(identifier=GRANT_ID, query_params=query_params)
    messages = []
    for m in result.data:
        messages.append({
            "id": m.id,
            "subject": m.subject or "",
            "from": [_format_email_address(a) for a in (m.from_ or [])],
            "date": _ts_to_iso(m.date),
            "attachments": [_format_attachment_summary(a) for a in (m.attachments or [])],
        })

    # Attempt to get total count; Nylas v3 may provide it via request_id or not
    total = len(messages)
    if hasattr(result, 'count') and result.count is not None:
        total = result.count

    return {"messages": messages, "total": total}


@app.get("/messages/{message_id}")
async def get_message(message_id: str):
    try:
        result = nylas.messages.find(identifier=GRANT_ID, message_id=message_id)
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
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.delete("/messages/{message_id}", status_code=204)
async def delete_message(message_id: str):
    try:
        nylas.messages.destroy(identifier=GRANT_ID, message_id=message_id)
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))
    return Response(status_code=204)


class EmailAddress(BaseModel):
    name: str = ""
    email: str


class SendMessageRequest(BaseModel):
    to: list[EmailAddress]
    cc: list[EmailAddress] = []
    bcc: list[EmailAddress] = []
    subject: str
    body: str


@app.post("/messages", status_code=201)
async def send_message(payload: SendMessageRequest):
    request_body = {
        "to": [{"name": a.name, "email": a.email} for a in payload.to],
        "cc": [{"name": a.name, "email": a.email} for a in payload.cc],
        "bcc": [{"name": a.name, "email": a.email} for a in payload.bcc],
        "subject": payload.subject,
        "body": payload.body,
    }
    result = nylas.messages.send(identifier=GRANT_ID, request_body=request_body)
    m = result.data
    return {
        "id": m.id,
        "subject": m.subject or "",
    }


class AttachmentQueryRequest(BaseModel):
    attachment_id: str
    message_id: str
    query: str


@app.post("/attachments/query")
async def query_attachment(payload: AttachmentQueryRequest):
    answer = await run_attachment_agent(
        attachment_id=payload.attachment_id,
        message_id=payload.message_id,
        query=payload.query,
    )
    return {"answer": answer}
