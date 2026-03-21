# Flame — Application Specification

## 1. Overview

Flame is a voice-controlled email client with a client–server architecture. All user interaction is driven by voice commands and vertical scrolling — no keyboard or pointer interaction beyond a push-to-talk (PTT) button and confirmation dialogs.

---

## 2. Architecture

```
┌─────────────────────────────────────────────────────────────┐
│  Browser (Next.js)                                           │
│                                                              │
│  ┌──────────────────────┐     RTVI messages (WebRTC)        │
│  │  React UI             │ ◄──────────────────────────────┐ │
│  │  - List View          │                                 │ │
│  │  - Message View       │ ──push_to_talk RTVI──────────► │ │
│  │  - Composition View   │                                 │ │
│  └──────────────────────┘                                   │
└─────────────────────────────────────────────────────────────┘
                         WebRTC (Daily)
┌─────────────────────────────────────────────────────────────┐
│  Flame Bot (client/bot.py — Pipecat Pipeline)                │
│                                                              │
│  Transport.input → PTT Gate → STT → LLMContextAggregator    │
│  → OpenAI LLM (with tools) → TTS → Transport.output         │
│                                                              │
│  LLM Tools:                                                  │
│  - show_list_view        - show_message_view                 │
│  - show_composition_view - update_composition                │
│  - send_message          - delete_message                    │
│  - ask_attachment_agent                                      │
└──────────────────────┬──────────────────────────────────────┘
                       │ HTTP
┌──────────────────────▼──────────────────────────────────────┐
│  Flame Server (server/main.py — FastAPI)                     │
│                                                              │
│  Static Routes (Nylas):                                      │
│  GET  /messages             POST /messages                   │
│  GET  /messages/{id}        DELETE /messages/{id}            │
│                                                              │
│  Agentic Route:                                              │
│  POST /attachments/query  (LangChain + Unstructured RAG)     │
└─────────────────────────────────────────────────────────────┘
```

---

## 3. Project Structure

```
flame/
├── client/                       # Pipecat bot + Next.js frontend
│   ├── bot.py                    # Pipecat pipeline (email-aware LLM)
│   ├── requirements.txt
│   ├── .env
│   └── src/                      # Next.js app
│       └── app/
│           ├── page.tsx
│           ├── api/connect/route.ts
│           └── components/
│               ├── App.tsx
│               ├── ListView.tsx
│               ├── MessageView.tsx
│               ├── CompositionView.tsx
│               └── ConfirmDialog.tsx
├── server/                       # FastAPI backend
│   ├── main.py
│   ├── nylas_client.py
│   ├── attachment_agent.py
│   ├── requirements.txt
│   └── .env
└── examples/                     # Reference implementations (do not modify)
```

---

## 4. Frontend Specification

### 4.1 Technology Stack

| Layer | Technology |
|---|---|
| Framework | Next.js 14 (App Router) |
| Voice pipeline | `@pipecat-ai/client-react`, `@pipecat-ai/client-js` |
| WebRTC transport | Daily (`@daily-co/daily-js`, `@pipecat-ai/daily-transport`) |
| Styling | Tailwind CSS |

### 4.2 UI Layout

```
┌──────────────────────────────────────────────────────┐
│ Viewport                                              │
│                                                       │
│  ┌────────────────────────────────────────────────┐  │
│  │ Scrollable View (flex-1, overflow-y: scroll)   │  │
│  │                                                │  │
│  │   [ListView | MessageView | CompositionView]   │  │
│  │                                                │  │
│  └────────────────────────────────────────────────┘  │
│                                                       │
│  ┌────────────────────────────────────────────────┐  │
│  │ Footer                                         │  │
│  │   [Push-to-Talk Button]                        │  │
│  └────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────┘
```

### 4.3 Views

#### List View (`ListView.tsx`)

Props: `{ query: string; messages: Message[]; total: number; page: number }`

- Header: displays `query` string (e.g., "Inbox" or "From: john@google.com")
- Body: scrollable list, 10 messages per page
- Each row shows: `from` (display name + email), `subject`, comma-separated attachment filenames
- Pagination controls at bottom (previous / next)

#### Message View (`MessageView.tsx`)

Props: `{ message: Message }`

- Subject header
- `From`, `CC`, `BCC` fields (label + address list)
- Message body (rendered as plain text or sanitized HTML)
- Attachment footer: list of attachment chips showing filename + size; each chip carries `attachment_id`

#### Composition View (`CompositionView.tsx`)

Props: `{ draft: Draft }`

- Same layout as Message View, but `From` field replaced by `To`
- All fields (`To`, `CC`, `BCC`, `Subject`, `Body`) are populated by the LLM via RTVI messages
- Fields display as read-only styled text (populated programmatically, not by typing)

#### Confirm Dialog (`ConfirmDialog.tsx`)

Props: `{ type: 'send' | 'delete'; payload: SendPayload | DeletePayload; onConfirm: () => void; onCancel: () => void }`

- Modal overlay
- For `send`: shows recipient summary
- For `delete`: shows `"Delete message: <subject>?"`
- Two buttons: **Confirm** / **Cancel**
- On Confirm: calls `onConfirm()` which sends `confirm_result` RTVI message with `{confirmed: true}`
- On Cancel: calls `onCancel()` which sends `confirm_result` RTVI message with `{confirmed: false}`

### 4.4 Pipecat Bot (`client/bot.py`)

Based directly on `examples/pipecat-examples/push-to-talk/server/bot.py`. Key modifications:

1. Register email-control tools on the LLM (see §4.5)
2. On `on_client_connected`: fetch inbox messages from `GET /messages?in=inbox&limit=10`, inject into first user turn
3. Transport: WebRTC only (`"webrtc"` key in `transport_params`)

```python
# Skeleton — client/bot.py

transport_params = {
    "webrtc": lambda: TransportParams(
        audio_in_enabled=True,
        audio_out_enabled=True,
    ),
}

async def run_bot(transport, runner_args):
    stt = DeepgramSTTService(api_key=os.getenv("DEEPGRAM_API_KEY"))
    tts = DeepgramTTSService(api_key=os.getenv("DEEPGRAM_API_KEY"))
    llm = OpenAILLMService(
        api_key=os.getenv("OPENAI_API_KEY"),
        settings=OpenAILLMService.Settings(
            system_instruction=SYSTEM_PROMPT,
            model="gpt-4o",
        ),
    )

    # Register all tools (see §4.5)
    _register_tools(llm)

    push_to_talk_gate = PushToTalkGate()   # copy from push-to-talk example
    tools = ToolsSchema(standard_tools=[...])
    context = LLMContext(tools=tools)
    user_aggregator, assistant_aggregator = LLMContextAggregatorPair(
        context,
        user_params=LLMUserAggregatorParams(vad_analyzer=SileroVADAnalyzer()),
    )

    pipeline = Pipeline([
        transport.input(),
        push_to_talk_gate,
        stt,
        user_aggregator,
        llm,
        tts,
        transport.output(),
        assistant_aggregator,
    ])

    task = PipelineTask(pipeline, params=PipelineParams(enable_metrics=True))

    @transport.event_handler("on_client_connected")
    async def on_client_connected(transport, client):
        inbox = await fetch_inbox_messages()   # calls GET /messages
        context.add_message({
            "role": "user",
            "content": f"[System context] Here is the user's inbox:\n{inbox}\n\nPlease greet the user and let them know you can help with their email."
        })
        await task.queue_frames([LLMRunFrame()])

    @transport.event_handler("on_client_disconnected")
    async def on_client_disconnected(transport, client):
        await task.cancel()

    runner = PipelineRunner(handle_sigint=runner_args.handle_sigint)
    await runner.run(task)
```

**System prompt** (`SYSTEM_PROMPT`):
```
You are Flame, a voice-controlled email assistant. The user interacts with you exclusively by voice.
Your responses will be converted to speech, so never use markdown, bullet points, or special characters.
Use the provided tools to navigate the UI, compose and send emails, and answer questions.
When a user references an email, identify it from context (subject, sender, etc.) before acting.
```

### 4.5 LLM Tools

All tool functions are `async` and take `params: FunctionCallParams`. They communicate UI changes to the React frontend by pushing `RTVIServerMessageFrame` frames.

Use `params.llm.queue_frame(RTVIServerMessageFrame(type="navigate", data={...}))` pattern.

#### Tool: `show_list_view`

```
FunctionSchema:
  name: "show_list_view"
  description: "Display a list of emails matching the given search criteria. Call this when the user asks to see emails, search, or browse their inbox."
  properties:
    query_label: {type: string, description: "Human-readable label for the header, e.g. 'Inbox' or 'From: john@google.com'"}
    subject: {type: string}
    from_address: {type: string}
    to_address: {type: string}
    in_folder: {type: string, description: "Folder name, e.g. 'inbox', 'sent', 'trash'"}
    unread: {type: boolean}
    starred: {type: boolean}
    filename: {type: string, description: "Attachment filename filter"}
    limit: {type: integer, default: 10}
    offset: {type: integer, default: 0}
  required: ["query_label"]
```

Implementation:
1. Call `GET /messages` with relevant query params
2. Push RTVI message: `{type: "navigate", data: {view: "list", query_label, messages, total, offset}}`

#### Tool: `show_message_view`

```
FunctionSchema:
  name: "show_message_view"
  description: "Display the full content of a specific email message."
  properties:
    message_id: {type: string, description: "The ID of the message to display"}
  required: ["message_id"]
```

Implementation:
1. Call `GET /messages/{message_id}`
2. Push RTVI message: `{type: "navigate", data: {view: "message", message}}`

#### Tool: `show_composition_view`

```
FunctionSchema:
  name: "show_composition_view"
  description: "Open the email composition view, optionally pre-populated with recipient and content."
  properties:
    to: {type: string}
    cc: {type: string}
    bcc: {type: string}
    subject: {type: string}
    body: {type: string}
  required: []
```

Implementation:
1. Push RTVI message: `{type: "navigate", data: {view: "composition", draft: {to, cc, bcc, subject, body}}}`

#### Tool: `update_composition`

```
FunctionSchema:
  name: "update_composition"
  description: "Update a single field in the currently open composition view. Use this as the user dictates parts of their email."
  properties:
    field: {type: string, enum: ["to", "cc", "bcc", "subject", "body"]}
    value: {type: string}
  required: ["field", "value"]
```

Implementation:
1. Push RTVI message: `{type: "update_draft", data: {field, value}}`

#### Tool: `send_message`

```
FunctionSchema:
  name: "send_message"
  description: "Send the currently composed email. This will show a confirmation dialog the user must accept."
  properties:
    to: {type: string}
    cc: {type: string}
    bcc: {type: string}
    subject: {type: string}
    body: {type: string}
  required: ["to", "subject", "body"]
```

Implementation:
1. Push RTVI message: `{type: "confirm_send", data: {to, cc, bcc, subject, body}}`
2. Await `confirm_result` RTVI message from client (via `RTVIClientMessageFrame`)
3. If `confirmed == true`: call `POST /messages`; speak "Message sent."
4. If `confirmed == false`: speak "Message cancelled."

Note: Use an `asyncio.Event` to await the user's confirmation response from the RTVI client message handler.

#### Tool: `delete_message`

```
FunctionSchema:
  name: "delete_message"
  description: "Delete a specific email message after user confirmation."
  properties:
    message_id: {type: string}
    subject: {type: string, description: "Subject line of the message, shown in confirmation dialog"}
  required: ["message_id", "subject"]
```

Implementation:
1. Push RTVI message: `{type: "confirm_delete", data: {message_id, subject}}`
2. Await `confirm_result` RTVI message from client
3. If `confirmed == true`: call `DELETE /messages/{message_id}`; speak "Message deleted."
4. If `confirmed == false`: speak "Deletion cancelled."

#### Tool: `ask_attachment_agent`

```
FunctionSchema:
  name: "ask_attachment_agent"
  description: "Ask a question about the content of an email attachment. Use this when the user wants to know what is inside an attached file."
  properties:
    attachment_id: {type: string, description: "The ID of the attachment to analyze"}
    message_id: {type: string, description: "The ID of the message that contains the attachment"}
    query: {type: string, description: "The user's question about the attachment content"}
  required: ["attachment_id", "message_id", "query"]
```

Implementation:
1. Push `TTSSpeakFrame("Let me analyze the document. This may take extra time.")` to notify user of delay
2. Call `POST /attachments/query` with `{attachment_id, message_id, query}`
3. Speak the returned answer

### 4.6 RTVI Message Protocol

#### Bot → Client (server messages via `RTVIServerMessageFrame`)

| `type` | `data` payload | UI effect |
|---|---|---|
| `navigate` | `{view: "list", query_label, messages[], total, offset}` | Render ListView |
| `navigate` | `{view: "message", message}` | Render MessageView |
| `navigate` | `{view: "composition", draft}` | Render CompositionView |
| `update_draft` | `{field, value}` | Update draft field in CompositionView |
| `confirm_send` | `{to, cc, bcc, subject, body}` | Show send ConfirmDialog |
| `confirm_delete` | `{message_id, subject}` | Show delete ConfirmDialog |

#### Client → Bot (client messages via RTVI `sendClientMessage`)

| `type` | `data` payload | When sent |
|---|---|---|
| `push_to_talk` | `{state: "start"\|"stop"}` | PTT button press/release |
| `confirm_result` | `{confirmed: boolean}` | User clicks dialog button |

### 4.7 React App Implementation Notes

**`App.tsx`**:
- Wraps `PipecatProvider` (from `@pipecat-ai/client-react`)
- State: `currentView: "list" | "message" | "composition"`; `viewData: any`; `dialog: DialogState | null`
- Calls `/api/connect` on mount to get WebRTC connection details
- Registers `onServerMessage` handler that dispatches on `type`:
  - `"navigate"` → sets `currentView` and `viewData`
  - `"update_draft"` → merges field into draft state
  - `"confirm_send"` / `"confirm_delete"` → sets `dialog` state, shows ConfirmDialog
- Sends `confirm_result` RTVI message when dialog resolved

**`/api/connect/route.ts`** (Next.js Route Handler):
- `POST` handler
- Posts to bot start URL (e.g., `http://localhost:7860/start`) with `{createDailyRoom: true}`
- Returns `{roomUrl, token}` to client

**Push-to-Talk Button**:
- Uses `usePipecatClient()` hook
- `onMouseDown`/`onTouchStart`: `client.sendClientMessage("push_to_talk", {state: "start"})`
- `onMouseUp`/`onTouchEnd`: `client.sendClientMessage("push_to_talk", {state: "stop"})`
- Disabled when `clientState !== "ready"`

### 4.8 Startup Sequence

1. React app mounts, renders empty ListView with loading state
2. Calls `/api/connect` → starts bot, gets WebRTC credentials
3. Pipecat client connects to Daily room via WebRTC
4. `on_client_connected` fires in bot.py → fetches inbox, injects into context, LLM greets user
5. Bot sends initial `navigate` RTVI message with inbox messages
6. React renders ListView with inbox

---

## 5. Backend Specification

### 5.1 Technology Stack

| Layer | Technology |
|---|---|
| Framework | FastAPI |
| Email API | Nylas Python SDK v3 |
| Agent | LangChain (ReAct agent via LangGraph) |
| Document processing | Unstructured |
| Embeddings | OpenAI `text-embedding-3-small` |
| Vector store | FAISS (in-memory, per request) |
| LLM | OpenAI GPT-4o |

### 5.2 Environment Variables (`server/.env`)

```
NYLAS_API_KEY=
NYLAS_GRANT_ID=       # the authenticated user's grant ID
OPENAI_API_KEY=
```

### 5.3 FastAPI Routes (`server/main.py`)

#### `GET /messages`

Query params (all optional):
- `subject`, `from_address`, `to_address`, `cc_address`, `bcc_address`
- `in_folder` (default: `"inbox"`)
- `unread: bool`, `starred: bool`
- `filename` (attachment filename filter)
- `any_email` (match any email field)
- `limit: int` (default: 10, max: 50)
- `offset: int` (default: 0)

Response:
```json
{
  "messages": [
    {
      "id": "string",
      "subject": "string",
      "from": [{"name": "string", "email": "string"}],
      "date": "ISO-8601 timestamp",
      "attachments": [{"filename": "string", "id": "string"}]
    }
  ],
  "total": 42
}
```

Implementation: Use Nylas `messages.list()` with `ListMessagesQueryParams` built from query params.

#### `GET /messages/{message_id}`

Response:
```json
{
  "id": "string",
  "subject": "string",
  "from": [{"name": "string", "email": "string"}],
  "to": [{"name": "string", "email": "string"}],
  "cc": [...],
  "bcc": [...],
  "date": "ISO-8601 timestamp",
  "body": "string (HTML)",
  "attachments": [
    {"id": "string", "filename": "string", "size": 1234, "content_type": "string"}
  ]
}
```

Implementation: `nylas.messages.find(identifier=GRANT_ID, message_id=message_id)`

#### `DELETE /messages/{message_id}`

Response: `204 No Content`

Implementation: `nylas.messages.destroy(identifier=GRANT_ID, message_id=message_id)`

#### `POST /messages`

Request body:
```json
{
  "to": [{"name": "string", "email": "string"}],
  "cc": [...],
  "bcc": [...],
  "subject": "string",
  "body": "string"
}
```

Response: `201 Created` with message object.

Implementation: `nylas.messages.send(identifier=GRANT_ID, request_body={...})`

#### `POST /attachments/query`

Request body:
```json
{
  "attachment_id": "string",
  "message_id": "string",
  "query": "string"
}
```

Response:
```json
{
  "answer": "string"
}
```

Implementation: Delegates to attachment agent (see §5.4).

### 5.4 Nylas Integration (`server/nylas_client.py`)

```python
import nylas
import os

client = nylas.Client(api_key=os.getenv("NYLAS_API_KEY"))
GRANT_ID = os.getenv("NYLAS_GRANT_ID")
```

All Nylas calls use `client.messages.*` and `client.attachments.*` with `identifier=GRANT_ID`.

Attachment download:
```python
attachment_data = client.attachments.download_data(
    identifier=GRANT_ID,
    attachment_id=attachment_id,
    query_params={"message_id": message_id},
)
# Returns bytes of the attachment file
```

### 5.5 Attachment Agent (`server/attachment_agent.py`)

This is a LangChain-based RAG pipeline invoked on each request. The behavior branches based on whether the attachment is an image or a document.

#### Step 0: Fetch attachment metadata

Before downloading, call the Nylas attachment metadata endpoint to get the `content_type`:

```python
attachment_meta = nylas.attachments.find(
    identifier=GRANT_ID,
    attachment_id=attachment_id,
    query_params={"message_id": message_id},
)
content_type = attachment_meta.data.content_type  # e.g. "image/png", "application/pdf"
```

#### Branch A: Image attachments (`content_type.startswith("image/")`)

Do not use RAG. Instead, pass the image bytes directly to GPT-4o as multimodal input:

```python
import base64

attachment_bytes = download_attachment(attachment_id, message_id)
b64_image = base64.b64encode(attachment_bytes).decode()

llm = ChatOpenAI(model="gpt-4o", temperature=0)
response = await llm.ainvoke([
    HumanMessage(content=[
        {"type": "text", "text": query},
        {"type": "image_url", "image_url": {"url": f"data:{content_type};base64,{b64_image}"}},
    ])
])
return response.content
```

#### Branch B: Document attachments (all other `content_type` values)

Use Unstructured + FAISS RAG pipeline. Use `BytesIO` instead of a temp file, and pass the `content_type` to `partition()`:

```python
async def run_attachment_agent(attachment_id: str, message_id: str, query: str) -> str:
    # 1. Fetch metadata to get content_type
    attachment_meta = nylas.attachments.find(
        identifier=GRANT_ID,
        attachment_id=attachment_id,
        query_params={"message_id": message_id},
    )
    content_type = attachment_meta.data.content_type

    # 2. Download attachment bytes
    attachment_bytes = download_attachment(attachment_id, message_id)

    # 3. Branch: image → multimodal LLM; document → RAG
    if content_type.startswith("image/"):
        return await _answer_image_query(attachment_bytes, content_type, query)
    else:
        return await _answer_document_query(attachment_bytes, content_type, query)


async def _answer_image_query(image_bytes: bytes, content_type: str, query: str) -> str:
    b64 = base64.b64encode(image_bytes).decode()
    llm = ChatOpenAI(model="gpt-4o", temperature=0)
    response = await llm.ainvoke([
        HumanMessage(content=[
            {"type": "text", "text": query},
            {"type": "image_url", "image_url": {"url": f"data:{content_type};base64,{b64}"}},
        ])
    ])
    return response.content


async def _answer_document_query(doc_bytes: bytes, content_type: str, query: str) -> str:
    # 1. Partition with Unstructured using BytesIO (no temp file needed)
    file_stream = io.BytesIO(doc_bytes)
    elements = partition(file=file_stream, content_type=content_type)

    # 2. Chunk
    chunks = chunk_by_title(elements, max_characters=1000)

    # 3. LangChain Documents
    docs = [Document(page_content=str(chunk)) for chunk in chunks]

    # 4. Embed and store in FAISS
    embeddings = OpenAIEmbeddings(model="text-embedding-3-small")
    vectorstore = FAISS.from_documents(docs, embeddings)
    retriever = vectorstore.as_retriever(search_kwargs={"k": 4})

    # 5. RAG chain
    llm = ChatOpenAI(model="gpt-4o", temperature=0)
    prompt = ChatPromptTemplate.from_template("""
        Answer the user's question based on the following document context.
        If the context does not contain the answer, say so.

        Context:
        {context}

        Question: {question}
    """)
    chain = (
        {"context": retriever, "question": RunnablePassthrough()}
        | prompt
        | llm
        | StrOutputParser()
    )
    return await chain.ainvoke(query)
```

**Dependencies** (`server/requirements.txt`):
```
fastapi
uvicorn
nylas>=3.0.0
langchain
langchain-openai
langchain-community
faiss-cpu
unstructured[all-docs]
python-dotenv
httpx
```

---

## 6. Data Models

### Message (shared)
```typescript
interface Message {
  id: string
  subject: string
  from: EmailAddress[]
  to: EmailAddress[]
  cc: EmailAddress[]
  bcc: EmailAddress[]
  date: string               // ISO-8601
  body: string               // HTML
  attachments: Attachment[]
}

interface EmailAddress {
  name: string
  email: string
}

interface Attachment {
  id: string
  filename: string
  size: number               // bytes
  content_type: string
}

interface Draft {
  to: string
  cc: string
  bcc: string
  subject: string
  body: string
}
```

---

## 7. Configuration & Environment

### `client/.env`
```
OPENAI_API_KEY=
DEEPGRAM_API_KEY=
DAILY_API_KEY=
BOT_START_URL=http://localhost:7860/start
NEXT_PUBLIC_API_URL=http://localhost:7860
BACKEND_URL=http://localhost:8000
```

### `server/.env`
```
NYLAS_API_KEY=
NYLAS_GRANT_ID=
OPENAI_API_KEY=
```

---

## 8. Implementation Notes

### Awaiting User Confirmation in Tool Functions

The `send_message` and `delete_message` tools must suspend execution until the user clicks the dialog. Use an `asyncio.Event` pattern:

```python
# In bot.py — module-level dict keyed by a UUID per pending action
_pending_confirmations: dict[str, asyncio.Event] = {}
_confirmation_results: dict[str, bool] = {}

async def send_message(params: FunctionCallParams) -> None:
    confirm_id = str(uuid.uuid4())
    event = asyncio.Event()
    _pending_confirmations[confirm_id] = event

    await params.llm.queue_frame(RTVIServerMessageFrame(
        type="confirm_send",
        data={**params.arguments, "confirm_id": confirm_id}
    ))
    await event.wait()   # suspend until client responds
    confirmed = _confirmation_results.pop(confirm_id, False)
    _pending_confirmations.pop(confirm_id, None)

    if confirmed:
        await call_backend_send_message(params.arguments)
        await params.llm.queue_frame(TTSSpeakFrame("Message sent."))
    else:
        await params.llm.queue_frame(TTSSpeakFrame("Message cancelled."))

# In RTVIClientMessageFrame handler:
elif frame.type == "confirm_result" and frame.data:
    confirm_id = frame.data.get("confirm_id")
    confirmed = frame.data.get("confirmed", False)
    if confirm_id and confirm_id in _pending_confirmations:
        _confirmation_results[confirm_id] = confirmed
        _pending_confirmations[confirm_id].set()
```

### Inbox Context Injection at Startup

On connect, fetch inbox and inject as first user message so the LLM has context:

```python
inbox_summary = "\n".join([
    f"- ID:{m['id']} Subject:{m['subject']} From:{m['from'][0]['email']} "
    f"Attachments:{', '.join(a['filename'] for a in m['attachments'])}"
    for m in inbox_messages
])
context.add_message({
    "role": "user",
    "content": f"[SYSTEM: User's current inbox]\n{inbox_summary}"
})
```

### PushToTalkGate

Copy `PushToTalkGate` verbatim from `examples/pipecat-examples/push-to-talk/server/bot.py`. It handles:
- Suppressing `InputAudioRawFrame`, `UserStartedSpeakingFrame`, `InterruptionFrame` when gate closed
- Opening/closing gate based on `RTVIClientMessageFrame` with `type="push_to_talk"`

### WebRTC Only

Do not include `"daily"` key in `transport_params`. Only:
```python
transport_params = {
    "webrtc": lambda: TransportParams(
        audio_in_enabled=True,
        audio_out_enabled=True,
    ),
}
```

### Bot Start Endpoint

Run bot.py using Pipecat's built-in runner:
```bash
cd client && python bot.py --host 0.0.0.0 --port 7860
```

The client Next.js app's `/api/connect` route posts to `BOT_START_URL` to spin up a bot session and get WebRTC credentials.

---

## 9. User Experience Flows (Implementation Checklist)

### Startup
- [ ] App mounts → calls `/api/connect` → connects to bot via WebRTC
- [ ] `on_client_connected` fires → bot fetches inbox from backend, injects into context
- [ ] Bot sends `navigate` RTVI message with list view data → React renders ListView

### Search
- [ ] User: "Show me emails from john@google.com"
- [ ] LLM calls `show_list_view(from_address="john@google.com", query_label="From: john@google.com")`
- [ ] Tool fetches from `/messages?from_address=john@google.com`, sends `navigate` RTVI message
- [ ] React renders ListView with header "From: john@google.com"

### View Message
- [ ] User: "Open the email about the project proposal"
- [ ] LLM identifies message by subject from context, calls `show_message_view(message_id=...)`
- [ ] Tool fetches from `/messages/{id}`, sends `navigate` RTVI message
- [ ] React renders MessageView

### Compose & Send
- [ ] User: "Write an email to sarah@example.com about the meeting"
- [ ] LLM calls `show_composition_view(to="sarah@example.com", subject="Meeting")`
- [ ] User dictates body → LLM calls `update_composition(field="body", value="...")`
- [ ] User: "Send it" → LLM calls `send_message(...)`
- [ ] Tool sends `confirm_send` RTVI message → React shows dialog
- [ ] User clicks Confirm → React sends `confirm_result {confirmed: true}` → backend sends email

### Delete
- [ ] User: "Delete this email" (while viewing a message)
- [ ] LLM calls `delete_message(message_id=..., subject=...)`
- [ ] Tool sends `confirm_delete` RTVI message → React shows dialog
- [ ] User clicks Confirm → backend deletes message → bot speaks "Message deleted."

### Attachment Query
- [ ] User: "What does the PDF say about Q3 projections?"
- [ ] LLM identifies attachment from current MessageView context
- [ ] LLM calls `ask_attachment_agent(attachment_id=..., message_id=..., query="...")`
- [ ] Tool pushes TTS: "Let me analyze the document. This may take extra time."
- [ ] Tool calls `POST /attachments/query` → LangChain RAG agent runs
- [ ] Answer spoken via TTS

---

## 10. Automated Testing

### 10.1 Backend Tests (pytest)

**Test framework**: `pytest` + `pytest-asyncio` + `httpx.AsyncClient`

**File structure:**
```
server/tests/
├── conftest.py               # shared fixtures
├── test_routes.py            # FastAPI route tests
├── test_attachment_agent.py  # attachment agent unit tests
└── test_nylas_client.py      # Nylas wrapper tests
```

**`conftest.py`** — shared fixtures:
```python
import pytest
from httpx import AsyncClient, ASGITransport
from unittest.mock import AsyncMock, MagicMock, patch

@pytest.fixture
def mock_nylas():
    """Return a fully mocked Nylas client."""
    with patch("server.nylas_client.client") as mock:
        yield mock

@pytest.fixture
async def async_client(mock_nylas):
    from server.main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client
```

#### `test_routes.py`

```python
# GET /messages — returns list with attachments
async def test_list_messages_inbox(async_client, mock_nylas):
    mock_nylas.messages.list.return_value = MagicMock(data=[
        MagicMock(id="msg1", subject="Hello", date=1700000000,
                  from_=[MagicMock(name="Alice", email="alice@example.com")],
                  attachments=[MagicMock(id="att1", filename="report.pdf")])
    ])
    resp = await async_client.get("/messages?in_folder=inbox")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["messages"]) == 1
    assert data["messages"][0]["attachments"][0]["filename"] == "report.pdf"

# GET /messages/{id} — returns full message with body
async def test_get_message(async_client, mock_nylas):
    mock_nylas.messages.find.return_value = MagicMock(data=MagicMock(
        id="msg1", subject="Hello", body="<p>Hi</p>",
        from_=[MagicMock(name="Alice", email="alice@example.com")],
        to=[MagicMock(name="Bob", email="bob@example.com")],
        cc=[], bcc=[], date=1700000000, attachments=[],
    ))
    resp = await async_client.get("/messages/msg1")
    assert resp.status_code == 200
    assert resp.json()["body"] == "<p>Hi</p>"

# DELETE /messages/{id} — returns 204
async def test_delete_message(async_client, mock_nylas):
    mock_nylas.messages.destroy.return_value = None
    resp = await async_client.delete("/messages/msg1")
    assert resp.status_code == 204
    mock_nylas.messages.destroy.assert_called_once()

# POST /messages — calls nylas send, returns 201
async def test_send_message(async_client, mock_nylas):
    mock_nylas.messages.send.return_value = MagicMock(data=MagicMock(id="msg2"))
    payload = {"to": [{"name": "Bob", "email": "bob@example.com"}],
               "cc": [], "bcc": [], "subject": "Meeting", "body": "Let's meet."}
    resp = await async_client.post("/messages", json=payload)
    assert resp.status_code == 201
    mock_nylas.messages.send.assert_called_once()

# POST /attachments/query — delegates to agent, returns answer
async def test_attachment_query(async_client):
    with patch("server.main.run_attachment_agent", new=AsyncMock(return_value="Q3 was $5M.")):
        resp = await async_client.post("/attachments/query", json={
            "attachment_id": "att1", "message_id": "msg1",
            "query": "What were Q3 revenues?"
        })
    assert resp.status_code == 200
    assert resp.json()["answer"] == "Q3 was $5M."

# Error cases
async def test_get_message_not_found(async_client, mock_nylas):
    mock_nylas.messages.find.side_effect = Exception("Not found")
    resp = await async_client.get("/messages/missing")
    assert resp.status_code == 404
```

#### `test_attachment_agent.py`

```python
# Document branch: partition → chunk → embed → answer
async def test_document_rag_pipeline():
    mock_bytes = b"%PDF-fake content"
    mock_content_type = "application/pdf"
    mock_elements = [MagicMock(__str__=lambda s: "Revenue was $5M in Q3.")]
    mock_chunks = [MagicMock(__str__=lambda s: "Revenue was $5M in Q3.")]
    expected_answer = "Q3 revenue was $5M."

    with (
        patch("server.attachment_agent.partition", return_value=mock_elements),
        patch("server.attachment_agent.chunk_by_title", return_value=mock_chunks),
        patch("server.attachment_agent.FAISS") as mock_faiss,
        patch("server.attachment_agent.OpenAIEmbeddings"),
        patch("server.attachment_agent.ChatOpenAI") as mock_llm_cls,
    ):
        mock_retriever = MagicMock()
        mock_faiss.from_documents.return_value.as_retriever.return_value = mock_retriever
        mock_chain = AsyncMock(return_value=expected_answer)
        # patch chain.ainvoke via the composed chain
        with patch("server.attachment_agent._build_rag_chain", return_value=mock_chain):
            result = await _answer_document_query(mock_bytes, mock_content_type, "What was Q3 revenue?")
    assert result == expected_answer

# Image branch: passes base64 to multimodal LLM
async def test_image_multimodal_path():
    fake_png = b"\x89PNG\r\n"
    mock_response = MagicMock(content="The image shows a bar chart.")

    with patch("server.attachment_agent.ChatOpenAI") as mock_llm_cls:
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value = mock_response
        mock_llm_cls.return_value = mock_llm
        result = await _answer_image_query(fake_png, "image/png", "What does this chart show?")

    assert result == "The image shows a bar chart."
    call_args = mock_llm.ainvoke.call_args[0][0]
    image_block = call_args[0].content[1]
    assert image_block["type"] == "image_url"
    assert image_block["image_url"]["url"].startswith("data:image/png;base64,")

# Branch routing: image → _answer_image_query; document → _answer_document_query
async def test_branch_routing_image(mock_nylas):
    mock_nylas.attachments.find.return_value.data.content_type = "image/jpeg"
    with (
        patch("server.attachment_agent.download_attachment", return_value=b"img"),
        patch("server.attachment_agent._answer_image_query", new=AsyncMock(return_value="ok")) as mock_img,
        patch("server.attachment_agent._answer_document_query", new=AsyncMock(return_value="nope")),
    ):
        await run_attachment_agent("att1", "msg1", "describe this")
    mock_img.assert_called_once()

async def test_branch_routing_pdf(mock_nylas):
    mock_nylas.attachments.find.return_value.data.content_type = "application/pdf"
    with (
        patch("server.attachment_agent.download_attachment", return_value=b"pdf"),
        patch("server.attachment_agent._answer_image_query", new=AsyncMock(return_value="nope")),
        patch("server.attachment_agent._answer_document_query", new=AsyncMock(return_value="ok")) as mock_doc,
    ):
        await run_attachment_agent("att1", "msg1", "summarize")
    mock_doc.assert_called_once()
```

**Run command:** `cd server && pytest tests/ -v --asyncio-mode=auto`

---

### 10.2 Pipecat Bot Tests (pytest)

**Framework**: `pytest-asyncio`; mock Pipecat frame processors and transport.

**File structure:**
```
client/tests/
├── conftest.py
├── test_push_to_talk_gate.py
└── test_tools.py
```

#### `test_push_to_talk_gate.py`

```python
import pytest
from pipecat.frames.frames import InputAudioRawFrame, UserStartedSpeakingFrame, InterruptionFrame
from pipecat.processors.frameworks.rtvi import RTVIClientMessageFrame
from bot import PushToTalkGate

@pytest.fixture
def gate():
    g = PushToTalkGate()
    g._output_frames = []
    async def capture_push(frame, direction=None):
        g._output_frames.append(frame)
    g.push_frame = capture_push
    return g

async def test_gate_suppresses_audio_when_closed(gate):
    frame = InputAudioRawFrame(audio=b"pcm", sample_rate=16000, num_channels=1)
    await gate.process_frame(frame, None)
    assert frame not in gate._output_frames

async def test_gate_opens_on_start_message(gate):
    msg = RTVIClientMessageFrame(type="push_to_talk", data={"state": "start"})
    await gate.process_frame(msg, None)
    assert gate._gate_opened is True

async def test_gate_passes_audio_when_open(gate):
    open_msg = RTVIClientMessageFrame(type="push_to_talk", data={"state": "start"})
    await gate.process_frame(open_msg, None)
    frame = InputAudioRawFrame(audio=b"pcm", sample_rate=16000, num_channels=1)
    await gate.process_frame(frame, None)
    assert frame in gate._output_frames

async def test_gate_closes_on_stop_message(gate):
    open_msg = RTVIClientMessageFrame(type="push_to_talk", data={"state": "start"})
    await gate.process_frame(open_msg, None)
    close_msg = RTVIClientMessageFrame(type="push_to_talk", data={"state": "stop"})
    await gate.process_frame(close_msg, None)
    assert gate._gate_opened is False
```

#### `test_tools.py`

```python
from unittest.mock import AsyncMock, MagicMock, patch
import asyncio

# Test show_list_view: calls backend, pushes navigate RTVI frame
async def test_show_list_view_calls_backend_and_pushes_frame():
    params = MagicMock()
    params.arguments = {"query_label": "Inbox", "in_folder": "inbox"}
    params.llm.queue_frame = AsyncMock()

    mock_response = {"messages": [{"id": "m1", "subject": "Hello"}], "total": 1}
    with patch("bot.httpx.AsyncClient") as mock_http:
        mock_http.return_value.__aenter__.return_value.get = AsyncMock(
            return_value=MagicMock(json=lambda: mock_response, raise_for_status=lambda: None)
        )
        await show_list_view(params)

    params.llm.queue_frame.assert_called_once()
    pushed = params.llm.queue_frame.call_args[0][0]
    assert pushed.type == "navigate"
    assert pushed.data["view"] == "list"

# Test send_message: suspends, then sends on confirm
async def test_send_message_confirmed():
    params = MagicMock()
    params.arguments = {"to": "bob@example.com", "subject": "Hi", "body": "Hello"}
    params.llm.queue_frame = AsyncMock()

    async def simulate_confirm():
        await asyncio.sleep(0.01)
        # find the pending event and set it with confirmed=True
        confirm_id = list(_pending_confirmations.keys())[0]
        _confirmation_results[confirm_id] = True
        _pending_confirmations[confirm_id].set()

    with patch("bot.httpx.AsyncClient") as mock_http:
        mock_http.return_value.__aenter__.return_value.post = AsyncMock(
            return_value=MagicMock(raise_for_status=lambda: None)
        )
        asyncio.create_task(simulate_confirm())
        await send_message(params)

    calls = [c[0][0].type for c in params.llm.queue_frame.call_args_list if hasattr(c[0][0], "type")]
    assert "confirm_send" in calls

# Test delete_message: speaks "Deletion cancelled." on denial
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

    tts_frames = [c[0][0] for c in params.llm.queue_frame.call_args_list
                  if hasattr(c[0][0], "__class__") and "TTSSpeakFrame" in type(c[0][0]).__name__]
    assert any("cancelled" in f.text.lower() for f in tts_frames)

# Test ask_attachment_agent: pushes TTSSpeakFrame before calling backend
async def test_ask_attachment_agent_pushes_tts_first():
    params = MagicMock()
    params.arguments = {"attachment_id": "att1", "message_id": "msg1", "query": "summarize"}
    frames_pushed = []
    params.llm.queue_frame = AsyncMock(side_effect=lambda f: frames_pushed.append(f))

    with patch("bot.httpx.AsyncClient") as mock_http:
        mock_http.return_value.__aenter__.return_value.post = AsyncMock(
            return_value=MagicMock(json=lambda: {"answer": "doc summary"}, raise_for_status=lambda: None)
        )
        await ask_attachment_agent(params)

    # First frame should be the "analyzing" TTS frame
    assert "analyze" in frames_pushed[0].text.lower()
```

**Run command:** `cd client && pytest tests/ -v --asyncio-mode=auto`

---

### 10.3 Frontend Tests (Jest + React Testing Library)

**Framework**: Jest + `@testing-library/react` + `@testing-library/user-event`; mock `@pipecat-ai/client-react`.

**File structure:**
```
client/src/__tests__/
├── ListView.test.tsx
├── MessageView.test.tsx
├── CompositionView.test.tsx
├── ConfirmDialog.test.tsx
└── App.test.tsx
```

**`__mocks__/@pipecat-ai/client-react.ts`** — mock the SDK:
```typescript
export const usePipecatClient = jest.fn(() => ({
  sendClientMessage: jest.fn(),
  state: "ready",
}));
export const PipecatProvider = ({ children }: any) => children;
```

#### `ListView.test.tsx`

```typescript
import { render, screen } from "@testing-library/react";
import { ListView } from "../components/ListView";

const messages = [
  { id: "m1", subject: "Hello", from: [{ name: "Alice", email: "alice@ex.com" }],
    attachments: [{ id: "a1", filename: "report.pdf", size: 1024, content_type: "application/pdf" }] },
];

test("renders query label in header", () => {
  render(<ListView query="Inbox" messages={messages} total={1} page={0} />);
  expect(screen.getByText("Inbox")).toBeInTheDocument();
});

test("renders sender and subject", () => {
  render(<ListView query="Inbox" messages={messages} total={1} page={0} />);
  expect(screen.getByText(/Alice/)).toBeInTheDocument();
  expect(screen.getByText("Hello")).toBeInTheDocument();
});

test("renders attachment filenames", () => {
  render(<ListView query="Inbox" messages={messages} total={1} page={0} />);
  expect(screen.getByText(/report\.pdf/)).toBeInTheDocument();
});

test("shows pagination controls", () => {
  render(<ListView query="Inbox" messages={messages} total={15} page={0} />);
  expect(screen.getByRole("button", { name: /next/i })).toBeInTheDocument();
});
```

#### `ConfirmDialog.test.tsx`

```typescript
import { render, screen, fireEvent } from "@testing-library/react";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { usePipecatClient } from "@pipecat-ai/client-react";

test("shows subject in delete dialog", () => {
  render(<ConfirmDialog type="delete"
    payload={{ message_id: "m1", subject: "Re: Lunch" }}
    onConfirm={jest.fn()} onCancel={jest.fn()} />);
  expect(screen.getByText(/Re: Lunch/)).toBeInTheDocument();
});

test("confirm button calls onConfirm and sends RTVI message", () => {
  const mockSend = jest.fn();
  (usePipecatClient as jest.Mock).mockReturnValue({ sendClientMessage: mockSend, state: "ready" });
  const onConfirm = jest.fn();

  render(<ConfirmDialog type="delete"
    payload={{ message_id: "m1", subject: "Re: Lunch", confirm_id: "uuid-1" }}
    onConfirm={onConfirm} onCancel={jest.fn()} />);

  fireEvent.click(screen.getByRole("button", { name: /confirm/i }));
  expect(onConfirm).toHaveBeenCalled();
  expect(mockSend).toHaveBeenCalledWith("confirm_result", { confirmed: true, confirm_id: "uuid-1" });
});

test("cancel button calls onCancel and sends RTVI message with confirmed=false", () => {
  const mockSend = jest.fn();
  (usePipecatClient as jest.Mock).mockReturnValue({ sendClientMessage: mockSend, state: "ready" });
  const onCancel = jest.fn();

  render(<ConfirmDialog type="delete"
    payload={{ message_id: "m1", subject: "Re: Lunch", confirm_id: "uuid-2" }}
    onConfirm={jest.fn()} onCancel={onCancel} />);

  fireEvent.click(screen.getByRole("button", { name: /cancel/i }));
  expect(onCancel).toHaveBeenCalled();
  expect(mockSend).toHaveBeenCalledWith("confirm_result", { confirmed: false, confirm_id: "uuid-2" });
});
```

#### `App.test.tsx` — RTVI message dispatch

```typescript
import { render, act } from "@testing-library/react";
import App from "../components/App";

let serverMessageHandler: (msg: any) => void;
jest.mock("@pipecat-ai/client-react", () => ({
  PipecatProvider: ({ children, onServerMessage }: any) => {
    serverMessageHandler = onServerMessage;
    return children;
  },
  usePipecatClient: () => ({ sendClientMessage: jest.fn(), state: "ready" }),
}));

test("navigate:list renders ListView", () => {
  const { getByText } = render(<App />);
  act(() => serverMessageHandler({
    type: "navigate",
    data: { view: "list", query_label: "Inbox", messages: [], total: 0, offset: 0 },
  }));
  expect(getByText("Inbox")).toBeInTheDocument();
});

test("navigate:message renders MessageView", () => {
  const { getByText } = render(<App />);
  act(() => serverMessageHandler({
    type: "navigate",
    data: { view: "message", message: {
      id: "m1", subject: "Hello World", from: [{ name: "Alice", email: "a@b.com" }],
      to: [], cc: [], bcc: [], date: "2024-01-01", body: "<p>hi</p>", attachments: [],
    }},
  }));
  expect(getByText("Hello World")).toBeInTheDocument();
});

test("confirm_delete shows ConfirmDialog", () => {
  const { getByRole } = render(<App />);
  act(() => serverMessageHandler({
    type: "confirm_delete",
    data: { message_id: "m1", subject: "Re: Lunch", confirm_id: "uid-1" },
  }));
  expect(getByRole("button", { name: /confirm/i })).toBeInTheDocument();
});
```

**Run command:** `cd client && npx jest --coverage`

---

### 10.4 Test Configuration Files

**`server/pytest.ini`:**
```ini
[pytest]
asyncio_mode = auto
testpaths = tests
```

**`client/jest.config.ts`:**
```typescript
export default {
  testEnvironment: "jsdom",
  setupFilesAfterFramework: ["@testing-library/jest-dom"],
  moduleNameMapper: {
    "^@pipecat-ai/(.*)$": "<rootDir>/src/__mocks__/@pipecat-ai/$1",
  },
};
```

**`server/requirements-test.txt`:**
```
pytest
pytest-asyncio
httpx
```

**`client/package.json` (test deps):**
```json
{
  "devDependencies": {
    "jest": "^29",
    "@types/jest": "^29",
    "ts-jest": "^29",
    "@testing-library/react": "^14",
    "@testing-library/jest-dom": "^6",
    "@testing-library/user-event": "^14",
    "jest-environment-jsdom": "^29"
  }
}
```
