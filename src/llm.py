from dataclasses import dataclass, field
from typing import Any
import asyncio
import httpx
from urllib.parse import urlparse


@dataclass
class CacheMetrics:
    hit_tokens: int = 0
    miss_tokens: int = 0
    
    @property
    def total_tokens(self) -> int:
        return self.hit_tokens + self.miss_tokens
    
    @property
    def hit_rate(self) -> float:
        if self.total_tokens == 0:
            return 0.0
        return (self.hit_tokens / self.total_tokens) * 100


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict


@dataclass
class LLMResponse:
    text: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)
    cache_metrics: CacheMetrics = field(default_factory=CacheMetrics)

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
        self._platform = self._detect_platform(base_url)
    
    def _detect_platform(self, base_url: str) -> str:
        """根据域名严格检测平台类型"""
        parsed = urlparse(base_url)
        hostname = parsed.hostname.lower() if parsed.hostname else ""
        
        if "deepseek" in hostname:
            return "deepseek"
        elif "anthropic" in hostname:
            return "anthropic"
        else:
            return "generic"

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(120.0))
        return self._client

    def _parse_cache_metrics(self, usage: dict) -> CacheMetrics:
        """根据平台类型解析缓存指标"""
        if self._platform == "deepseek":
            return CacheMetrics(
                hit_tokens=usage.get("prompt_cache_hit_tokens", 0),
                miss_tokens=usage.get("prompt_cache_miss_tokens", 0)
            )
        elif self._platform == "anthropic":
            return CacheMetrics(
                hit_tokens=usage.get("cache_read_input_tokens", 0),
                miss_tokens=usage.get("cache_creation_input_tokens", 0)
            )
        else:
            hit = usage.get("prompt_cache_hit_tokens", 0) or usage.get("cache_read_input_tokens", 0)
            miss = usage.get("prompt_cache_miss_tokens", 0) or usage.get("cache_creation_input_tokens", 0)
            return CacheMetrics(hit_tokens=hit, miss_tokens=miss)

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
        
        if self._platform == "anthropic":
            body["cache_control"] = {"type": "ephemeral"}
        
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
                    await asyncio.sleep(2 ** attempt)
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
        
        usage = data.get("usage", {})
        cache_metrics = self._parse_cache_metrics(usage)
        
        return LLMResponse(text=text, tool_calls=tool_calls, cache_metrics=cache_metrics)

    async def close(self):
        if self._client:
            await self._client.aclose()
            self._client = None
