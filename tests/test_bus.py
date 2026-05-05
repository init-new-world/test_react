import asyncio
import pytest
from src.events import AgentMessageEvent, UserMessageEvent
from src.bus import AgentBus


@pytest.mark.asyncio
async def test_subscribe_and_emit():
    bus = AgentBus()
    received = []

    async def handler(event):
        received.append(event.content)

    bus.subscribe(AgentMessageEvent, handler)
    await bus.emit(AgentMessageEvent(content="hello"))
    await asyncio.sleep(0.01)  # let the task run
    assert received == ["hello"]


@pytest.mark.asyncio
async def test_multiple_subscribers():
    bus = AgentBus()
    results = []

    async def handler1(event):
        results.append(("h1", event.content))

    async def handler2(event):
        results.append(("h2", event.content))

    bus.subscribe(AgentMessageEvent, handler1)
    bus.subscribe(AgentMessageEvent, handler2)
    await bus.emit(AgentMessageEvent(content="x"))
    await asyncio.sleep(0.01)
    assert len(results) == 2
    assert ("h1", "x") in results
    assert ("h2", "x") in results


@pytest.mark.asyncio
async def test_type_isolation():
    bus = AgentBus()
    received = []

    async def handler(event):
        received.append(event.content)

    bus.subscribe(UserMessageEvent, handler)
    await bus.emit(AgentMessageEvent(content="should not arrive"))
    await asyncio.sleep(0.01)
    assert received == []


@pytest.mark.asyncio
async def test_on_decorator():
    bus = AgentBus()
    received = []

    @bus.on(AgentMessageEvent)
    async def handle(event):
        received.append(event.content)

    await bus.emit(AgentMessageEvent(content="decorated"))
    await asyncio.sleep(0.01)
    assert received == ["decorated"]
