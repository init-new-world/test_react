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
