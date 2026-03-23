import pytest
from unittest.mock import AsyncMock, MagicMock
from pipecat.frames.frames import InputAudioRawFrame, UserStartedSpeakingFrame, InterruptionFrame
from pipecat.processors.frameworks.rtvi import RTVIClientMessageFrame
from server.bot import PushToTalkGate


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
    msg = RTVIClientMessageFrame(msg_id="test", type="push_to_talk", data={"state": "start"})
    await gate.process_frame(msg, None)
    assert gate._gate_opened is True


async def test_gate_passes_audio_when_open(gate):
    open_msg = RTVIClientMessageFrame(msg_id="test", type="push_to_talk", data={"state": "start"})
    await gate.process_frame(open_msg, None)
    frame = InputAudioRawFrame(audio=b"pcm", sample_rate=16000, num_channels=1)
    await gate.process_frame(frame, None)
    assert frame in gate._output_frames


async def test_gate_stays_open_on_stop_before_turn_stopped(gate):
    open_msg = RTVIClientMessageFrame(msg_id="test", type="push_to_talk", data={"state": "start"})
    await gate.process_frame(open_msg, None)
    close_msg = RTVIClientMessageFrame(msg_id="test", type="push_to_talk", data={"state": "stop"})
    await gate.process_frame(close_msg, None)
    assert gate._gate_opened is True


async def test_gate_closes_when_turn_stops_after_button_release(gate):
    open_msg = RTVIClientMessageFrame(msg_id="test", type="push_to_talk", data={"state": "start"})
    await gate.process_frame(open_msg, None)
    close_msg = RTVIClientMessageFrame(msg_id="test", type="push_to_talk", data={"state": "stop"})
    await gate.process_frame(close_msg, None)
    gate.notify_turn_stopped()
    assert gate._gate_opened is False


async def test_gate_closes_when_button_released_after_turn_stopped(gate):
    open_msg = RTVIClientMessageFrame(msg_id="test", type="push_to_talk", data={"state": "start"})
    await gate.process_frame(open_msg, None)
    gate.notify_turn_stopped()
    assert gate._gate_opened is True  # still open — button not yet released
    close_msg = RTVIClientMessageFrame(msg_id="test", type="push_to_talk", data={"state": "stop"})
    await gate.process_frame(close_msg, None)
    assert gate._gate_opened is False
