import asyncio
import logging
from typing import Callable, Awaitable

logger = logging.getLogger(__name__)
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
            task = asyncio.create_task(cb(event))
            task.add_done_callback(
                lambda t, cb=cb, et=event_type: _log_task_exception(t, cb, et)
            )


def _log_task_exception(task: asyncio.Task, callback: Callback, event_type: type):
    try:
        task.result()
    except Exception:
        logger.exception(
            "Subscriber %s failed handling event %s", callback.__name__, event_type.__name__
        )
