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
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        print("Error: DEEPSEEK_API_KEY environment variable not set.")
        print("Export it from your shell or set it inline:")
        print("  DEEPSEEK_API_KEY=sk-... python3 demo.py")
        sys.exit(1)
    return {
        "base_url": os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/anthropic"),
        "api_key": api_key,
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

    # Collect agent responses as they arrive
    response_queue: asyncio.Queue = asyncio.Queue()

    @bus.on(AgentMessageEvent)
    async def on_agent_message(event):
        await response_queue.put(event)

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

        print()
        await bus.emit(UserMessageEvent(content=line))

        # Wait for agent responses, printing them as they arrive.
        # Stop when no response arrives within 2 seconds of the last one.
        while True:
            try:
                event = await asyncio.wait_for(response_queue.get(), timeout=2.0)
                print(event.content)
                print()
            except asyncio.TimeoutError:
                break

    await agent.shutdown()
    scheduler.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
