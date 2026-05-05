# Async ReAct Agent Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an event-driven Python ReAct agent with dynamic fast/slow task switching using DeepSeek API.

**Architecture:** 7 modules communicating through a central AgentBus. The Scheduler wraps tool calls and parks slow ones (>20s). ContextMgr maintains a forked conversation tree. AgentCore runs a non-blocking ReAct loop driven by events.

**Tech Stack:** Python 3.11+, httpx (async HTTP), stdlib asyncio/dataclasses/concurrent.futures

**Spec:** `docs/superpowers/specs/2026-05-06-async-react-agent-design.md`

---

### Task 1: Project Setup

**Files:**
- Create: `test_react/pyproject.toml`
- Create: `test_react/src/__init__.py`

- [ ] **Step 1: Create pyproject.toml**

```toml
[project]
name = "async-react-agent"
version = "0.1.0"
description = "Event-driven ReAct agent with dynamic fast/slow task switching"
requires-python = ">=3.11"
dependencies = ["httpx>=0.27.0"]

[project.optional-dependencies]
dev = ["pytest>=8.0", "pytest-asyncio>=0.24"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
```

- [ ] **Step 2: Create src/__init__.py**

```python
"""Async ReAct Agent - Event-driven agent with dynamic task switching."""
```

- [ ] **Step 3: Install dependencies**

Run: `cd test_react && pip install -e ".[dev]" 2>&1 | tail -5`
Expected: "Successfully installed..."

- [ ] **Step 4: Commit**

```bash
cd test_react && git init && git add pyproject.toml src/__init__.py && git commit -m "chore: initialize project"
```

---

### Task 2: Event Definitions

**Files:**
- Create: `test_react/src/events.py`
- Create: `test_react/tests/test_events.py`

- [ ] **Step 1: Write tests for events**

Create `test_react/tests/test_events.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd test_react && python -m pytest tests/test_events.py -v`
Expected: FAIL with "ModuleNotFoundError: No module named 'src.events'"

- [ ] **Step 3: Implement events.py**

Create `test_react/src/events.py`:

```python
from dataclasses import dataclass, field
from typing import Any, Callable
import time


@dataclass
class UserMessageEvent:
    content: str = ""
    timestamp: float = field(default_factory=time.time)


@dataclass
class AgentMessageEvent:
    content: str = ""
    timestamp: float = field(default_factory=time.time)


@dataclass
class ToolCallEvent:
    call_id: str = ""
    name: str = ""
    args: dict = field(default_factory=dict)
    callable: Callable | None = None
    timestamp: float = field(default_factory=time.time)


@dataclass
class ToolParkedEvent:
    call_id: str = ""
    elapsed: float = 0.0
    timestamp: float = field(default_factory=time.time)


@dataclass
class ToolResultEvent:
    call_id: str = ""
    result: Any = None
    elapsed: float = 0.0
    kind: str = "fast"  # "fast" | "slow"
    error: str | None = None
    timestamp: float = field(default_factory=time.time)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd test_react && python -m pytest tests/test_events.py -v`
Expected: 6 PASS

- [ ] **Step 5: Commit**

```bash
cd test_react && git add src/events.py tests/test_events.py && git commit -m "feat: add event type definitions"
```

---

### Task 3: AgentBus (Event Pub/Sub)

**Files:**
- Create: `test_react/src/bus.py`
- Create: `test_react/tests/test_bus.py`

- [ ] **Step 1: Write tests for AgentBus**

Create `test_react/tests/test_bus.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd test_react && python -m pytest tests/test_bus.py -v`
Expected: FAIL with "ModuleNotFoundError"

- [ ] **Step 3: Implement bus.py**

Create `test_react/src/bus.py`:

```python
import asyncio
from typing import Callable, Awaitable

Callback = Callable[..., Awaitable[None]]


class AgentBus:
    def __init__(self):
        self._subscribers: dict[type, list[Callback]] = {}

    def subscribe(self, event_type: type, callback: Callback):
        if event_type not in self._subscribers:
            self._subscribers[event_type] = []
        self._subscribers[event_type].append(callback)

    def on(self, event_type: type):
        def decorator(callback: Callback):
            self.subscribe(event_type, callback)
            return callback
        return decorator

    async def emit(self, event):
        event_type = type(event)
        for cb in self._subscribers.get(event_type, []):
            asyncio.create_task(cb(event))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd test_react && python -m pytest tests/test_bus.py -v`
Expected: 4 PASS

- [ ] **Step 5: Commit**

```bash
cd test_react && git add src/bus.py tests/test_bus.py && git commit -m "feat: add AgentBus event pub/sub"
```

---

### Task 4: LLMClient (DeepSeek API)

**Files:**
- Create: `test_react/src/llm.py`

The LLMClient wraps the DeepSeek Anthropic-compatible API. No unit test since it requires network — tested manually via demo.

- [ ] **Step 1: Implement llm.py**

Create `test_react/src/llm.py`:

```python
from dataclasses import dataclass, field
from typing import Any
import asyncio
import httpx


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict


@dataclass
class LLMResponse:
    text: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)

    @property
    def is_text(self) -> bool:
        return self.text is not None and not self.tool_calls

    @property
    def is_tool_call(self) -> bool:
        return len(self.tool_calls) > 0


class LLMClient:
    def __init__(self, base_url: str, api_key: str, model: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(120.0))
        return self._client

    async def chat(self, messages: list[dict], tools: list[dict]) -> LLMResponse:
        client = await self._get_client()
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        body = {
            "model": self.model,
            "max_tokens": 4096,
            "messages": messages,
            "tools": tools,
        }
        last_error = None
        for attempt in range(2):
            try:
                resp = await client.post(
                    f"{self.base_url}/v1/messages",
                    headers=headers,
                    json=body,
                )
                resp.raise_for_status()
                return self._parse_response(resp.json())
            except httpx.HTTPStatusError as e:
                last_error = e
                if attempt < 1:
                    await asyncio.sleep(2 ** attempt)  # exponential backoff
            except httpx.RequestError as e:
                last_error = e
                if attempt < 1:
                    await asyncio.sleep(1)
        raise last_error

    def _parse_response(self, data: dict) -> LLMResponse:
        content = data.get("content", [])
        text = None
        tool_calls = []
        for block in content:
            if block["type"] == "text":
                text = block["text"]
            elif block["type"] == "tool_use":
                tool_calls.append(ToolCall(
                    id=block["id"],
                    name=block["name"],
                    input=block["input"],
                ))
        return LLMResponse(text=text, tool_calls=tool_calls)

    async def close(self):
        if self._client:
            await self._client.aclose()
            self._client = None
```

- [ ] **Step 2: Commit**

```bash
cd test_react && git add src/llm.py && git commit -m "feat: add LLMClient for DeepSeek API"
```

---

### Task 5: Context Manager

**Files:**
- Create: `test_react/src/context.py`
- Create: `test_react/tests/test_context.py`

- [ ] **Step 1: Write tests for ContextMgr**

Create `test_react/tests/test_context.py`:

```python
from src.context import ContextMgr, ContextNode


def test_create_root():
    mgr = ContextMgr(system_prompt="You are helpful.")
    msgs = mgr.get_active_messages()
    assert len(msgs) == 1
    assert msgs[0]["role"] == "system"
    assert msgs[0]["content"] == "You are helpful."


def test_create_root_no_system():
    mgr = ContextMgr()
    msgs = mgr.get_active_messages()
    assert msgs == []


def test_append_message():
    mgr = ContextMgr()
    mgr.append_message("user", "hello")
    msgs = mgr.get_active_messages()
    assert len(msgs) == 1
    assert msgs[0]["role"] == "user"
    assert msgs[0]["content"] == "hello"


def test_append_tool_result():
    mgr = ContextMgr()
    mgr.append_tool_result("toolu_001", "result text")
    msgs = mgr.get_active_messages()
    assert len(msgs) == 1
    assert msgs[0]["role"] == "user"
    assert msgs[0]["content"] == [{"type": "tool_result", "tool_use_id": "toolu_001", "content": "result text"}]


def test_append_assistant_tool_use():
    mgr = ContextMgr()
    mgr.append_assistant_tool_use([
        {"type": "tool_use", "id": "toolu_001", "name": "search", "input": {"q": "x"}},
    ])
    msgs = mgr.get_active_messages()
    assert len(msgs) == 1
    assert msgs[0]["role"] == "assistant"
    assert len(msgs[0]["content"]) == 1
    assert msgs[0]["content"][0]["id"] == "toolu_001"


def test_fork_creates_child():
    mgr = ContextMgr(system_prompt="sys")
    mgr.append_message("user", "hi")
    original_id = mgr._active_id
    original_len = len(mgr.get_active_messages())

    mgr.fork("call_1")

    # Active node changed
    assert mgr._active_id != original_id
    # New active has same messages as parent
    active_msgs = mgr.get_active_messages()
    assert len(active_msgs) == original_len
    # Parent is now parked
    assert mgr._nodes[original_id].status == "parked"


def test_fork_and_merge_result():
    mgr = ContextMgr(system_prompt="sys")
    mgr.append_message("user", "analyze")

    mgr.fork("call_slow")
    mgr.append_message("assistant", "working on other things while waiting")

    # Parked result comes back
    mgr.merge_result("call_slow", "slow result is here")

    msgs = mgr.get_active_messages()
    # Should contain: system, user, assistant, tool_result
    assert len(msgs) == 4
    assert msgs[-1]["role"] == "user"
    assert msgs[-1]["content"][0]["tool_use_id"] == "call_slow"
    assert msgs[-1]["content"][0]["content"] == "slow result is here"


def test_get_active_messages_returns_copy():
    mgr = ContextMgr()
    mgr.append_message("user", "hi")
    msgs1 = mgr.get_active_messages()
    msgs2 = mgr.get_active_messages()
    msgs1.append({"role": "user", "content": "extra"})
    assert len(msgs2) == 1  # copy not affected
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd test_react && python -m pytest tests/test_context.py -v`
Expected: FAIL

- [ ] **Step 3: Implement context.py**

Create `test_react/src/context.py`:

```python
from dataclasses import dataclass, field
import uuid


@dataclass
class ContextNode:
    id: str
    parent_id: str | None
    messages: list[dict]
    status: str  # "active" | "parked" | "done"


class ContextMgr:
    def __init__(self, system_prompt: str = ""):
        self._nodes: dict[str, ContextNode] = {}
        self._active_id: str | None = None
        self._fork_map: dict[str, str] = {}  # call_id -> parked node_id
        self.create_root(system_prompt)

    def create_root(self, system_prompt: str):
        messages = [{"role": "system", "content": system_prompt}] if system_prompt else []
        node = ContextNode(
            id=str(uuid.uuid4()),
            parent_id=None,
            messages=messages,
            status="active",
        )
        self._nodes[node.id] = node
        self._active_id = node.id

    def get_active_messages(self) -> list[dict]:
        return list(self._nodes[self._active_id].messages)

    def append_message(self, role: str, content: str):
        self._nodes[self._active_id].messages.append({
            "role": role,
            "content": content,
        })

    def append_assistant_tool_use(self, blocks: list[dict]):
        self._nodes[self._active_id].messages.append({
            "role": "assistant",
            "content": blocks,
        })

    def append_tool_result(self, call_id: str, result: str):
        self._nodes[self._active_id].messages.append({
            "role": "user",
            "content": [
                {"type": "tool_result", "tool_use_id": call_id, "content": result}
            ],
        })

    def fork(self, call_id: str):
        parent = self._nodes[self._active_id]
        parent.status = "parked"
        self._fork_map[call_id] = parent.id

        child = ContextNode(
            id=str(uuid.uuid4()),
            parent_id=parent.id,
            messages=list(parent.messages),
            status="active",
        )
        self._nodes[child.id] = child
        self._active_id = child.id

    def merge_result(self, call_id: str, result: str):
        self.append_tool_result(call_id, result)
        if call_id in self._fork_map:
            parked_id = self._fork_map.pop(call_id)
            self._nodes[parked_id].status = "done"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd test_react && python -m pytest tests/test_context.py -v`
Expected: 8 PASS

- [ ] **Step 5: Commit**

```bash
cd test_react && git add src/context.py tests/test_context.py && git commit -m "feat: add ContextMgr with fork/merge support"
```

---

### Task 6: Tool Definitions & Mock Implementations

**Files:**
- Create: `test_react/src/tools.py`

- [ ] **Step 1: Implement tools.py**

Create `test_react/src/tools.py`:

```python
import time
import asyncio
import ast
import operator

# Allowed operators for safe eval in calculate()
_ALLOWED_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
}


def _safe_eval(expr: str) -> float:
    """Safely evaluate a math expression."""
    tree = ast.parse(expr, mode="eval")

    def _eval(node):
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.BinOp):
            op = _ALLOWED_OPS[type(node.op)]
            return op(_eval(node.left), _eval(node.right))
        if isinstance(node, ast.UnaryOp):
            op = _ALLOWED_OPS[type(node.op)]
            return op(_eval(node.operand))
        if isinstance(node, ast.Constant):
            return node.value
        raise ValueError(f"Unsupported: {type(node).__name__}")

    return float(_eval(tree))


# --- Tool implementations ---

def think(thought: str) -> str:
    """Record a reasoning step."""
    return f"Thought recorded."


def calculate(expr: str) -> str:
    """Evaluate a math expression (takes 2-5s)."""
    time.sleep(3)
    try:
        result = _safe_eval(expr)
        return f"Result: {expr} = {result}"
    except Exception as e:
        return f"Error evaluating '{expr}': {e}"


def search_web(query: str) -> str:
    """Simulate a web search (takes 25-35s)."""
    time.sleep(30)
    return (
        f"Search results for '{query}':\n"
        f"  [1] Relevant article about {query} (2024)\n"
        f"  [2] Tutorial: understanding {query} in depth\n"
        f"  [3] Academic paper: a survey of {query} techniques"
    )


def generate_report(topic: str) -> str:
    """Simulate generating a detailed report (takes 20-40s)."""
    time.sleep(25)
    return (
        f"Report: Analysis of '{topic}'\n"
        f"================================\n"
        f"Executive Summary: This report analyzes {topic} across 5 dimensions.\n"
        f"Key Findings:\n"
        f"  1. {topic} has grown 34% year-over-year\n"
        f"  2. Market adoption is accelerating\n"
        f"  3. Three major trends identified\n"
        f"Recommendations: Invest in {topic} capabilities."
    )


def fetch_data(source: str) -> str:
    """Fetch data from a source (takes 3-8s)."""
    time.sleep(5)
    return f"Data from '{source}': {{'records': 1042, 'status': 'ok', 'updated': '2026-05-06'}}"


def finish() -> str:
    """Signal that the agent has completed its task."""
    return "Task completed."


# --- Tool registry ---

TOOL_DEFINITIONS = [
    {
        "name": "think",
        "description": "Record a reasoning step or thought. Use this to plan your next actions.",
        "input_schema": {
            "type": "object",
            "properties": {"thought": {"type": "string", "description": "Your reasoning or plan"}},
            "required": ["thought"],
        },
    },
    {
        "name": "calculate",
        "description": "Evaluate a mathematical expression safely (e.g., '2 + 3 * 4'). Returns the computed result.",
        "input_schema": {
            "type": "object",
            "properties": {"expr": {"type": "string", "description": "Math expression to evaluate"}},
            "required": ["expr"],
        },
    },
    {
        "name": "search_web",
        "description": "Search the web for information on a query. This is SLOW (25-35s) and may be parked.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Search query"}},
            "required": ["query"],
        },
    },
    {
        "name": "generate_report",
        "description": "Generate a detailed report on a topic. This is SLOW (20-40s) and may be parked.",
        "input_schema": {
            "type": "object",
            "properties": {"topic": {"type": "string", "description": "Topic for the report"}},
            "required": ["topic"],
        },
    },
    {
        "name": "fetch_data",
        "description": "Fetch data from a named source. Moderately fast (3-8s).",
        "input_schema": {
            "type": "object",
            "properties": {"source": {"type": "string", "description": "Name of the data source"}},
            "required": ["source"],
        },
    },
    {
        "name": "finish",
        "description": "Call this when you have completed the user's request. No further actions needed.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
]

TOOL_MAP: dict[str, callable] = {
    "think": think,
    "calculate": calculate,
    "search_web": search_web,
    "generate_report": generate_report,
    "fetch_data": fetch_data,
    "finish": finish,
}
```

- [ ] **Step 2: Quick smoke test of tools**

Run: `cd test_react && python -c "from src.tools import think, calculate, TOOL_DEFINITIONS, TOOL_MAP; print(think('test')); print(calculate('2+2')); print(len(TOOL_DEFINITIONS)); assert len(TOOL_MAP) == len(TOOL_DEFINITIONS); print('OK')"`
Expected: "Thought recorded.", "Result: 2+2 = 4", "6", "OK"

- [ ] **Step 3: Commit**

```bash
cd test_react && git add src/tools.py && git commit -m "feat: add tool definitions and mock implementations"
```

---

### Task 7: Scheduler (Timeout + Dispatch)

**Files:**
- Create: `test_react/src/scheduler.py`
- Create: `test_react/tests/test_scheduler.py`

- [ ] **Step 1: Write tests for Scheduler**

Create `test_react/tests/test_scheduler.py`:

```python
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

    scheduler = Scheduler(bus, timeout=1.0)
    await scheduler.handle_tool_call(
        ToolCallEvent(call_id="c2", name="slow_tool", args={"x": 2}, callable=slow_tool)
    )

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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd test_react && python -m pytest tests/test_scheduler.py -v`
Expected: FAIL

- [ ] **Step 3: Implement scheduler.py**

Create `test_react/src/scheduler.py`:

```python
import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from src.events import ToolCallEvent, ToolResultEvent, ToolParkedEvent


class Scheduler:
    def __init__(self, bus, timeout: float = 20.0, max_workers: int = 5):
        self.bus = bus
        self.timeout = timeout
        self._executor = ThreadPoolExecutor(max_workers=max_workers)
        bus.subscribe(ToolCallEvent, self.handle_tool_call)

    async def handle_tool_call(self, event: ToolCallEvent):
        loop = asyncio.get_event_loop()
        start = time.monotonic()
        callable_fn = event.callable

        if asyncio.iscoroutinefunction(callable_fn):
            task = asyncio.create_task(callable_fn(**event.args))
        else:
            task = asyncio.create_task(
                loop.run_in_executor(self._executor, lambda: callable_fn(**event.args))
            )

        try:
            result = await asyncio.wait_for(asyncio.shield(task), timeout=self.timeout)
            elapsed = time.monotonic() - start
            await self.bus.emit(ToolResultEvent(
                call_id=event.call_id,
                result=str(result),
                elapsed=elapsed,
                kind="fast",
            ))
        except asyncio.TimeoutError:
            elapsed = time.monotonic() - start
            await self.bus.emit(ToolParkedEvent(
                call_id=event.call_id,
                elapsed=elapsed,
            ))
            try:
                result = await task
                total_elapsed = time.monotonic() - start
                await self.bus.emit(ToolResultEvent(
                    call_id=event.call_id,
                    result=str(result),
                    elapsed=total_elapsed,
                    kind="slow",
                ))
            except Exception as e:
                total_elapsed = time.monotonic() - start
                await self.bus.emit(ToolResultEvent(
                    call_id=event.call_id,
                    result=None,
                    elapsed=total_elapsed,
                    kind="slow",
                    error=str(e),
                ))
        except Exception as e:
            elapsed = time.monotonic() - start
            await self.bus.emit(ToolResultEvent(
                call_id=event.call_id,
                result=None,
                elapsed=elapsed,
                kind="fast",
                error=str(e),
            ))

    def shutdown(self):
        self._executor.shutdown(wait=False)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd test_react && python -m pytest tests/test_scheduler.py -v`
Expected: 3 PASS

- [ ] **Step 5: Commit**

```bash
cd test_react && git add src/scheduler.py tests/test_scheduler.py && git commit -m "feat: add Scheduler with timeout-based task parking"
```

---

### Task 8: AgentCore (ReAct Loop)

**Files:**
- Create: `test_react/src/agent.py`
- Create: `test_react/tests/test_agent.py`

- [ ] **Step 1: Write tests for AgentCore**

Create `test_react/tests/test_agent.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd test_react && python -m pytest tests/test_agent.py -v`
Expected: FAIL

- [ ] **Step 3: Implement agent.py**

Create `test_react/src/agent.py`:

```python
import asyncio
from src.events import (
    UserMessageEvent,
    AgentMessageEvent,
    ToolCallEvent,
    ToolResultEvent,
    ToolParkedEvent,
)
from src.tools import TOOL_DEFINITIONS, TOOL_MAP


class AgentCore:
    def __init__(self, bus, llm, context_mgr):
        self.bus = bus
        self.llm = llm
        self.ctx = context_mgr
        self._wakeup = asyncio.Event()
        self._running = False

        bus.subscribe(UserMessageEvent, self._on_user_message)
        bus.subscribe(ToolResultEvent, self._on_tool_result)
        bus.subscribe(ToolParkedEvent, self._on_tool_parked)

    async def _on_user_message(self, event: UserMessageEvent):
        self.ctx.append_message("user", event.content)
        self._wakeup.set()
        if not self._running:
            self._running = True
            asyncio.create_task(self._react_loop())

    async def _on_tool_result(self, event: ToolResultEvent):
        if event.error:
            self.ctx.append_tool_result(event.call_id, f"Error: {event.error}")
        else:
            self.ctx.append_tool_result(event.call_id, event.result)
        self._wakeup.set()

    async def _on_tool_parked(self, event: ToolParkedEvent):
        self.ctx.fork(event.call_id)
        note = (
            f"[System: background task '{event.call_id}' is still running "
            f"({event.elapsed:.0f}s elapsed). It will complete later. "
            f"You can continue with other work in the meantime.]"
        )
        self.ctx.append_message("user", note)
        self._wakeup.set()

    async def _react_loop(self):
        while self._running:
            await self._wakeup.wait()
            self._wakeup.clear()

            messages = self.ctx.get_active_messages()
            response = await self.llm.chat(messages, TOOL_DEFINITIONS)

            if response.is_text:
                self.ctx.append_message("assistant", response.text)
                await self.bus.emit(AgentMessageEvent(content=response.text))

            elif response.is_tool_call:
                blocks = []
                for tc in response.tool_calls:
                    blocks.append({
                        "type": "tool_use",
                        "id": tc.id,
                        "name": tc.name,
                        "input": tc.input,
                    })
                self.ctx.append_assistant_tool_use(blocks)

                for tc in response.tool_calls:
                    tool_fn = TOOL_MAP.get(tc.name)
                    if tool_fn:
                        await self.bus.emit(ToolCallEvent(
                            call_id=tc.id,
                            name=tc.name,
                            args=tc.input,
                            callable=tool_fn,
                        ))

    async def shutdown(self):
        self._running = False
        self._wakeup.set()
        await self.llm.close()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd test_react && python -m pytest tests/test_agent.py -v`
Expected: 3 PASS

- [ ] **Step 5: Commit**

```bash
cd test_react && git add src/agent.py tests/test_agent.py && git commit -m "feat: add AgentCore with event-driven ReAct loop"
```

---

### Task 9: CLI Demo Entry Point

**Files:**
- Create: `test_react/demo.py`

- [ ] **Step 1: Implement demo.py**

Create `test_react/demo.py`:

```python
"""Demo CLI for the Async ReAct Agent."""
import asyncio
import os
import sys
from src.bus import AgentBus
from src.events import UserMessageEvent, AgentMessageEvent
from src.llm import LLMClient
from src.context import ContextMgr
from src.scheduler import Scheduler
from src.agent import AgentCore

SYSTEM_PROMPT = """You are a helpful ReAct agent. You have access to tools.

IMPORTANT: Some tools (search_web, generate_report) are SLOW and may be "parked" -
they will continue running in the background. When a tool is parked, you will
receive a notification and can continue working on other things. Results from
parked tasks will be delivered to you when they complete.

Workflow:
1. Use think() to plan your approach
2. Use tools to gather information and compute results
3. If you need multiple pieces of information, you can start slow tasks
   and continue working while they run
4. When you have everything you need, summarize findings and call finish()

Be proactive - start slow tasks early so they can run while you do other work."""


def _get_config():
    return {
        "base_url": os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/anthropic"),
        "api_key": os.environ["DEEPSEEK_API_KEY"],
        "model": os.environ.get("DEEPSEEK_MODEL", "deepseek-v4-pro[1m]"),
    }


async def read_stdin() -> str:
    """Async read from stdin."""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, sys.stdin.readline)


async def main():
    config = _get_config()

    bus = AgentBus()
    llm = LLMClient(config["base_url"], config["api_key"], config["model"])
    ctx = ContextMgr(system_prompt=SYSTEM_PROMPT)
    scheduler = Scheduler(bus)
    agent = AgentCore(bus, llm, ctx)

    print("=" * 60)
    print("Async ReAct Agent - Demo")
    print("=" * 60)
    print("Type your request and press Enter.")
    print("The agent can handle slow tasks in the background.")
    print("Type /exit to quit, /help for info.")
    print()

    while True:
        try:
            line = await read_stdin()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        line = line.strip()
        if not line:
            continue

        if line == "/exit":
            print("Goodbye!")
            break
        if line == "/help":
            print("Commands: /exit (quit), /help (this message)")
            print("Just type a request to start the agent.")
            print("Example: 'Analyze market trends and calculate ROI for 3 scenarios'")
            continue

        print()  # spacing
        await bus.emit(UserMessageEvent(content=line))

        # Give the agent time to respond
        await asyncio.sleep(0.5)

    await agent.shutdown()
    scheduler.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 2: Commit**

```bash
cd test_react && git add demo.py && git commit -m "feat: add CLI demo entry point"
```

---

### Task 10: Run Full Demo

- [ ] **Step 1: Verify all tests pass**

Run: `cd test_react && python -m pytest tests/ -v`
Expected: All tests pass (17+ tests)

- [ ] **Step 2: Interactive smoke test**

Run: `cd test_react && python demo.py`

Type a request that will trigger both fast and slow tools, such as:

```
Search the web for Python async patterns, calculate 150 * 0.35, and generate a report on event-driven architecture. Then summarize everything.
```

Expected behavior:
- Agent should call search_web (slow → parked) and generate_report (slow → parked)
- Agent should call calculate (fast → result inline)
- Agent should announce tasks are parked and continue working
- When slow tasks complete, agent should incorporate results
- Agent should call finish() when done

- [ ] **Step 3: Commit any final changes**

```bash
cd test_react && git status
```
