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
