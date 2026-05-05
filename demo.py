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
        "api_key": os.environ.get("DEEPSEEK_API_KEY", "REDACTED"),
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
