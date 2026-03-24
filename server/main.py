import asyncio
import os
from contextlib import asynccontextmanager

import aiohttp
from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pipecat.transports.daily.utils import DailyRESTHelper, DailyRoomParams, DailyRoomProperties

from .nylas_client import client as nylas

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


class StartRequest(BaseModel):
    grant_id: str


@app.post("/start")
async def start_bot(body: StartRequest, background_tasks: BackgroundTasks):
    from .bot import run_bot_session

    if not body.grant_id:
        raise HTTPException(status_code=401, detail="grant_id is required")

    room = await daily_helpers["rest"].create_room(
        DailyRoomParams(properties=DailyRoomProperties())
    )
    bot_token = await daily_helpers["rest"].get_token(room.url, MAX_SESSION_TIME)
    user_token = await daily_helpers["rest"].get_token(room.url, MAX_SESSION_TIME)

    background_tasks.add_task(run_bot_session, room.url, bot_token, body.grant_id)

    return {"room_url": room.url, "token": user_token}


NYLAS_CLIENT_ID = os.getenv("NYLAS_CLIENT_ID", "")
NYLAS_REDIRECT_URI = os.getenv("NYLAS_REDIRECT_URI", "http://localhost:3000/api/auth/callback")


@app.get("/auth/url")
async def get_auth_url():
    if not NYLAS_CLIENT_ID:
        raise HTTPException(status_code=500, detail="NYLAS_CLIENT_ID not configured")
    try:
        auth_url = nylas.auth.url_for_oauth2({
            "client_id": NYLAS_CLIENT_ID,
            "redirect_uri": NYLAS_REDIRECT_URI,
        })
        return {"auth_url": auth_url}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Nylas auth URL error: {e}")


@app.get("/auth/exchange")
async def exchange_code(code: str):
    if not NYLAS_CLIENT_ID:
        raise HTTPException(status_code=500, detail="NYLAS_CLIENT_ID not configured")
    try:
        exchange = nylas.auth.exchange_code_for_token({
            "client_id": NYLAS_CLIENT_ID,
            "client_secret": os.getenv("NYLAS_API_KEY", ""),
            "redirect_uri": NYLAS_REDIRECT_URI,
            "code": code,
        })
        return {"grant_id": exchange.grant_id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
