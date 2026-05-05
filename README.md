# Async ReAct Agent

An event-driven Python agent that thinks and acts like a smart assistant, with a clever trick: it never sits idle waiting for slow tasks.

## What Problem Does This Solve?

Imagine you ask an AI assistant: "Search the web for Python best practices, calculate 150 × 0.35, and generate a report on async architecture. Then summarize everything."

A traditional agent would do this:

```
Search the web......... (30 seconds of silence)
Got search results!
Now calculating......... (5 seconds)
Done! Writing report... (25 seconds)
Here's your summary!
```

Our agent does this:

```
Search the web......... ─┐ (30s, running in background)
While that runs:         │
  Calculate 150×0.35... ─┤ (3s, done!)
  Start report draft... ─┤ (while search is still running)
  Search results arrive! ─┘
Now incorporate results!
Here's your summary!
```

**The key idea:** When the agent starts a task that will take more than 20 seconds, it "parks" that task in the background and immediately starts working on other things. When the slow task finishes, its result is handed back to the agent, which picks up right where it left off. Like a good chef who starts the soup simmering, then chops vegetables while it cooks, instead of staring at the pot.

## How It Works: A Kitchen Analogy

Think of the system like a restaurant kitchen:

| Component | Kitchen Analogy | What It Does |
|-----------|----------------|--------------|
| **AgentCore** | The Head Chef | Decides what to cook, in what order. Reads the order (user request), plans the steps, delegates to sous-chefs. |
| **AgentBus** | The Ticket Rail | Orders and notifications slide along it. Anyone can post a ticket, anyone can grab one meant for them. |
| **Scheduler** | The Kitchen Timer | Watches every task. If it takes less than 20 seconds, it comes back immediately. If longer, the timer goes "ding" to say "this one's still cooking." |
| **ContextMgr** | The Recipe Clipboard | Keeps track of ALL conversation history. When a slow task starts, it photocopies the clipboard so the chef can keep working on the copy. When the slow task finishes, the result is stapled back onto the active clipboard. |
| **LLMClient** | The Phone to the Supplier | Calls the DeepSeek API to get the AI model's thoughts and decisions. |
| **CLI Demo** | The Waiter | Takes your order (typed input), delivers the chef's responses (printed output). |

## The Conversation Clipboard (Context Fork & Merge)

This is the most important design decision. Here's how it works step by step:

```
Step 1: User asks "search Python patterns, calculate 150×0.35, generate report"

    ┌──────────────────────────┐
    │ CLIPBOARD                │
    │ System: You are an agent │
    │ User: search Python patterns...  │
    └──────────────────────────┘
              │
              ▼
Step 2: Agent calls search_web("Python async patterns") — SLOW (30s)
              │
              ▼
    ┌──────────────────────────┐
    │ CLIPBOARD (parked)       │
    │ System: You are an agent │
    │ User: search Python patterns...  │
    │ Assistant: [search_web]  │  ← original, now frozen
    └──────────────────────────┘
              │
              │ fork! (photocopy)
              ▼
    ┌──────────────────────────┐
    │ CLIPBOARD (active)       │
    │ System: You are an agent │
    │ User: search Python patterns...  │
    │ Assistant: [search_web]  │  ← identical copy
    │ System: search_web is    │  ← new note added
    │   still running (20s+)   │
    └──────────────────────────┘
              │
              ▼
Step 3: Agent continues on the ACTIVE clipboard
    — calculates 150×0.35 (fast, result appears here)
    — starts drafting the report
    — works on whatever else makes sense
              │
              ▼
Step 4: search_web completes! Result is MERGED into active clipboard

    ┌──────────────────────────┐
    │ CLIPBOARD (active)       │
    │ ...all previous messages │
    │ Assistant: [search_web]  │
    │ Result: [search results] │  ← result injected here
    │ Assistant: calculated    │
    │ Result: 150×0.35 = 52.5  │
    └──────────────────────────┘
              │
              ▼
Step 5: Agent sees the search results on the next thinking cycle,
       incorporates them into the final answer.
```

## Architecture: How the Pieces Talk to Each Other

```
                    ┌──────────┐
   You type ──────→ │   CLI    │
   Response ←────── │  Demo    │
                    └─────┬────┘
                          │ UserMessageEvent
                          ▼
┌─────────────────────────────────────────────────────┐
│                    AgentBus                         │
│         (typed event pub/sub router)                │
│                                                     │
│  Events flowing through:                            │
│    user.message    — "the human said something"     │
│    agent.message   — "the agent wants to reply"     │
│    tool.call       — "run this function"            │
│    tool.parked     — "this function is slow"         │
│    tool.result     — "this function finished"       │
└──────┬───────────────┬──────────────┬───────────────┘
       │               │              │
       ▼               ▼              ▼
┌──────────────┐ ┌──────────┐ ┌──────────────┐
│  AgentCore   │ │Scheduler │ │  ContextMgr  │
│  (ReAct loop)│ │(dispatch)│ │ (fork/merge) │
│              │ │          │ │              │
│ "Think →     │ │ Fast?    │ │ Tree of      │
│  Act →       │ │  → done  │ │ conversation │
│  Observe →   │ │ Slow?    │ │ clipboards   │
│  Repeat"     │ │  → park  │ │              │
└──────┬───────┘ └──────────┘ └──────────────┘
       │
       ▼
┌──────────────┐
│  LLMClient   │──── HTTP ────→ DeepSeek API
│              │   (Anthropic
└──────────────┘    compatible endpoint)
```

### The ReAct Loop (Think → Act → Observe)

The agent's brain follows a simple cycle:

```
     ┌──────────┐
     │   IDLE   │ ← waiting for you to say something
     └────┬─────┘
          │ you type a message
          ▼
     ┌──────────┐
     │ THINKING │ ← calls the AI model
     └────┬─────┘
          │ AI responds...
          │
    ┌─────┼─────┐
    ▼     ▼     ▼
  text  tool  finish
    │     │      │
    │     │      └──→ agent stops (task complete)
    │     │
    │     ├── fast tool (≤20s) → result comes back → THINKING
    │     │
    │     └── slow tool (>20s) → PARKED → IDLE (work on other things)
    │                                    → result arrives later → THINKING
    │
    └──→ print response → IDLE (wait for next input or parked result)
```

### The Scheduler: The 20-Second Rule

```
tool.call arrives
       │
       ▼
┌─────────────────┐
│  Start running  │
│  Start 20s timer│
└────────┬────────┘
         │
    ┌────┼────┐
    ▼         ▼
finishes    timer
before      fires
20s         first
    │         │
    ▼         ▼
tool.result tool.parked
(kind=fast)   │
              │ tool still running...
              ▼
           tool.result
           (kind=slow)
```

The trick: `asyncio.shield()` prevents canceling the slow task when the timer goes off. The task keeps running; we just stop waiting for it and get notified later.

## Project Structure

```
test_react/
│
├── src/                      # The library
│   ├── events.py             #   5 event types (dataclasses)
│   ├── bus.py                #   AgentBus (pub/sub router)
│   ├── llm.py                #   DeepSeek API client
│   ├── context.py            #   Context tree (fork/merge)
│   ├── scheduler.py          #   Timeout-based task dispatch
│   ├── agent.py              #   ReAct loop brain
│   └── tools.py              #   6 mock tools + registry
│
├── tests/                    # Unit tests (24 tests)
│   ├── test_events.py
│   ├── test_bus.py
│   ├── test_context.py
│   ├── test_scheduler.py
│   └── test_agent.py
│
├── demo.py                   # CLI entry point
├── pyproject.toml            # Dependencies: httpx, pytest
│
└── docs/superpowers/
    ├── specs/                 # Design spec
    │   └── 2026-05-06-async-react-agent-design.md
    └── plans/                 # Implementation plan
        └── 2026-05-06-async-react-agent.md
```

## Running the Demo

### Prerequisites

- Python 3.11 or newer
- A DeepSeek API key

### Setup

```bash
# 1. Install
cd test_react
pip install -e ".[dev]"

# 2. Set your API key
export DEEPSEEK_API_KEY="sk-your-key-here"

# 3. Run the demo
python3 demo.py
```

### Interacting

```
============================================================
Async ReAct Agent - Demo
============================================================
Type your request and press Enter.
The agent can handle slow tasks in the background.
Type /exit to quit, /help for info.

Search the web for Python async patterns, calculate 150 * 0.35,
and generate a report on event-driven architecture. Then summarize.

[Agent starts working...]
[slow tasks get parked...]
[results arrive asynchronously...]
[final summary delivered]
```

### Commands

| Input | Action |
|-------|--------|
| Any request | The agent starts working on it |
| `/exit` | Quit the demo |
| `/help` | Show available commands |

### Configuration

| Environment Variable | Default | Description |
|---------------------|---------|-------------|
| `DEEPSEEK_API_KEY` | (required) | Your DeepSeek API key |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com/anthropic` | API endpoint |
| `DEEPSEEK_MODEL` | `deepseek-v4-pro[1m]` | Model to use |

### Running Tests

```bash
python3 -m pytest tests/ -v
# 24 tests, all passing
```

## The Mock Tools

These are the tools the agent has access to in the demo:

| Tool | Duration | What It Simulates |
|------|----------|-------------------|
| `think(thought)` | instant | Recording a reasoning step (like mental notes) |
| `calculate(expr)` | 3s | Safely evaluating a math expression |
| `search_web(query)` | 30s | Searching the web (slow — triggers parking) |
| `generate_report(topic)` | 25s | Writing a detailed report (slow — triggers parking) |
| `fetch_data(source)` | 5s | Fetching data from a source |
| `finish()` | instant | Signaling "I'm done with this task" |

In a real application, you would replace these mock implementations with actual API calls, database queries, or file operations.

## Key Design Decisions

**Why an event bus?** The AgentBus makes every component independent. The Scheduler doesn't know the AgentCore exists. The ContextMgr doesn't know about the CLI. Each piece just says "I'm interested in this type of event" and the bus handles the rest. This means you can swap out any component without touching the others.

**Why fork + merge instead of threads?** When a task parks, we don't want to lose the conversation history. But we also don't want the agent to wait. The fork creates a safe copy that the agent can keep writing to. When the slow task finishes, the result goes back to the active clipboard. The agent never loses track of what it was doing.

**Why 20 seconds?** It's a configurable threshold. Shorter means more tasks get parked (more concurrency but more context switching). Longer means fewer interruptions. 20 seconds is a reasonable default for a demo — you can tune it via `Scheduler(bus, timeout=...)`.

## Tech Stack

- **Python 3.11+** — `asyncio`, `dataclasses`, `concurrent.futures` (all stdlib)
- **httpx** — async HTTP client for the DeepSeek API
- **pytest + pytest-asyncio** — testing
- **DeepSeek API** — via Anthropic-compatible endpoint
