from __future__ import annotations

from typing import Any, Optional
from openai import AsyncOpenAI
from config import settings


class TrueFoundryClient:
    """A1 & G2: Calls models routed through the TrueFoundry AI Gateway."""

    def __init__(self) -> None:
        self._client = AsyncOpenAI(
            base_url=settings.TRUEFOUNDRY_BASE_URL,
            api_key=settings.TRUEFOUNDRY_API_KEY or "missing-key",
        )

    async def chat(
        self,
        messages: list[dict[str, Any]],
        model: Optional[str] = None,
        tools: Optional[list[dict[str, Any]]] = None,
        response_format: Optional[dict[str, Any]] = None,
        temperature: float = 0.0,
    ) -> Any:
        kwargs: dict[str, Any] = {
            "model": model or settings.PLANNER_MODEL,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        if response_format:
            kwargs["response_format"] = response_format

        return await self._client.chat.completions.create(**kwargs)

    async def simple_reply(self, prompt: str, model: Optional[str] = None) -> str:
        resp = await self.chat(
            messages=[{"role": "user", "content": prompt}],
            model=model or settings.PLANNER_MODEL,
        )
        return resp.choices[0].message.content or ""
