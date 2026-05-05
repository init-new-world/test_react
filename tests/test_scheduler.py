import asyncio
import time
import pytest
from src.bus import AgentBus
from src.events import ToolCallEvent, ToolResultEvent, ToolParkedEvent
from src.scheduler import Scheduler


def fast_tool(x: int) -> str:
    return f"fast:{x}"


def slow_tool(x: int) -> str:
    time.sleep(3)  # 3s is "slow" when timeout is 1s
    return f"slow:{x}"


@pytest.mark.asyncio
async def test_fast_tool_completes_before_timeout():
    bus = AgentBus()
    results = []

    @bus.on(ToolResultEvent)
    async def on_result(event):
        results.append(event)

    scheduler = Scheduler(bus, timeout=5.0)
    await scheduler.handle_tool_call(
        ToolCallEvent(call_id="c1", name="fast_tool", args={"x": 1}, callable=fast_tool)
    )
    await asyncio.sleep(0.1)

    assert len(results) == 1
    assert results[0].call_id == "c1"
    assert results[0].kind == "fast"
    assert results[0].result == "fast:1"


@pytest.mark.asyncio
async def test_slow_tool_parks_then_completes():
    bus = AgentBus()
    parked = []
    results = []

    @bus.on(ToolParkedEvent)
    async def on_parked(event):
        parked.append(event)

    @bus.on(ToolResultEvent)
    async def on_result(event):
        results.append(event)

    scheduler = Scheduler(bus, timeout=0.1)
    # Run handle_tool_call in background so we can observe intermediate parked state
    asyncio.create_task(scheduler.handle_tool_call(
        ToolCallEvent(call_id="c2", name="slow_tool", args={"x": 2}, callable=slow_tool)
    ))

    # Wait for parked event
    await asyncio.sleep(1.5)
    assert len(parked) == 1
    assert parked[0].call_id == "c2"
    assert len(results) == 0  # still running

    # Wait for final result
    await asyncio.sleep(2.5)
    assert len(results) == 1
    assert results[0].call_id == "c2"
    assert results[0].kind == "slow"
    assert results[0].result == "slow:2"


@pytest.mark.asyncio
async def test_tool_error_is_captured():
    bus = AgentBus()
    results = []

    def bad_tool():
        raise ValueError("boom")

    @bus.on(ToolResultEvent)
    async def on_result(event):
        results.append(event)

    scheduler = Scheduler(bus, timeout=5.0)
    await scheduler.handle_tool_call(
        ToolCallEvent(call_id="c3", name="bad_tool", args={}, callable=bad_tool)
    )
    await asyncio.sleep(0.1)

    assert len(results) == 1
    assert results[0].call_id == "c3"
    assert results[0].error == "boom"
