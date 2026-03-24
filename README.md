# Flame

A voice-controlled email client. All interaction is driven by voice — hold the push-to-talk button, speak a command, and Flame navigates your inbox, reads messages, composes replies, and sends or deletes email on your behalf.

---

## Prerequisites

- [Docker](https://docs.docker.com/get-docker/) with the Compose plugin (Docker Desktop includes this)
- A [Nylas](https://developer.nylas.com/) account with an application configured for hosted OAuth
- An [OpenAI](https://platform.openai.com/) API key
- A [Deepgram](https://deepgram.com/) API key (speech-to-text)
- A [Cartesia](https://cartesia.ai/) API key (text-to-speech)
- A [Daily](https://www.daily.co/) API key (WebRTC rooms)

---

## Setup

### 1. Clone the repository

```bash
git clone <repo-url>
cd flame
```

### 2. Configure API keys

```bash
cp .env.example .env
```

Fill in `.env` at the project root:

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

**Getting your Nylas credentials:**
1. Sign in at [app.nylas.com](https://app.nylas.com)
2. Create an application
3. Copy the API key from **Settings → API Keys**
4. Copy the client ID from **Settings → App Details**
5. Add `http://localhost:3000/api/auth/callback` as an allowed redirect URI in your Nylas application settings

---

## Running the application

```bash
docker compose up --build
```

This builds and starts both the backend (port 8000) and the Next.js frontend (port 3000). Open [http://localhost:3000](http://localhost:3000) in your browser.

Click **Connect Email Account** to authenticate with your email provider via Nylas. A popup window will open for you to sign in — after authorizing, the popup closes and the voice session starts automatically. Your inbox will load and the bot will greet you. On subsequent visits, if you are already authenticated, the session starts automatically without requiring another sign-in.

On subsequent runs you can omit `--build` unless dependencies have changed:

```bash
docker compose up
```

To stop:

```bash
docker compose down
```

---

## Using Flame

**Hold the push-to-talk button** at the bottom of the screen while speaking, then release. Flame understands natural voice commands:

| What you say | What happens |
|---|---|
| "Show me my inbox" | Lists your inbox (page 1) |
| "Show emails from sarah@example.com" | Filters by sender |
| "Next page" | Shows the next 10 messages |
| "Previous page" | Goes back to the previous page |
| "Open the email about the project proposal" | Opens that message |
| "Write an email to john@example.com about the meeting" | Opens composition view |
| "Set the body to: sounds good, see you then" | Dictates the body |
| "Send it" | Shows a confirmation dialog |
| "Delete this email" | Shows a delete confirmation |
| "What does the attached PDF say about Q3?" | Analyzes the attachment |

Confirm or cancel send/delete actions using the on-screen dialog buttons.

---

## Architecture overview

```
Browser (Next.js)  ←── WebRTC (Daily) ───→  FastAPI Server (main.py)
                                                      │
                                              ┌───────┴────────┐
                                              │                │
                                         Pipecat bot      Nylas SDK
                                         (bot.py)              │
                                                          Email API
```

- The **frontend** renders the current view (inbox list, message, or composition) and streams audio via WebRTC.
- The **server** runs both the Pipecat voice pipeline and the email API in a single process. When the frontend connects, the server creates a Daily WebRTC room and spins up a bot session as an asyncio background task.
- The **bot** pipeline runs Deepgram STT → OpenAI LLM with tools → Cartesia TTS, and communicates UI changes to the browser via RTVI messages over the WebRTC data channel. Tool logic lives in `server/bot_tools.py`; the pipeline wiring and event handlers live in `server/bot.py`.

Flame can be deployed to AWS using the Terraform configuration in `terraform/`. It provisions ECS Fargate containers for both services behind an Application Load Balancer and API Gateway, with secrets stored in AWS Secrets Manager.
