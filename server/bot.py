import asyncio
import os
import uuid

import httpx
from dotenv import load_dotenv
from loguru import logger
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.frames.frames import (
    Frame,
    InputAudioRawFrame,
    InterruptionFrame,
    LLMRunFrame,
    StartFrame,
    TTSSpeakFrame,
    UserStartedSpeakingFrame,
)
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.task import PipelineParams, PipelineTask
from pipecat.adapters.schemas.function_schema import FunctionSchema
from pipecat.adapters.schemas.tools_schema import ToolsSchema
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.processors.frameworks.rtvi import RTVIClientMessageFrame, RTVIServerMessageFrame
from pipecat.services.deepgram.stt import DeepgramSTTService
from pipecat.services.deepgram.tts import DeepgramTTSService
from pipecat.services.openai.llm import OpenAILLMService
from pipecat.transports.base_transport import BaseTransport
from pipecat.transports.daily.transport import DailyParams
from pipecat.transports.daily.transport import DailyTransport

load_dotenv(override=True)

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")

SYSTEM_PROMPT = """You are Flame, a voice-controlled email assistant. The user interacts with you exclusively by voice.
Your responses will be converted to speech, so never use markdown, bullet points, or special characters.
Use the provided tools to navigate the UI, compose and send emails, and answer questions.
When a user references an email, identify it from context (subject, sender, etc.) before acting."""

# Pending confirmation events keyed by confirm_id
_pending_confirmations: dict[str, asyncio.Event] = {}
_confirmation_results: dict[str, bool] = {}


class PushToTalkGate(FrameProcessor):
    def __init__(self):
        super().__init__()
        self._gate_opened = False

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)

        if isinstance(frame, StartFrame):
            await self.push_frame(frame, direction)

        elif isinstance(frame, RTVIClientMessageFrame):
            self._handle_rtvi_frame(frame)
            await self.push_frame(frame, direction)

        if not self._gate_opened and isinstance(
            frame,
            (
                InputAudioRawFrame,
                UserStartedSpeakingFrame,
                InterruptionFrame,
            ),
        ):
            logger.trace(f"{frame.__class__.__name__} suppressed - Button not pressed")
        else:
            await self.push_frame(frame, direction)

    def _handle_rtvi_frame(self, frame: RTVIClientMessageFrame):
        if frame.type == "push_to_talk" and frame.data:
            data = frame.data
            if data.get("state") == "start":
                self._gate_opened = True
                logger.info("Input gate opened - user started talking")
            elif data.get("state") == "stop":
                self._gate_opened = False
                logger.info("Input gate closed - user stopped talking")


async def fetch_inbox_messages() -> list[dict]:
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{BACKEND_URL}/messages", params={"in_folder": "inbox", "limit": 10})
            resp.raise_for_status()
            data = resp.json()
            return data.get("messages", [])
    except Exception as e:
        logger.error(f"Failed to fetch inbox: {e}")
        return []


async def show_list_view(params) -> None:
    args = params.arguments
    query_label = args.get("query_label", "Inbox")
    query_params = {"limit": args.get("limit", 10), "offset": args.get("offset", 0)}
    if args.get("subject"):
        query_params["subject"] = args["subject"]
    if args.get("from_address"):
        query_params["from_address"] = args["from_address"]
    if args.get("to_address"):
        query_params["to_address"] = args["to_address"]
    if args.get("in_folder"):
        query_params["in_folder"] = args["in_folder"]
    if args.get("unread") is not None:
        query_params["unread"] = args["unread"]
    if args.get("starred") is not None:
        query_params["starred"] = args["starred"]
    if args.get("filename"):
        query_params["filename"] = args["filename"]

    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{BACKEND_URL}/messages", params=query_params)
            resp.raise_for_status()
            data = resp.json()
    except Exception as e:
        logger.error(f"show_list_view backend error: {e}")
        data = {"messages": [], "total": 0}

    await params.llm.queue_frame(RTVIServerMessageFrame(
        type="navigate",
        data={
            "view": "list",
            "query_label": query_label,
            "messages": data.get("messages", []),
            "total": data.get("total", 0),
            "offset": args.get("offset", 0),
        },
    ))


async def show_message_view(params) -> None:
    message_id = params.arguments.get("message_id")
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{BACKEND_URL}/messages/{message_id}")
            resp.raise_for_status()
            message = resp.json()
    except Exception as e:
        logger.error(f"show_message_view backend error: {e}")
        message = {}

    await params.llm.queue_frame(RTVIServerMessageFrame(
        type="navigate",
        data={"view": "message", "message": message},
    ))


async def show_composition_view(params) -> None:
    args = params.arguments
    draft = {
        "to": args.get("to", ""),
        "cc": args.get("cc", ""),
        "bcc": args.get("bcc", ""),
        "subject": args.get("subject", ""),
        "body": args.get("body", ""),
    }
    await params.llm.queue_frame(RTVIServerMessageFrame(
        type="navigate",
        data={"view": "composition", "draft": draft},
    ))


async def update_composition(params) -> None:
    args = params.arguments
    await params.llm.queue_frame(RTVIServerMessageFrame(
        type="update_draft",
        data={"field": args.get("field"), "value": args.get("value")},
    ))


async def send_message(params) -> None:
    confirm_id = str(uuid.uuid4())
    event = asyncio.Event()
    _pending_confirmations[confirm_id] = event

    await params.llm.queue_frame(RTVIServerMessageFrame(
        type="confirm_send",
        data={**params.arguments, "confirm_id": confirm_id},
    ))
    await event.wait()
    confirmed = _confirmation_results.pop(confirm_id, False)
    _pending_confirmations.pop(confirm_id, None)

    if confirmed:
        args = params.arguments

        def parse_recipients(field_val):
            if not field_val:
                return []
            if isinstance(field_val, list):
                return field_val
            return [{"name": "", "email": e.strip()} for e in field_val.split(",") if e.strip()]

        payload = {
            "to": parse_recipients(args.get("to", "")),
            "cc": parse_recipients(args.get("cc", "")),
            "bcc": parse_recipients(args.get("bcc", "")),
            "subject": args.get("subject", ""),
            "body": args.get("body", ""),
        }
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(f"{BACKEND_URL}/messages", json=payload)
                resp.raise_for_status()
        except Exception as e:
            logger.error(f"send_message backend error: {e}")
        await params.llm.queue_frame(TTSSpeakFrame("Message sent."))
    else:
        await params.llm.queue_frame(TTSSpeakFrame("Message cancelled."))


async def delete_message(params) -> None:
    confirm_id = str(uuid.uuid4())
    event = asyncio.Event()
    _pending_confirmations[confirm_id] = event

    await params.llm.queue_frame(RTVIServerMessageFrame(
        type="confirm_delete",
        data={**params.arguments, "confirm_id": confirm_id},
    ))
    await event.wait()
    confirmed = _confirmation_results.pop(confirm_id, False)
    _pending_confirmations.pop(confirm_id, None)

    if confirmed:
        message_id = params.arguments.get("message_id")
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.delete(f"{BACKEND_URL}/messages/{message_id}")
                resp.raise_for_status()
        except Exception as e:
            logger.error(f"delete_message backend error: {e}")
        await params.llm.queue_frame(TTSSpeakFrame("Message deleted."))
    else:
        await params.llm.queue_frame(TTSSpeakFrame("Deletion cancelled."))


async def ask_attachment_agent(params) -> None:
    await params.llm.queue_frame(TTSSpeakFrame("Let me analyze the document. This may take extra time."))
    args = params.arguments
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(
                f"{BACKEND_URL}/attachments/query",
                json={
                    "attachment_id": args.get("attachment_id"),
                    "message_id": args.get("message_id"),
                    "query": args.get("query"),
                },
            )
            resp.raise_for_status()
            data = resp.json()
            answer = data.get("answer", "I could not find an answer.")
    except Exception as e:
        logger.error(f"ask_attachment_agent backend error: {e}")
        answer = "I encountered an error while analyzing the document."

    await params.llm.queue_frame(TTSSpeakFrame(answer))


def _register_tools(llm: OpenAILLMService):
    llm.register_function("show_list_view", show_list_view)
    llm.register_function("show_message_view", show_message_view)
    llm.register_function("show_composition_view", show_composition_view)
    llm.register_function("update_composition", update_composition)
    llm.register_function("send_message", send_message)
    llm.register_function("delete_message", delete_message)
    llm.register_function("ask_attachment_agent", ask_attachment_agent)


tools = ToolsSchema(standard_tools=[
    FunctionSchema(
        name="show_list_view",
        description="Display a list of emails matching the given search criteria. Call this when the user asks to see emails, search, or browse their inbox.",
        properties={
            "query_label": {"type": "string", "description": "Human-readable label for the header, e.g. 'Inbox' or 'From: john@google.com'"},
            "subject": {"type": "string"},
            "from_address": {"type": "string"},
            "to_address": {"type": "string"},
            "in_folder": {"type": "string", "description": "Folder name, e.g. 'inbox', 'sent', 'trash'"},
            "unread": {"type": "boolean"},
            "starred": {"type": "boolean"},
            "filename": {"type": "string", "description": "Attachment filename filter"},
            "limit": {"type": "integer", "default": 10},
            "offset": {"type": "integer", "default": 0},
        },
        required=["query_label"],
    ),
    FunctionSchema(
        name="show_message_view",
        description="Display the full content of a specific email message.",
        properties={
            "message_id": {"type": "string", "description": "The ID of the message to display"},
        },
        required=["message_id"],
    ),
    FunctionSchema(
        name="show_composition_view",
        description="Open the email composition view, optionally pre-populated with recipient and content.",
        properties={
            "to": {"type": "string"},
            "cc": {"type": "string"},
            "bcc": {"type": "string"},
            "subject": {"type": "string"},
            "body": {"type": "string"},
        },
        required=[],
    ),
    FunctionSchema(
        name="update_composition",
        description="Update a single field in the currently open composition view. Use this as the user dictates parts of their email.",
        properties={
            "field": {"type": "string", "enum": ["to", "cc", "bcc", "subject", "body"]},
            "value": {"type": "string"},
        },
        required=["field", "value"],
    ),
    FunctionSchema(
        name="send_message",
        description="Send the currently composed email. This will show a confirmation dialog the user must accept.",
        properties={
            "to": {"type": "string"},
            "cc": {"type": "string"},
            "bcc": {"type": "string"},
            "subject": {"type": "string"},
            "body": {"type": "string"},
        },
        required=["to", "subject", "body"],
    ),
    FunctionSchema(
        name="delete_message",
        description="Delete a specific email message after user confirmation.",
        properties={
            "message_id": {"type": "string"},
            "subject": {"type": "string", "description": "Subject line of the message, shown in confirmation dialog"},
        },
        required=["message_id", "subject"],
    ),
    FunctionSchema(
        name="ask_attachment_agent",
        description="Ask a question about the content of an email attachment. Use this when the user wants to know what is inside an attached file.",
        properties={
            "attachment_id": {"type": "string", "description": "The ID of the attachment to analyze"},
            "message_id": {"type": "string", "description": "The ID of the message that contains the attachment"},
            "query": {"type": "string", "description": "The user's question about the attachment content"},
        },
        required=["attachment_id", "message_id", "query"],
    ),
])


async def run_bot(transport: BaseTransport):
    logger.info("Starting Flame bot")

    stt = DeepgramSTTService(api_key=os.getenv("DEEPGRAM_API_KEY"))
    tts = DeepgramTTSService(api_key=os.getenv("DEEPGRAM_API_KEY"))
    llm = OpenAILLMService(
        api_key=os.getenv("OPENAI_API_KEY"),
        settings=OpenAILLMService.Settings(
            system_instruction=SYSTEM_PROMPT,
            model="gpt-4o",
        ),
    )

    _register_tools(llm)

    push_to_talk_gate = PushToTalkGate()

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
        logger.info("Client connected")
        inbox_messages = await fetch_inbox_messages()
        if inbox_messages:
            inbox_summary = "\n".join([
                f"- ID:{m['id']} Subject:{m['subject']} From:{m['from'][0]['email'] if m.get('from') else 'unknown'} "
                f"Attachments:{', '.join(a['filename'] for a in m.get('attachments', []))}"
                for m in inbox_messages
            ])
        else:
            inbox_summary = "(No messages found)"

        context.add_message({
            "role": "user",
            "content": f"[SYSTEM: User's current inbox]\n{inbox_summary}"
        })
        await task.queue_frames([LLMRunFrame()])

    @transport.event_handler("on_client_disconnected")
    async def on_client_disconnected(transport, client):
        logger.info("Client disconnected")
        await task.cancel()

    @task.rtvi.event_handler("on_client_message")
    async def on_client_message(rtvi, frame: RTVIClientMessageFrame):
        if frame.type == "confirm_result" and frame.data:
            confirm_id = frame.data.get("confirm_id")
            confirmed = frame.data.get("confirmed", False)
            if confirm_id and confirm_id in _pending_confirmations:
                _confirmation_results[confirm_id] = confirmed
                _pending_confirmations[confirm_id].set()

    runner = PipelineRunner(handle_sigint=False)
    await runner.run(task)


async def run_bot_session(room_url: str, token: str):
    transport = DailyTransport(
        room_url,
        token,
        "Flame",
        DailyParams(audio_in_enabled=True, audio_out_enabled=True),
    )
    await run_bot(transport)
