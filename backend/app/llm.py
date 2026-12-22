# app/llm.py — thin wrapper around Groq used by admin tooling (question generation)
import json
import os
import re
from typing import Any, List, Optional

from app.config import settings

GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
_client = None


def _get_client():
    global _client
    if _client is None:
        from groq import Groq
        key = settings.groq_api_key or os.getenv("GROQ_API_KEY")
        if not key:
            raise RuntimeError("GROQ_API_KEY is not set.")
        _client = Groq(api_key=key)
    return _client


def complete(messages: List[dict], temperature: float = 0.4, max_tokens: int = 2048) -> str:
    resp = _get_client().chat.completions.create(
        model=GROQ_MODEL, messages=messages, temperature=temperature, max_tokens=max_tokens
    )
    return resp.choices[0].message.content or ""


def extract_json(text: str) -> Optional[Any]:
    """Pull the first JSON array/object out of an LLM reply (handles ``` fences and chatter)."""
    text = re.sub(r"```(?:json)?", "", text).strip()
    for opener, closer in (("[", "]"), ("{", "}")):
        start, end = text.find(opener), text.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                continue
    return None
