from dataclasses import dataclass, field
from typing import Any
import asyncio
import httpx


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict


@dataclass
class LLMResponse:
    text: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)

    @property
    def is_text(self) -> bool:
        return self.text is not None and not self.tool_calls

    @property
    def is_tool_call(self) -> bool:
        return len(self.tool_calls) > 0


class LLMClient:
    def __init__(self, base_url: str, api_key: str, model: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(120.0))
        return self._client

    async def chat(self, messages: list[dict], tools: list[dict]) -> LLMResponse:
        client = await self._get_client()
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        body = {
            "model": self.model,
            "max_tokens": 4096,
            "messages": messages,
            "tools": tools,
        }
        last_error = None
        for attempt in range(2):
            try:
                resp = await client.post(
                    f"{self.base_url}/v1/messages",
                    headers=headers,
                    json=body,
                )
                resp.raise_for_status()
                return self._parse_response(resp.json())
            except httpx.HTTPStatusError as e:
                last_error = e
                if attempt < 1:
                    await asyncio.sleep(2 ** attempt)  # exponential backoff
            except httpx.RequestError as e:
                last_error = e
                if attempt < 1:
                    await asyncio.sleep(1)
        raise last_error

    def _parse_response(self, data: dict) -> LLMResponse:
        content = data.get("content", [])
        text = None
        tool_calls = []
        for block in content:
            if block["type"] == "text":
                text = block["text"]
            elif block["type"] == "tool_use":
                tool_calls.append(ToolCall(
                    id=block["id"],
                    name=block["name"],
                    input=block["input"],
                ))
        return LLMResponse(text=text, tool_calls=tool_calls)

    async def close(self):
        if self._client:
            await self._client.aclose()
            self._client = None
