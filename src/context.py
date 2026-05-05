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
