"""OpenAI-compatible chat streaming (gpt-*, local proxies, LM Studio…)."""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator


def llm_enabled() -> bool:
    key = os.environ.get("OPENAI_API_KEY")
    return bool(key and str(key).strip())


def llm_base_url() -> str:
    return (
        os.environ.get("OPENAI_BASE_URL")
        or os.environ.get("OPENAI_API_BASE")
        or "https://api.openai.com"
    ).strip().rstrip("/")


def llm_model() -> str:
    return (os.environ.get("OPENAI_CHAT_MODEL") or "gpt-4o-mini").strip()


def llm_api_key() -> str:
    return (os.environ.get("OPENAI_API_KEY") or "").strip()


SYSTEM_PROMPT = """Tu es un assistant polyvalent, clair et factuel.
- Réponds en français lorsque l’utilisateur écrit en français.
- Pour la programmation : explique, propose du code si utile, signale les limites sans inventer des détails.
- Reste concis sauf si l’utilisateur demande une réponse détaillée.
- Si une demande nécessiterait une action hors chat (installer des paquets, lire les fichiers locaux…), résume une marche à suivre plutôt que de simuler avoir exécuté quoi que ce soit."""

MAX_HISTORY_CHARS = 56_000


def clip_messages(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    """Keep the tail of history under a loose character budget."""
    out: list[dict[str, str]] = []
    total = 0
    for m in reversed(messages):
        c = m.get("content") or ""
        if total + len(c) > MAX_HISTORY_CHARS:
            break
        out.append({"role": m["role"], "content": c})
        total += len(c)
    return list(reversed(out))


async def stream_chat_completion(history: list[dict[str, str]]) -> AsyncIterator[str]:
    import httpx

    payload_messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    payload_messages.extend(clip_messages(history))

    url = f"{llm_base_url()}/v1/chat/completions"
    body = {"model": llm_model(), "messages": payload_messages, "stream": True}
    headers = {
        "Authorization": f"Bearer {llm_api_key()}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=30.0)) as client:
        async with client.stream("POST", url, headers=headers, json=body) as resp:
            if resp.status_code >= 400:
                text = await resp.aread()
                raise RuntimeError(
                    f"LLM HTTP {resp.status_code}: {text.decode('utf-8', errors='replace')[:800]}"
                )
            async for line in resp.aiter_lines():
                if not line or not line.startswith("data:"):
                    continue
                data = line[5:].lstrip()
                if data == "[DONE]":
                    break
                try:
                    obj = json.loads(data)
                except json.JSONDecodeError:
                    continue
                choices = obj.get("choices") or []
                if not choices:
                    continue
                delta = (choices[0] or {}).get("delta") or {}
                chunk = delta.get("content")
                if chunk:
                    yield chunk
