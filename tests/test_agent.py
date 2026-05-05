import asyncio
import pytest
from src.bus import AgentBus
from src.events import UserMessageEvent, AgentMessageEvent, ToolCallEvent
from src.context import ContextMgr
from src.agent import AgentCore


class FakeLLM:
    """Deterministic mock LLM for testing AgentCore."""
    def __init__(self, responses: list):
        self.responses = responses
        self.calls: list[list[dict]] = []

    async def chat(self, messages, tools):
        from src.llm import LLMResponse
        self.calls.append(messages)
        resp = self.responses.pop(0)
        if isinstance(resp, str):
            return LLMResponse(text=resp, tool_calls=[])
        return LLMResponse(text=None, tool_calls=resp)

    async def close(self):
        pass


def make_tool_call(id_: str, name: str, input_: dict):
    from src.llm import ToolCall
    return ToolCall(id=id_, name=name, input=input_)


@pytest.mark.asyncio
async def test_agent_text_response():
    bus = AgentBus()
    ctx = ContextMgr(system_prompt="You are helpful.")
    llm = FakeLLM(["Hello! How can I help?"])
    results = []

    @bus.on(AgentMessageEvent)
    async def on_msg(event):
        results.append(event.content)

    agent = AgentCore(bus, llm, ctx)
    await bus.emit(UserMessageEvent(content="hi"))
    await asyncio.sleep(0.1)

    assert len(results) == 1
    assert results[0] == "Hello! How can I help?"


@pytest.mark.asyncio
async def test_agent_dispatches_tool_call():
    bus = AgentBus()
    ctx = ContextMgr()
    tool_calls = [make_tool_call("tc1", "think", {"thought": "let me plan"})]
    llm = FakeLLM([tool_calls])
    tool_events = []

    @bus.on(ToolCallEvent)
    async def on_tool(event):
        tool_events.append(event)

    agent = AgentCore(bus, llm, ctx)
    await bus.emit(UserMessageEvent(content="think about this"))
    await asyncio.sleep(0.1)

    assert len(tool_events) == 1
    assert tool_events[0].call_id == "tc1"
    assert tool_events[0].name == "think"

    # Check that the tool_use was appended to context
    msgs = ctx.get_active_messages()
    # Should have: user message, assistant tool_use message
    assert len(msgs) == 2
    assert msgs[-1]["role"] == "assistant"


@pytest.mark.asyncio
async def test_agent_multiple_tool_calls():
    bus = AgentBus()
    ctx = ContextMgr()
    tool_calls = [
        make_tool_call("t1", "think", {"thought": "plan"}),
        make_tool_call("t2", "calculate", {"expr": "2+2"}),
    ]
    llm = FakeLLM([tool_calls])
    tool_events = []

    @bus.on(ToolCallEvent)
    async def on_tool(event):
        tool_events.append(event)

    agent = AgentCore(bus, llm, ctx)
    await bus.emit(UserMessageEvent(content="calculate 2+2"))
    await asyncio.sleep(0.1)

    assert len(tool_events) == 2
    assert {e.name for e in tool_events} == {"think", "calculate"}
