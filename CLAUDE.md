# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What is Flame

Flame is a voice-controlled email client with a fully voice-driven interface to Gmail/Outlook. Users interact via push-to-talk (PTT) for voice commands, with confirmation dialogs for send/delete. It uses WebRTC (Daily.co) for real-time voice streaming and an LLM-powered conversational interface.

## Commands

### Docker (recommended)
```bash
docker compose up --build   # First run
docker compose up           # Subsequent runs
docker compose down         # Stop
```
- Frontend: http://localhost:3000
- Backend: http://localhost:8000

### Local Development

**Backend:**
```bash
cd server && uv sync                              # Install deps (including test group)
uv run --project server uvicorn server.main:app --reload           # Dev server (run from project root)
cd server && uv run pytest tests/ -v              # Run all tests
cd server && uv run pytest tests/test_bot_tools.py -v              # Single test file
```

**Frontend:**
```bash
cd client
npm install
npm run dev                    # Dev server (port 3000)
npm run build && npm start     # Production
npm test                       # Jest with coverage
npm run lint                   # ESLint
```

## Environment Variables

Copy `.env.example` to `.env` (root for Docker, `server/.env` and `client/.env` for local):

| Variable | Service |
|----------|---------|
| `NYLAS_API_KEY` | Email API access |
| `NYLAS_GRANT_ID` | Email account identifier |
| `OPENAI_API_KEY` | OpenAI API access |
| `LLM_MODEL_NAME` | OpenAI model name |
| `DEEPGRAM_API_KEY` | STT |
| `CARTESIA_API_KEY` | TTS |
| `DAILY_API_KEY` | WebRTC rooms |

For local client dev, also set in `client/.env`:
```
BOT_START_URL=http://localhost:8000/start
NEXT_PUBLIC_API_URL=http://localhost:8000
```

## Architecture

### Request Flow
```
Browser (Next.js)
  → POST /api/connect (Next.js route handler)
  → POST /start (FastAPI)
  → Creates Daily WebRTC room + bot session
  → Returns {room_url, token}
Browser joins Daily room via Pipecat client
  ↔ WebRTC audio + RTVI data channel
  ↔ Pipecat Bot (server/bot.py)
  → Pipecat pipeline: STT → LLM → TTS
  → LLM tool calls → HTTP → FastAPI email routes → Nylas → Gmail/Outlook
```

### Voice Pipeline (Pipecat, in `server/bot.py`)
```
transport.input()
  → PushToTalkGate (suppresses audio when PTT not held)
  → DeepgramSTTService
  → LLMContextAggregator
  → OpenAILLMService (function calling)
  → CartesiaTTSService
  → transport.output()
```

### LLM Tools (defined in `bot_tools.py`, registered in `bot.py`)

Tools are defined as `DirectFunction`s in `server/bot_tools.py`. Each function's JSON schema is auto-extracted from its type hints and docstring via `DirectFunctionWrapper`, eliminating manual `FunctionSchema` declarations. Tools are registered with `llm.register_direct_function()` and conclude by calling `params.result_callback(result)` so the LLM generates the spoken response.

1. `show_list_view` — fetch messages → send `navigate` RTVI frame → callback `"success"`
2. `show_message_view` — fetch full message → send `navigate` RTVI frame → callback `"success"`
3. `show_composition_view` — open compose view (optional pre-fill) → callback `"success"`
4. `update_composition` — update a single draft field (to/cc/bcc/subject/body) → callback `"success"`
5. `send_message` — send email (requires user confirmation) → callback `"Message sent."` or `"Message cancelled."`
6. `delete_message` — delete email (requires user confirmation) → callback `"Message deleted."` or `"Deletion cancelled."`
7. `ask_attachment_agent` — RAG pipeline for docs, multimodal for images → callback with answer text

The `on_function_calls_started` event handler in `bot.py` pushes an early TTS frame ("Let me analyze the document…") when `ask_attachment_agent` is invoked, before the tool executes.

### RTVI Message Protocol (WebRTC data channel)
**Bot → Browser:**
- `navigate` — switch view (list/message/composition)
- `update_draft` — update a composition field
- `confirm_send` / `confirm_delete` — show confirmation dialog

**Browser → Bot:**
- `push_to_talk` — PTT state (`start`/`stop`)
- `confirm_result` — user response (`confirmed: true/false`)

### Confirmation Flow Pattern
Tools that need confirmation (`send_message`, `delete_message`) use an `asyncio.Event`:
1. Tool enqueues `RTVIServerMessageFrame` (confirm_send/confirm_delete)
2. Frontend displays `ConfirmDialog`, user clicks Confirm or Cancel
3. Frontend sends `confirm_result` RTVI message
4. Bot's `on_message_received` handler triggers the event
5. Tool execution resumes with the result

### FastAPI Routes (`server/main.py`)
- `POST /start` — create Daily room, mint tokens, launch bot as background task
- `GET /messages` — list emails (supports filters: subject, from, to, folder, etc.)
- `GET /messages/{message_id}` — full message details
- `POST /messages` — send email
- `DELETE /messages/{message_id}` — delete email
- `POST /attachments/query` — RAG (documents) or multimodal (images) QA

### Attachment Agent (`server/attachment_agent.py`)
Routes attachment queries by type:
- **Documents** (PDF, DOCX, etc.) → LangChain RAG pipeline with FAISS vector store + OpenAI embeddings
- **Images** → OpenAI multimodal (base64 encoded)

### Frontend State (`client/src/app/components/App.tsx`)
Manages three views (`list`, `message`, `composition`) and dialog state. RTVI messages from the bot drive view transitions and draft updates. The Pipecat client (`@pipecat-ai/client-react`) handles WebRTC and the RTVI data channel.

## Key Files

| File | Purpose |
|------|---------|
| `server/bot.py` | Pipecat pipeline, tool registration, confirmation flows, RTVI handlers |
| `server/bot_tools.py` | LLM tool functions (DirectFunctions), confirmation state dicts |
| `server/main.py` | FastAPI app — email API routes + `/start` bot launcher |
| `server/attachment_agent.py` | RAG + multimodal attachment QA |
| `server/nylas_client.py` | Nylas SDK init + attachment download helper |
| `client/src/app/components/App.tsx` | Main React component — view state, RTVI event handlers |
| `client/src/app/api/connect/route.ts` | Next.js route handler proxying to FastAPI `/start` |
| `client/src/types.ts` | Shared TypeScript interfaces |

## Testing

- Backend uses `pytest` with `asyncio_mode = auto` (see `server/pytest.ini`). Fixtures in `server/tests/conftest.py` provide `mock_nylas`.
- Frontend uses Jest with `@testing-library/react`. Pipecat client is mocked in `client/src/__mocks__/@pipecat-ai/client-react.ts`.
- Both test suites mock external services (Nylas, Daily, Deepgram, OpenAI).
- Bot tool tests (`test_bot_tools.py`) import from `server.bot_tools` and patch `server.bot_tools.httpx.AsyncClient`. Each test sets `params.result_callback = AsyncMock()` and asserts it was called with the expected result string.
