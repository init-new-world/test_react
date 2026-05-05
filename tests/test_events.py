import time
from src.events import (
    UserMessageEvent,
    AgentMessageEvent,
    ToolCallEvent,
    ToolParkedEvent,
    ToolResultEvent,
)


def test_user_message_event():
    ev = UserMessageEvent(content="hello")
    assert ev.content == "hello"
    assert ev.timestamp > 0


def test_agent_message_event():
    ev = AgentMessageEvent(content="hi there")
    assert ev.content == "hi there"


def test_tool_call_event():
    def dummy():
        return 42

    ev = ToolCallEvent(call_id="abc", name="test_tool", args={"x": 1}, callable=dummy)
    assert ev.call_id == "abc"
    assert ev.name == "test_tool"
    assert ev.args == {"x": 1}
    assert ev.callable() == 42


def test_tool_parked_event():
    ev = ToolParkedEvent(call_id="abc", elapsed=20.5)
    assert ev.call_id == "abc"
    assert ev.elapsed == 20.5


def test_tool_result_event_fast():
    ev = ToolResultEvent(call_id="abc", result="done", elapsed=2.0, kind="fast")
    assert ev.call_id == "abc"
    assert ev.result == "done"
    assert ev.kind == "fast"
    assert ev.error is None


def test_tool_result_event_error():
    ev = ToolResultEvent(call_id="abc", result=None, elapsed=5.0, kind="fast", error="timeout")
    assert ev.error == "timeout"
    assert ev.result is None
