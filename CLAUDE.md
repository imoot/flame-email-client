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
| `NYLAS_CLIENT_ID` | Nylas application client ID (for OAuth) |
| `NYLAS_REDIRECT_URI` | OAuth callback URI (default: `http://localhost:3000/api/auth/callback`) |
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
  → On page load: GET /api/auth/status (checks nylas_grant_id cookie)
  → If not authenticated: user clicks "Connect Email Account"
      → window.open /api/auth/authorize → GET /auth/url (FastAPI) → redirect to Nylas hosted OAuth
      → User authenticates with email provider
      → Nylas redirects to /api/auth/callback?code=XXX
      → GET /auth/exchange (FastAPI) exchanges code → grant_id
      → Next.js sets HttpOnly cookie nylas_grant_id
      → Popup sends postMessage to parent and closes
  → Parent window auto-triggers Pipecat connect (also triggers on page load if already authenticated)
  → POST /api/connect (Next.js route handler) reads cookie, passes grant_id
  → POST /start (FastAPI) creates Daily WebRTC room + bot session with grant_id
  → Returns {room_url, token}
Browser joins Daily room via Pipecat client
  ↔ WebRTC audio + RTVI data channel
  ↔ Pipecat Bot (server/bot.py)
  → Pipecat pipeline: STT → LLM → TTS
  → LLM tool calls → HTTP (with X-Grant-ID header) → FastAPI email routes → Nylas → Gmail/Outlook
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

The three list-view tools (`show_list_view`, `show_next_page`, `show_previous_page`) are methods on a per-session `ListViewController` instance created inside `run_bot()`. The instance stores the active filter params and a cursor stack so the LLM can page through any folder without re-specifying filters.

1. `show_list_view` — reset pagination, fetch page 1 → send `navigate` RTVI frame (includes `page` and `has_more`)
2. `show_next_page` — fetch next page using stored Nylas `next_cursor` → send `navigate` RTVI frame
3. `show_previous_page` — fetch previous page using stored cursor history → send `navigate` RTVI frame
4. `show_message_view` — fetch full message → send `navigate` RTVI frame → callback `"success"`
5. `show_composition_view` — open compose view (optional pre-fill) → callback `"success"`
6. `update_composition` — update a single draft field (to/cc/bcc/subject/body) → callback `"success"`
7. `send_message` — send email (requires user confirmation) → callback `"Message sent."` or `"Message cancelled."`
8. `delete_message` — delete email (requires user confirmation) → callback `"Message deleted."` or `"Deletion cancelled."`
9. `ask_attachment_agent` — RAG pipeline for docs, multimodal for images → callback with answer text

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
- `GET /auth/url` — returns Nylas hosted OAuth URL for the browser to redirect to
- `GET /auth/exchange?code=` — exchanges OAuth code for grant_id; returns `{grant_id}`
- `POST /start` — accepts `{grant_id}` in body; creates Daily room, mints tokens, launches bot as background task
- `GET /messages` — list emails (requires `X-Grant-ID` header; supports filters: subject, from, to, folder, etc.; `page_token` for cursor pagination); returns `{messages, next_cursor}`
- `GET /messages/{message_id}` — full message details (requires `X-Grant-ID` header)
- `POST /messages` — send email (requires `X-Grant-ID` header)
- `DELETE /messages/{message_id}` — delete email (requires `X-Grant-ID` header)
- `POST /attachments/query` — RAG (documents) or multimodal (images) QA

### Attachment Agent (`server/attachment_agent.py`)
Routes attachment queries by type:
- **Documents** (PDF, DOCX, etc.) → LangChain RAG pipeline with FAISS vector store + OpenAI embeddings
- **Images** → OpenAI multimodal (base64 encoded)

### Frontend State (`client/src/app/components/App.tsx`)
Manages three views (`list`, `message`, `composition`), dialog state, and authentication state (`loading | authenticated | unauthenticated`). On mount, checks `/api/auth/status` and auto-connects if already authenticated. If unauthenticated, shows a "Connect Email Account" button that opens the Nylas OAuth popup. After the popup posts `nylas_auth_complete`, the app auto-connects. RTVI messages from the bot drive view transitions and draft updates. The Pipecat client (`@pipecat-ai/client-react`) handles WebRTC and the RTVI data channel.

## Key Files

| File | Purpose |
|------|---------|
| `server/bot.py` | Pipecat pipeline, tool registration, confirmation flows, RTVI handlers |
| `server/bot_tools.py` | `ListViewController` class (pagination tools) + standalone LLM tools + confirmation state dicts |
| `server/main.py` | FastAPI app — email API routes + `/start` bot launcher |
| `server/attachment_agent.py` | RAG + multimodal attachment QA |
| `server/nylas_client.py` | Nylas SDK init + attachment download helper |
| `client/src/app/components/App.tsx` | Main React component — view state, RTVI event handlers |
| `client/src/app/api/connect/route.ts` | Next.js route handler: reads `nylas_grant_id` cookie, proxies to FastAPI `/start` with grant_id |
| `client/src/app/api/auth/authorize/route.ts` | Fetches Nylas OAuth URL from backend and redirects popup to Nylas |
| `client/src/app/api/auth/callback/route.ts` | Handles Nylas redirect: exchanges code, sets HttpOnly cookie, closes popup via `postMessage` |
| `client/src/app/api/auth/status/route.ts` | Returns `{authenticated: boolean}` by checking `nylas_grant_id` cookie |
| `client/src/types.ts` | Shared TypeScript interfaces |

## Testing

- Backend uses `pytest` with `asyncio_mode = auto` (see `server/pytest.ini`). Fixtures in `server/tests/conftest.py` provide `mock_nylas`.
- Frontend uses Jest with `@testing-library/react`. Pipecat client is mocked in `client/src/__mocks__/@pipecat-ai/client-react.ts`.
- Both test suites mock external services (Nylas, Daily, Deepgram, OpenAI).
- Bot tool tests (`test_bot_tools.py`) import from `server.bot_tools` and patch `server.bot_tools.httpx.AsyncClient`. Each test calls `set_grant_id("test-grant-id")` before running and sets `params.result_callback = AsyncMock()`, asserting it was called with the expected result string.
- Email endpoint tests pass `headers={"X-Grant-ID": "test-grant-id"}` on every request; tests also verify that omitting the header returns 401.
