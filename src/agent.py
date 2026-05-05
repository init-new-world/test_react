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
                        # finish() stops the agent
                        if tc.name == "finish":
                            self._running = False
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
