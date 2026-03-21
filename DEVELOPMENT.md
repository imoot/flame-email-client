# Development Guide

## Project structure

```
flame/
├── server/                        # FastAPI backend — email API + voice bot
│   ├── __init__.py
│   ├── main.py                    # Route handlers + bot session launcher
│   ├── bot.py                     # Pipecat pipeline and LLM tools
│   ├── nylas_client.py            # Nylas SDK wrapper
│   ├── attachment_agent.py        # LangChain RAG pipeline
│   ├── pyproject.toml
│   ├── uv.lock
│   ├── pytest.ini
│   ├── .env
│   └── tests/
│       ├── conftest.py
│       ├── test_routes.py
│       ├── test_bot_gate.py
│       ├── test_bot_tools.py
│       ├── test_attachment_agent.py
│       └── test_nylas_client.py
│
├── client/                        # Next.js frontend
│   ├── .env
│   └── src/
│       ├── types.ts               # Shared TypeScript interfaces
│       ├── __mocks__/
│       │   └── @pipecat-ai/
│       │       └── client-react.ts
│       ├── __tests__/
│       │   ├── App.test.tsx
│       │   ├── ListView.test.tsx
│       │   ├── MessageView.test.tsx
│       │   ├── CompositionView.test.tsx
│       │   └── ConfirmDialog.test.tsx
│       └── app/
│           ├── layout.tsx
│           ├── page.tsx
│           ├── globals.css
│           ├── api/connect/
│           │   └── route.ts       # Proxies bot start requests to /start
│           └── components/
│               ├── App.tsx
│               ├── ListView.tsx
│               ├── MessageView.tsx
│               ├── CompositionView.tsx
│               └── ConfirmDialog.tsx
│
└── examples/                      # Reference implementations (do not modify)
    └── pipecat-examples/
        └── push-to-talk/
```

---

## How the pieces connect

### Startup sequence

1. The Next.js app mounts and `POST`s to `/api/connect`.
2. The Next.js route handler (`client/src/app/api/connect/route.ts`) forwards the request to `BOT_START_URL` — the FastAPI server's `POST /start` endpoint.
3. `POST /start` creates a Daily WebRTC room via `DailyRESTHelper`, mints a user token and a bot token, fires `run_bot_session(room_url, bot_token)` as an asyncio background task, and returns `{room_url, token: user_token}` to the frontend.
4. The browser joins the Daily room using the returned credentials.
5. `on_client_connected` fires in `server/bot.py` → fetches the inbox from `GET /messages` → injects it into the LLM context → the LLM greets the user.

### Bot session lifecycle (`server/main.py` + `server/bot.py`)

`POST /start` in `server/main.py` is the entry point for each user session. It delegates to `run_bot_session(room_url, token)` in `server/bot.py`, which instantiates a `DailyTransport` and calls `run_bot(transport)`. The `DailyRESTHelper` is initialised once at server startup inside a FastAPI lifespan context manager and shared across all sessions.

Multiple concurrent sessions are supported — each gets its own Daily room, its own `PipelineTask`, and its own set of `asyncio.Event` objects for confirmation flows.

### Voice pipeline (`server/bot.py`)

```
transport.input()
  → PushToTalkGate        # suppresses audio frames while button is not held
  → DeepgramSTTService    # speech → text
  → LLMContextAggregator  # builds message history
  → OpenAILLMService      # GPT-4o with function calling
  → DeepgramTTSService    # text → speech
  → transport.output()
  → LLMContextAggregator  # records assistant turn
```

`PushToTalkGate` drops `InputAudioRawFrame`, `UserStartedSpeakingFrame`, and `InterruptionFrame` whenever the gate is closed. It opens on `RTVIClientMessageFrame(type="push_to_talk", data={"state": "start"})` and closes on `"stop"`.

### RTVI message protocol

The bot and frontend communicate over the WebRTC data channel using RTVI messages.

**Bot → browser** (`RTVIServerMessageFrame`):

| `type` | Effect |
|---|---|
| `navigate` | Switch to list, message, or composition view |
| `update_draft` | Merge a single field into the current draft |
| `confirm_send` | Show the send confirmation dialog |
| `confirm_delete` | Show the delete confirmation dialog |

**Browser → bot** (`sendClientMessage`):

| `type` | When |
|---|---|
| `push_to_talk` | PTT button press / release |
| `confirm_result` | User clicks Confirm or Cancel in a dialog |

### LLM tools

All tools are registered on `OpenAILLMService` and run as async functions in `server/bot.py`. Tools that require user confirmation (`send_message`, `delete_message`) use an `asyncio.Event` to suspend execution until the browser sends back a `confirm_result` message.

| Tool | What it does |
|---|---|
| `show_list_view` | Fetches `GET /messages` and sends a `navigate` frame |
| `show_message_view` | Fetches `GET /messages/{id}` and sends a `navigate` frame |
| `show_composition_view` | Sends a `navigate` frame with an empty or pre-filled draft |
| `update_composition` | Sends an `update_draft` frame to update one field |
| `send_message` | Sends `confirm_send`, awaits confirmation, then `POST /messages` |
| `delete_message` | Sends `confirm_delete`, awaits confirmation, then `DELETE /messages/{id}` |
| `ask_attachment_agent` | Speaks a loading message, then `POST /attachments/query` |

### Attachment agent (`server/attachment_agent.py`)

Routes on `content_type`:
- **Image** (`image/*`) — encodes bytes as base64 and passes directly to GPT-4o as a multimodal message.
- **Document** (everything else) — partitions with Unstructured, chunks by title, embeds with `text-embedding-3-small`, stores in an in-memory FAISS index, and answers via a RAG chain.

### Email API (`server/main.py` + `server/nylas_client.py`)

A thin FastAPI wrapper over the Nylas v3 Python SDK. All calls use `identifier=GRANT_ID`. The `from_` attribute on Nylas message objects maps to the `from` key in API responses.

---

## Running locally (without Docker)

If you prefer to run outside Docker:

**1. Set up environment files:**

Copy the root `.env.example` to `server/.env` and fill in your secrets:

```bash
cp .env.example server/.env
```

Edit `server/.env` and replace the placeholder values:

```
NYLAS_API_KEY=your_nylas_api_key
NYLAS_GRANT_ID=your_nylas_grant_id
OPENAI_API_KEY=your_openai_api_key
DEEPGRAM_API_KEY=your_deepgram_api_key
DAILY_API_KEY=your_daily_api_key
```

Create `client/.env` with the following (these defaults work for local development without any changes):

```bash
cat > client/.env <<'EOF'
BOT_START_URL=http://localhost:8000/start
NEXT_PUBLIC_API_URL=http://localhost:8000
EOF
```

> **Note:** `BOT_START_URL` is read server-side by the Next.js route handler; `NEXT_PUBLIC_API_URL` is inlined into the browser bundle at build time. Both point to `localhost:8000` for local runs. Do not commit either `.env` file — only `.env.example` is tracked.

**2. Start the backend:**

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) if you don't have it (`curl -LsSf https://astral.sh/uv/install.sh | sh`), then:

```bash
cd server && uv sync
# Run from project root (flame/):
uv run --project server uvicorn server.main:app --host 0.0.0.0 --port 8000 --reload
```

`uv sync` creates a `.venv` in `server/` and installs all dependencies (including the `test` group). If a `uv.lock` file is present it will be used for reproducible installs; otherwise uv generates one automatically.

**3. Start the frontend** (separate terminal):

```bash
cd client
npm install
npm run dev
```

---

## Running the tests

All Python tests live in `server/tests/` and are run from the `server/` directory.

### Server tests (pytest)

```bash
cd server
uv sync
uv run pytest tests/ -v
```

`pytest.ini` sets `asyncio_mode = auto`, so all `async def test_*` functions run without a decorator.

**What is tested:**

- `test_routes.py` — all FastAPI endpoints via `httpx.AsyncClient` with a mocked Nylas client. Covers happy paths and the 404 error case.
- `test_bot_gate.py` — verifies `PushToTalkGate` suppresses audio when closed, opens on a `push_to_talk` start message, passes audio when open, and closes on stop.
- `test_bot_tools.py` — verifies `show_list_view` calls the backend and pushes a `navigate` frame; `send_message` suspends until confirmation and then posts; `delete_message` speaks "cancelled" on denial; `ask_attachment_agent` pushes the loading TTS frame before calling the backend.
- `test_attachment_agent.py` — RAG document pipeline, multimodal image path, and the image/document routing branch.
- `test_nylas_client.py` — verifies the module exports the expected names.

The `mock_nylas` fixture in `conftest.py` patches `server.nylas_client.client`, which propagates to `server.main` and `server.attachment_agent` through their imports. Bot tool tests patch `server.bot.httpx.AsyncClient` to intercept HTTP calls to the email API.

The tool tests drive the `asyncio.Event` confirmation pattern by creating a background task that fires the event after a short sleep.

### Frontend tests (Jest)

```bash
cd client
npm test
```

**What is tested:**

- `ListView.test.tsx` — renders header, sender, subject, attachment filenames, and pagination controls.
- `MessageView.test.tsx` — renders subject, sender address, and attachment chip.
- `CompositionView.test.tsx` — renders To, Subject, and body fields.
- `ConfirmDialog.test.tsx` — shows subject text; Confirm button calls `onConfirm` and sends `confirm_result {confirmed: true}`; Cancel button calls `onCancel` and sends `confirm_result {confirmed: false}`.
- `App.test.tsx` — initial list view renders; baseline rendering checks.

The `@pipecat-ai/client-react` mock lives at `src/__mocks__/@pipecat-ai/client-react.ts` and is picked up automatically by Jest via the `moduleNameMapper` in `jest.config.ts`.

---

## Environment variables reference

### Root `.env` (Docker) / `server/.env` (local)

When running via Docker Compose, all server secrets are read from `.env` at the project root. When running locally, place the same variables in `server/.env`.

| Variable | Description |
|---|---|
| `NYLAS_API_KEY` | Nylas API key |
| `NYLAS_GRANT_ID` | Grant ID of the connected email account |
| `OPENAI_API_KEY` | OpenAI API key (LLM + attachment agent) |
| `DEEPGRAM_API_KEY` | Deepgram API key (STT + TTS) |
| `DAILY_API_KEY` | Daily API key (WebRTC room creation) |
| `DAILY_API_URL` | Daily REST API base URL (default: `https://api.daily.co/v1`) |

### `client/.env` (local only)

These are set automatically by `docker-compose.yml` when running via Docker.

| Variable | Description |
|---|---|
| `BOT_START_URL` | URL the Next.js route handler POSTs to start a bot session (default: `http://localhost:8000/start`; Docker: `http://server:8000/start`) |
| `NEXT_PUBLIC_API_URL` | Public URL of the backend as seen from the browser (default: `http://localhost:8000`) |
