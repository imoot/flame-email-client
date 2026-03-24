# Development Guide

## Project structure

```
flame/
├── server/                        # FastAPI backend — email API + voice bot
│   ├── __init__.py
│   ├── main.py                    # Route handlers + bot session launcher
│   ├── bot.py                     # Pipecat pipeline, tool registration, RTVI handlers
│   ├── bot_tools.py               # LLM tool functions (DirectFunctions) + confirmation state
│   ├── nylas_client.py            # Nylas SDK wrapper
│   ├── attachment_agent.py        # LangChain RAG pipeline
│   ├── pyproject.toml
│   ├── uv.lock
│   ├── pytest.ini
│   ├── .env
│   └── tests/
│       ├── conftest.py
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
│           │   └── route.ts       # Reads nylas_grant_id cookie, proxies /start
│           ├── api/auth/authorize/
│           │   └── route.ts       # Redirects popup to Nylas OAuth URL
│           ├── api/auth/callback/
│           │   └── route.ts       # Exchanges code, sets cookie, closes popup
│           ├── api/auth/status/
│           │   └── route.ts       # Returns {authenticated: boolean}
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

1. The Next.js app mounts → `GET /api/auth/status` checks for a `nylas_grant_id` HttpOnly cookie.
2. **If unauthenticated:** shows a "Connect Email Account" button. Clicking opens a popup to `/api/auth/authorize`, which redirects to the Nylas hosted OAuth page. After the user signs in, Nylas redirects the popup to `/api/auth/callback?code=XXX`. The Next.js callback route exchanges the code for a `grant_id`, sets the `nylas_grant_id` cookie, then posts `nylas_auth_complete` to the parent window and closes.
3. **If authenticated** (cookie present on load, or just set by the OAuth popup): the frontend auto-triggers Pipecat connect.
4. `POST /api/connect` (Next.js route handler) reads the `nylas_grant_id` cookie and POSTs `{grant_id}` to `BOT_START_URL`.
5. `POST /start` (FastAPI) creates a Daily WebRTC room via `DailyRESTHelper`, mints a user token and a bot token, fires `run_bot_session(room_url, bot_token, grant_id)` as an asyncio background task, and returns `{room_url, token: user_token}` to the frontend.
6. The browser joins the Daily room using the returned credentials.
7. `on_client_connected` fires in `server/bot.py` → calls `list_view_controller.load_initial_inbox(task)`, which fetches the inbox by calling `list_messages()` from `nylas_client` directly, sends an RTVI `navigate` frame to populate the frontend list view, and injects the data into the LLM context → the LLM greets the user.

### Bot session lifecycle (`server/main.py` + `server/bot.py`)

`POST /start` in `server/main.py` is the entry point for each user session. It delegates to `run_bot_session(room_url, token, grant_id)` in `server/bot.py`, which instantiates a `DailyTransport` and calls `run_bot(transport, grant_id)`. The `DailyRESTHelper` is initialised once at server startup inside a FastAPI lifespan context manager and shared across all sessions.

Multiple concurrent sessions are supported — each gets its own Daily room, its own `PipelineTask`, and its own set of `asyncio.Event` objects for confirmation flows.

### Voice pipeline (`server/bot.py`)

```
transport.input()
  → PushToTalkGate        # suppresses audio frames while button is not held
  → DeepgramSTTService    # speech → text
  → LLMContextAggregator  # builds message history
  → OpenAILLMService      # OpenAI LLM with function calling
  → CartesiaTTSService    # text → speech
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

Tools are defined in `server/bot_tools.py` as `DirectFunction`s and registered in `server/bot.py` via `llm.register_direct_function()`. Each function's JSON schema is auto-extracted from its type hints and docstring by `DirectFunctionWrapper` — there are no manual `FunctionSchema` declarations. Tools conclude by calling `await params.result_callback(result)`, which returns the result to the LLM so it can generate the spoken response.

Tools that require user confirmation (`send_message`, `delete_message`) use an `asyncio.Event` to suspend execution until the browser sends back a `confirm_result` message. The confirmation state dicts (`_pending_confirmations`, `_confirmation_results`) live in `bot_tools.py` and are imported by `bot.py`'s RTVI message handler.

The three list-view tools are methods on `ListViewController`, a per-session class instantiated in `run_bot()`. It maintains a `_cursor_stack` (list of Nylas `next_cursor` values indexed by page number) and `_current_page` so the LLM can navigate forward and backward through paginated results without re-specifying search filters. `ToolsSchema` and `_TOOL_FUNCTIONS` are therefore also constructed inside `run_bot()` using the bound methods of the session's instance.

| Tool | What it does | Result passed to callback |
|---|---|---|
| `show_list_view` | Resets pagination; calls `list_messages()` from `nylas_client`; sends a `navigate` frame with `page=1` and `has_more` | `{messages, page, has_more}` |
| `show_next_page` | Fetches next page using stored cursor; sends `navigate` frame | `{messages, page, has_more}` |
| `show_previous_page` | Fetches previous page using stored cursor history; sends `navigate` frame | `{messages, page, has_more}` |
| `show_message_view` | Calls `get_message()` from `nylas_client`, sends a `navigate` frame | `"success"` |
| `show_composition_view` | Sends a `navigate` frame with an empty or pre-filled draft | `"success"` |
| `update_composition` | Sends an `update_draft` frame to update one field | `"success"` |
| `send_message` | Sends `confirm_send`, awaits confirmation, then calls `send_email()` from `nylas_client` | `"Message sent."` or `"Message cancelled."` |
| `delete_message` | Sends `confirm_delete`, awaits confirmation, then calls `delete_email()` from `nylas_client` | `"Message deleted."` or `"Deletion cancelled."` |
| `ask_attachment_agent` | Runs `run_attachment_agent` in an executor; an `on_function_calls_started` handler in `bot.py` speaks a loading message before the tool runs | answer text |

### Attachment agent (`server/attachment_agent.py`)

Routes on `content_type`:
- **Image** (`image/*`) — encodes bytes as base64 and passes directly to the OpenAI model as a multimodal message.
- **Document** (everything else) — partitions with Unstructured, chunks by title, embeds with `text-embedding-3-small`, stores in an in-memory FAISS index, and answers via a RAG chain.

### Email operations (`server/nylas_client.py`)

A thin wrapper over the Nylas v3 Python SDK. The four email functions (`list_messages`, `get_message`, `send_email`, `delete_email`) are called directly from `bot_tools.py` via `asyncio.get_running_loop().run_in_executor()`, keeping the async event loop unblocked. The `from_` attribute on Nylas message objects maps to the `from` key in the returned dicts.

`list_messages` accepts an optional `page_token` parameter (the Nylas cursor returned as `next_cursor` in a previous call). The return shape is `{messages: [...], next_cursor: str | null}` — `next_cursor` is `None` when no further pages exist. The bot's `ListViewController` passes this cursor forward/backward transparently; the frontend only receives a `page` number and `has_more` boolean via the RTVI `navigate` frame.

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
NYLAS_CLIENT_ID=your_nylas_client_id
NYLAS_REDIRECT_URI=http://localhost:3000/api/auth/callback
OPENAI_API_KEY=your_openai_api_key
LLM_MODEL_NAME=your-model-type
DEEPGRAM_API_KEY=your_deepgram_api_key
DAILY_API_KEY=your_daily_api_key
CARTESIA_API_KEY=your_cartesia_api_key
```

> **Nylas OAuth setup:** `NYLAS_CLIENT_ID` is found in your Nylas application settings at [app.nylas.com](https://app.nylas.com). You must also add `http://localhost:3000/api/auth/callback` as an allowed redirect URI in the same application settings before the OAuth flow will work.

Create `client/.env` with the following (these defaults work for local development without any changes):

```bash
cat > client/.env <<'EOF'
BOT_START_URL=http://localhost:8000/start
EOF
```

> **Note:** `BOT_START_URL` is read server-side by the Next.js route handler. Do not commit the `.env` file — only `.env.example` is tracked.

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

- `test_bot_gate.py` — verifies `PushToTalkGate` suppresses audio when closed, opens on a `push_to_talk` start message, passes audio when open, and closes on stop.
- `test_bot_tools.py` — verifies `ListViewController.show_list_view` calls `list_messages` from `nylas_client`, pushes a `navigate` frame with `page` and `has_more`, and calls `result_callback` with the page data; `send_message` and `delete_message` are tested for both confirmed and cancelled paths; `ask_attachment_agent` calls `result_callback` with the answer text.
- `test_attachment_agent.py` — RAG document pipeline, multimodal image path, and the image/document routing branch.
- `test_nylas_client.py` — verifies `list_messages`, `get_message`, `send_email`, and `delete_email` call the Nylas SDK with the correct arguments and return the expected shapes.

The `mock_nylas` fixture in `conftest.py` patches `server.nylas_client.client`, which is used by the email functions and `server.attachment_agent`. Bot tool tests patch `server.bot_tools.list_messages`, `send_email`, and `delete_email` directly.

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
| `NYLAS_CLIENT_ID` | Nylas application client ID (from app.nylas.com) |
| `NYLAS_REDIRECT_URI` | OAuth callback URI (default: `http://localhost:3000/api/auth/callback`) |
| `OPENAI_API_KEY` | OpenAI API key (LLM + attachment agent) |
| `LLM_MODEL_NAME` | OpenAI model name |
| `DEEPGRAM_API_KEY` | Deepgram API key (STT) |
| `CARTESIA_API_KEY` | Cartesia API key (TTS) |
| `DAILY_API_KEY` | Daily API key (WebRTC room creation) |
| `DAILY_API_URL` | Daily REST API base URL (default: `https://api.daily.co/v1`) |

### `client/.env` (local only)

These are set automatically by `docker-compose.yml` when running via Docker.

| Variable | Description |
|---|---|
| `BOT_START_URL` | URL the Next.js route handler POSTs to start a bot session (default: `http://localhost:8000/start`; Docker: `http://server:8000/start`) |

---

## Deploying to AWS (Terraform)

### Directory structure

```
terraform/
├── main.tf                  # Root module — wires all modules together
├── variables.tf             # All input variables
├── outputs.tf               # app_url, ecr URLs, ECS cluster/service names
├── versions.tf              # AWS provider ~> 5.50, Terraform >= 1.6; S3 backend stub
├── terraform.tfvars         # Non-sensitive config (region, domain, LLM_MODEL_NAME) — committed
├── secrets.tfvars.example   # Template for secrets.tfvars — never commit secrets.tfvars
└── modules/
    ├── networking/   VPC (10.0.0.0/16); 2 public subnets (ALB, NAT GW) + 2 private subnets
    │                 (ECS tasks); VPC endpoints for ECR, S3, Secrets Manager, and CloudWatch
    │                 to avoid NAT data transfer costs for internal AWS service traffic
    ├── ecr/          flame-backend and flame-frontend ECR repositories; lifecycle policy
    │                 retains last 10 images (backend image is ~1–2 GB)
    ├── secrets/      flame/backend Secrets Manager secret: NYLAS_API_KEY, NYLAS_CLIENT_ID,
    │                 OPENAI_API_KEY, DEEPGRAM_API_KEY, CARTESIA_API_KEY, DAILY_API_KEY
    │                 flame/frontend secret: BOT_START_URL only
    ├── iam/          ECS execution role: AmazonECSTaskExecutionRolePolicy +
    │                 secretsmanager:GetSecretValue scoped to both secret ARNs
    │                 ECS task role: CloudWatch Logs write access
    ├── alb/          Public ALB in public subnets; ACM certificate for app.yourdomain.com
    │                 (DNS validation via Route 53); HTTPS listener (TLS termination,
    │                 ELBSecurityPolicy-TLS13-1-2-2021-06); HTTP listener redirects to HTTPS;
    │                 target groups use target_type="ip" (required for Fargate awsvpc mode);
    │                 listener rule priority 10 routes /start and /auth/* to backend TG;
    │                 default action routes everything else to frontend TG;
    │                 health check for backend uses GET /docs (FastAPI auto-page)
    ├── ecs/          ECS cluster (Container Insights enabled); backend Fargate task
    │                 (1 vCPU / 2 GB — headroom for unstructured + tesseract); frontend
    │                 Fargate task (0.5 vCPU / 1 GB); both services run in private subnets
    │                 with assign_public_ip=false; lifecycle ignore_changes=[task_definition]
    │                 allows CI/CD image updates without Terraform drift
    └── dns/          Route 53 A alias: app.yourdomain.com → ALB
```

### Environment variables in AWS

| Variable | Where | How |
|---|---|---|
| `NYLAS_API_KEY`, `NYLAS_CLIENT_ID`, `OPENAI_API_KEY`, `DEEPGRAM_API_KEY`, `CARTESIA_API_KEY`, `DAILY_API_KEY` | Backend ECS task | Injected from `flame/backend` Secrets Manager secret at container start |
| `BOT_START_URL` | Frontend ECS task | Injected from `flame/frontend` Secrets Manager secret; value = `http://<alb_dns>/start` |
| `DAILY_API_URL` | Backend ECS task | Plain `environment` block in task definition (`https://api.daily.co/v1`) |
| `LLM_MODEL_NAME` | Backend ECS task | Plain `environment` block; set in `terraform.tfvars` (default: `gpt-4o-mini`) |
| `NYLAS_REDIRECT_URI` | Backend ECS task | Plain `environment` block; set in `terraform.tfvars` |

### Deploy sequence

**1. One-time backend setup** — create an S3 bucket for Terraform state and a `backend.hcl` file (gitignored):

```
bucket = "my-terraform-state-bucket"
key    = "flame/terraform.tfstate"
region = "us-east-1"
```

**2. Configure variables**

```bash
cp terraform/secrets.tfvars.example terraform/secrets.tfvars
# Fill in all API keys in secrets.tfvars
# Update terraform/terraform.tfvars with your domain_name and nylas_redirect_uri
```

**3. Initialise and apply**

```bash
cd terraform
terraform init -backend-config=backend.hcl
terraform apply -var-file=secrets.tfvars
```

First apply takes ~10 minutes: ACM certificate DNS validation can take up to 10 min. Subsequent applies are fast.

**4. Build and push Docker images**

```bash
aws ecr get-login-password --region us-east-1 \
  | docker login --username AWS --password-stdin \
    $(terraform output -raw ecr_backend_url | cut -d/ -f1)

docker build -t $(terraform output -raw ecr_backend_url):latest ../server
docker build -t $(terraform output -raw ecr_frontend_url):latest ../client
docker push $(terraform output -raw ecr_backend_url):latest
docker push $(terraform output -raw ecr_frontend_url):latest
```

**5. Redeploy ECS services**

```bash
aws ecs update-service \
  --cluster $(terraform output -raw ecs_cluster_name) \
  --service $(terraform output -raw backend_service_name) \
  --force-new-deployment

aws ecs update-service \
  --cluster $(terraform output -raw ecs_cluster_name) \
  --service $(terraform output -raw frontend_service_name) \
  --force-new-deployment
```

### Key architectural decisions

**Why ECS Fargate, not Lambda**

`POST /start` calls `background_tasks.add_task(run_bot_session, ...)`, which spawns an asyncio coroutine that blocks on `await runner.run(task)` for the full duration of the user's WebRTC session. Lambda terminates the process immediately after returning the HTTP response, destroying all in-memory bot state: the `asyncio.Event` objects in `_pending_confirmations` / `_confirmation_results` (used by the send/delete confirmation flow) and the `ListViewController._cursor_stack` (per-session pagination). ECS Fargate keeps the process alive continuously.

**`BOT_START_URL` uses the internal ALB DNS**

The Next.js server-side route handlers POST to `http://<alb_dns>/...` directly. Using the public `app.yourdomain.com` URL would route out through the NAT Gateway and back — the internal ALB DNS keeps these calls VPC-local. The ALB listener rule (priority 10) routes `/start` and `/auth/*` directly to the backend target group.

**Backend `desired_count = 1`**

The `_pending_confirmations` dict in `server/bot_tools.py` is an in-memory Python dict. If multiple backend ECS tasks are running, a `confirm_result` RTVI message from the browser may be load-balanced to a different task than the one holding the `asyncio.Event` for that session — the event will never fire. To scale beyond 1, enable ALB sticky sessions (cookie-based) so that all requests for a given browser session always reach the same task.
