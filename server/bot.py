import json
import os

from dotenv import load_dotenv
from loguru import logger
from pipecat.adapters.schemas.tools_schema import ToolsSchema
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
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
    UserTurnStoppedMessage,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.processors.frameworks.rtvi import RTVIClientMessageFrame, RTVIServerMessageFrame
from pipecat.services.deepgram.stt import DeepgramSTTService
from pipecat.services.cartesia.tts import CartesiaTTSService
from pipecat.services.openai.llm import OpenAILLMService
from pipecat.transports.base_transport import BaseTransport
from pipecat.transports.daily.transport import DailyParams
from pipecat.transports.daily.transport import DailyTransport
from pipecat.frames.frames import FunctionCallFromLLM
from openai.types.chat import ChatCompletionAssistantMessageParam, ChatCompletionToolMessageParam
from openai.types.chat.chat_completion_message_function_tool_call_param import (
    ChatCompletionMessageFunctionToolCallParam,
    Function as ToolCallFunction,
)

from pipecat.turns.user_stop.base_user_turn_stop_strategy import BaseUserTurnStopStrategy


from server.bot_tools import (
    ListViewController,
    ask_attachment_agent,
    delete_message,
    send_message,
    set_grant_id,
    show_composition_view,
    show_message_view,
    update_composition,
    _pending_confirmations,
    _confirmation_results,
)


load_dotenv(override=True)

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")

SYSTEM_PROMPT = """You are Flame, a voice-controlled email assistant. The user interacts with you exclusively by voice.
Your responses will be converted to speech, so never use markdown, bullet points, or special characters.
Use the provided tools to navigate the UI, compose and send emails, and answer questions.
When a user references an email, identify it from context (subject, sender, etc.) before acting."""



class PushToTalkGate(FrameProcessor):
    def __init__(self):
        super().__init__()
        self._gate_opened = False
        self._button_released = False
        self._turn_stopped = False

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

    def notify_turn_stopped(self):
        self._turn_stopped = True
        if self._button_released:
            self._gate_opened = False
            logger.info("Input gate closed - turn ended and button already released")

    def _handle_rtvi_frame(self, frame: RTVIClientMessageFrame):
        if frame.type == "push_to_talk" and frame.data:
            data = frame.data
            if data.get("state") == "start":
                self._gate_opened = True
                self._button_released = False
                self._turn_stopped = False
                logger.info("Input gate opened - user started talking")
            elif data.get("state") == "stop":
                self._button_released = True
                if self._turn_stopped:
                    self._gate_opened = False
                    logger.info("Input gate closed - button released after turn ended")
                else:
                    logger.info("Button released - waiting for turn to end before closing gate")



async def run_bot(transport: BaseTransport, grant_id: str):
    logger.info("Starting Flame bot")
    set_grant_id(grant_id)

    list_view_controller = ListViewController()

    _TOOL_FUNCTIONS = [
        list_view_controller.show_list_view,
        list_view_controller.show_next_page,
        list_view_controller.show_previous_page,
        show_message_view,
        show_composition_view,
        update_composition,
        send_message,
        delete_message,
        ask_attachment_agent,
    ]
    tools = ToolsSchema(standard_tools=_TOOL_FUNCTIONS)

    stt = DeepgramSTTService(api_key=os.getenv("DEEPGRAM_API_KEY"))
    tts = CartesiaTTSService(
        api_key=os.getenv("CARTESIA_API_KEY"),
        settings=CartesiaTTSService.Settings(
            voice="71a7ad14-091c-4e8e-a314-022ece01c121",  # British Reading Lady
        ),
    )
    llm = OpenAILLMService(
        api_key=os.getenv("OPENAI_API_KEY"),
        settings=OpenAILLMService.Settings(
            system_instruction=SYSTEM_PROMPT,
            model=os.getenv("LLM_MODEL_NAME", "gpt-4o-mini"),
        ),
    )

    for fn in _TOOL_FUNCTIONS:
        if fn is ask_attachment_agent:
            llm.register_direct_function(fn, timeout_secs=125.0)
        else:
            llm.register_direct_function(fn)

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

    @user_aggregator.event_handler("on_user_turn_stopped")
    async def on_user_turn_stopped(aggregator, strategy: BaseUserTurnStopStrategy, message: UserTurnStoppedMessage):
        push_to_talk_gate.notify_turn_stopped()
        await task.queue_frames([RTVIServerMessageFrame(
            data={"type": "user_turn_stopped", "data": {}}
        )])

    @llm.event_handler("on_function_calls_started")                                                                                                    
    async def on_function_calls_started(service, function_calls: list[FunctionCallFromLLM]):                                                           
        for function_call in function_calls:                                                                                                           
            if function_call.function_name == "ask_attachment_agent":                                                                                  
                await tts.queue_frame(TTSSpeakFrame("Please wait while I analyze the document."))

    @transport.event_handler("on_client_connected")
    async def on_client_connected(transport, client):
        logger.info("Client connected")
        inbox_data = await list_view_controller.load_initial_inbox(task)
        inbox_summary = json.dumps(inbox_data)

        TOOL_CALL_ID = "call_initial_inbox"
        context.add_message(
            ChatCompletionAssistantMessageParam(
                role="assistant",
                tool_calls=[
                    ChatCompletionMessageFunctionToolCallParam(
                        id=TOOL_CALL_ID,
                        type="function",
                        function=ToolCallFunction(
                            name="show_list_view",
                            arguments=json.dumps({"query_label": "inbox", "in_folder": "inbox"}),
                        ),
                    )
                ],
            )
        )
        context.add_message(
            ChatCompletionToolMessageParam(
                role="tool",
                content=inbox_summary,
                tool_call_id=TOOL_CALL_ID,
            )
        )
        introduction = """Provide a short introduction to the user describing your ablitiy to help them:
        (1) navigate email folders
        (2) read messages
        (3) compose and send emails
        (4) delete emails
        (5) analyze attachments

        Do NOT summarize the current inbox view.
        """
        context.add_message({
            "role": "user", 
            "content": introduction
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


async def run_bot_session(room_url: str, token: str, grant_id: str):
    transport = DailyTransport(
        room_url,
        token,
        "Flame",
        DailyParams(audio_in_enabled=True, audio_out_enabled=True),
    )
    await run_bot(transport, grant_id)
