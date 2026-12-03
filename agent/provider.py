"""Chat Completions backend for the one-based action number used by VGC-Bench."""

from __future__ import annotations

import asyncio
import os

import httpx
from dotenv import load_dotenv

from .prompts import SYSTEM_PROMPT


class ModelError(RuntimeError):
    """Public diagnostic that never includes a key or server response body."""


class Model:
    def __init__(self) -> None:
        load_dotenv(".env")
        self.name = os.getenv("OPENAI_MODEL") or "gpt-4o-mini"
        self.key = os.getenv("OPENAI_API_KEY")
        if not self.key:
            raise ValueError("请先在本目录的 .env 中配置 OPENAI_API_KEY。")
        base_url = os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1"
        self.url = base_url.rstrip("/") + "/chat/completions"

    def __call__(self, prompt: str, count: int, timeout: float) -> int:
        return asyncio.run(self.request(prompt, count, timeout))

    async def request(self, prompt: str, count: int, timeout: float) -> int:
        data = {
            "model": self.name,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
        }
        try:
            async with asyncio.timeout(timeout), httpx.AsyncClient(timeout=timeout) as client:
                response = await client.post(
                    self.url, json=data, headers={"Authorization": f"Bearer {self.key}"}
                )
        except (TimeoutError, httpx.TimeoutException):
            raise ModelError("model request timed out") from None
        except httpx.HTTPError as exc:
            raise ModelError(f"model connection failed ({type(exc).__name__})") from None
        if response.status_code != 200:
            raise ModelError(f"model service returned HTTP {response.status_code}")
        try:
            text = response.json()["choices"][0]["message"]["content"].strip()
            if text.isascii() and text.isdecimal() and 1 <= int(text) <= count:
                return int(text)
        except (AttributeError, KeyError, TypeError, ValueError, IndexError):
            pass
        raise ModelError("model did not return a legal option number")
