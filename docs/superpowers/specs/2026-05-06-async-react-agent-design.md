# Async ReAct Agent with Dynamic Fast/Slow Task Switching

## Overview

A Python ReAct (Reasoning + Acting) agent that supports cooperative multitasking via event-driven architecture. When a tool call exceeds 20 seconds, the agent parks it as a background task, continues reasoning on other work, and receives the result asynchronously when it completes. This improves LLM agent concurrency by eliminating idle waiting.

- **Model**: DeepSeek v4 (Anthropic-compatible endpoint at `https://api.deepseek.com/anthropic`)
- **Interface**: CLI chat loop
- **Concurrency model**: Single agent with multiple in-flight tool calls, event-driven architecture via a central `AgentBus`

## Architecture

The system has 5 core units communicating through a central `AgentBus`:

| Unit | Responsibility | Depends On |
|------|---------------|------------|
| **AgentBus** | Typed event routing. Publishers emit events by type; subscribers register callbacks by type. Async, decoupled. | Nothing |
| **AgentCore** | The ReAct loop. Receives user messages, calls LLM with tool definitions, emits `tool.call` events, waits for results. | Bus, LLMClient |
| **Scheduler** | Wraps every tool call. Starts a 20s wall-clock timer. If execution exceeds threshold, emits `tool.parked`; when done, emits `tool.result`. Uses `ThreadPoolExecutor` for sync callables. | Bus |
| **ContextMgr** | Manages a tree of conversation contexts. Creates forks on `tool.parked`, appends results on `tool.result`, handles result injection into active context. | Bus |
| **LLMClient** | Thin wrapper around the DeepSeek Anthropic-compatible API. Sends messages with tool definitions, parses responses. | httpx |
| **CLI** | Thin `asyncio` loop reading stdin, publishing `user.message` events, and printing `agent.message` events. | Bus |

### Event Types

| Event | Publisher | Subscribers | Payload |
|-------|-----------|-------------|---------|
| `user.message` | CLI | AgentCore | `{content, timestamp}` |
| `agent.think` | AgentCore | CLI | `{reasoning}` |
| `tool.call` | AgentCore | Scheduler | `{name, args, call_id, callable}` |
| `tool.parked` | Scheduler | AgentCore, ContextMgr | `{call_id, elapsed}` |
| `tool.result` | Scheduler | AgentCore, ContextMgr | `{call_id, result, elapsed, kind: fast/slow}` |
| `agent.message` | AgentCore | CLI | `{content}` |

## Context Model (Fork & Merge)

Contexts are managed as a tree of `ContextNode` objects:

```python
@dataclass
class ContextNode:
    id: str
    parent_id: str | None
    messages: list[dict]
    status: "active" | "parked" | "done"
```

- `active`: this node is the one the agent is currently reasoning in
- `parked`: this node is a fork awaiting a background tool result
- `done`: the parked tool completed and its result was merged — node is terminal

**Fork**: When a tool is parked, the ContextMgr creates a child node copying the parent's message history. The child is marked `active`, the parent is no longer active. In multi-park scenarios, each new park creates a fork from whichever node is currently `active` — so forks stack linearly, not as branching siblings. The agent always has exactly one `active` node at any time.

**Merge**: When a parked tool completes, the ContextMgr injects the result into the currently active context node via a synthetic `tool.result` message, and marks the corresponding parked node as `done`. The agent sees the result in its next thinking step.

**Key invariant**: Results are always appended to the active context, ensuring the agent never loses information from completed background tasks.

## Scheduler

The Scheduler receives `tool.call` events and manages execution lifecycle:

1. Submit the callable to a `ThreadPoolExecutor`
2. Wait with a 20s timeout via `asyncio.wait_for`
3. If the callable completes before timeout → emit `tool.result` with `kind="fast"`
4. If timeout fires first → emit `tool.parked`, then `await` the future indefinitely, emit `tool.result` with `kind="slow"` when done

Configuration:
- `timeout`: 20s (threshold to park)
- `max_workers`: 5 (max concurrent background tasks)

## AgentCore ReAct Loop

Modified ReAct loop with concurrent task awareness:

```
IDLE → (user.message) → THINKING → LLM responds →
  text → SPEAKING → IDLE
  tool_call → WAITING_TOOL →
    tool.result (fast) → append to context → THINKING
    tool.parked (slow) → mark pending → continue to IDLE/THINKING
```

When a parked tool result arrives mid-thinking, the ContextMgr injects it into the active context via a `tool.result` message. The agent sees it on its next LLM call.

## Demo Scenario

Synthetic demo with mock tools of varying durations:

| Tool | Duration | Type |
|------|----------|------|
| `think(thought)` | instant | records reasoning |
| `calculate(expr)` | 2-5s | eval expression |
| `search_web(query)` | 25-35s | slow |
| `generate_report(topic)` | 20-40s | slow |
| `fetch_data(source)` | 3-8s | medium |
| `finish()` | instant | signal completion |

Demo flow: user gives a complex request → agent fires slow tool → tool parks → agent does other work → slow tool completes → result merged → agent continues.

## Project Structure

```
test_react/
├── src/
│   ├── __init__.py
│   ├── bus.py            # AgentBus event pub/sub
│   ├── events.py         # Event type definitions (dataclasses)
│   ├── llm.py            # LLMClient - DeepSeek API wrapper (httpx)
│   ├── context.py        # ContextMgr - fork/merge context tree
│   ├── scheduler.py      # Scheduler - timeout + dispatch
│   ├── agent.py          # AgentCore - ReAct loop
│   └── tools.py          # Tool definitions + mock implementations
├── demo.py               # CLI entry point
└── pyproject.toml        # deps: httpx
```

## Error Handling

- **Tool exceptions**: Caught by Scheduler, emitted as `tool.result` with an `error` field
- **LLM API errors**: Retried once with exponential backoff; surfaced to CLI on second failure
- **Context merge race**: If a parked result arrives while the agent is in the middle of a `THINKING` step, it is queued and injected before the next LLM call

## Testing Strategy

- **Unit tests**: Each component tested in isolation with a mock AgentBus
- **Integration test**: Full loop with mock LLM (deterministic responses) to verify park/merge flow
- **Manual demo**: Run `demo.py` and interact with real DeepSeek API
