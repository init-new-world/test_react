import asyncio
import inspect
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

        if inspect.iscoroutinefunction(callable_fn):
            task = asyncio.create_task(callable_fn(**event.args))
        else:
            task = loop.run_in_executor(self._executor, lambda: callable_fn(**event.args))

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

    def shutdown(self, wait: bool = True, cancel_futures: bool = False):
        self._executor.shutdown(wait=wait, cancel_futures=cancel_futures)
