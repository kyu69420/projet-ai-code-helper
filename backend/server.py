import asyncio
import json
import uuid
from typing import Any, Literal

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from agent_model import AutonomousCodeAgent
from llm_chat import llm_enabled, llm_model, stream_chat_completion

app = FastAPI(title="Autonomous Code Helper API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

agent = AutonomousCodeAgent()


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(default="", max_length=48000)


class AgentRequest(BaseModel):
    task: str = Field(default="", max_length=4000)
    code: str = Field(default="", max_length=200000)
    messages: list[ChatTurn] = Field(default_factory=list)


# Explicit rebuild kept as a safety net for some environments.
ChatTurn.model_rebuild()
AgentRequest.model_rebuild()


def _merge_inputs(task: str, code: str) -> str:
    return agent._merge_code_inputs(task.strip(), code.strip())


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "llm_configured": llm_enabled(), "llm_model": llm_model()}


def run_orchestrator(payload: AgentRequest) -> dict[str, Any]:
    """Pick code-fix vs general chat vs offline banner."""
    utterance = payload.task.strip()
    raw = _merge_inputs(payload.task, payload.code)

    if raw:
        return agent.run(payload.task, payload.code)

    if llm_enabled():
        history: list[dict[str, str]] = []
        for m in payload.messages:
            c = (m.content or "").strip()
            if c:
                history.append({"role": m.role, "content": c})
        if utterance:
            last = history[-1] if history else None
            if last is None or last["role"] != "user" or last["content"] != utterance:
                history.append({"role": "user", "content": utterance})
        if not history:
            return {
                "goal": "need_input",
                "plan": [],
                "tool_logs": [],
                "tools_used": [],
                "result_summary": "Message vide.",
                "response_text": "Écris un message pour chatter avec l’IA ou colle du code à corriger.",
                "fixed_code": "",
                "original_code": "",
                "changes": [],
            }
        return {
            "goal": "chat_llm_pending",
            "plan": [],
            "tool_logs": [],
            "tools_used": [],
            "result_summary": "Stream required for LLM path.",
            "response_text": "",
            "fixed_code": "",
            "original_code": "",
            "changes": [],
            "_history": history,
        }

    if utterance:
        return agent.run(payload.task, "")
    return {
        "goal": "need_input",
        "plan": [],
        "tool_logs": [],
        "tools_used": [],
        "result_summary": "Rien à traiter.",
        "response_text": "Écris un message dans le champ prévu ou colle du code à corriger.",
        "fixed_code": "",
        "original_code": "",
        "changes": [],
    }


@app.post("/api/agent/run")
async def run_agent(payload: AgentRequest) -> dict[str, Any]:
    result = await asyncio.to_thread(run_orchestrator, payload)
    if result.get("goal") == "chat_llm_pending":
        history = result.pop("_history", [])
        text_parts: list[str] = []
        async for delta in stream_chat_completion(history):
            text_parts.append(delta)
        full = "".join(text_parts).strip()
        return {
            "goal": "chat_llm",
            "plan": [],
            "tool_logs": [
                {
                    "type": "tool",
                    "title": "Assistant IA",
                    "details": f"Modèle {llm_model()}",
                },
            ],
            "tools_used": ["LLMChat"],
            "result_summary": "Réponse conversationnelle.",
            "response_text": full or "(Réponse vide du modèle)",
            "fixed_code": "",
            "original_code": "",
            "changes": [],
        }
    return result


@app.post("/api/agent/run/stream")
async def run_agent_stream(payload: AgentRequest) -> StreamingResponse:
    """NDJSON stream: code-fix path simulated word chunks; LLM uses real deltas."""

    async def event_generator() -> Any:
        first = await asyncio.to_thread(run_orchestrator, payload)

        # —— Pure LLM path —— #
        if first.get("goal") == "chat_llm_pending":
            history = first.get("_history") or []
            full_buf = ""
            try:
                async for delta in stream_chat_completion(history):
                    full_buf += delta
                    yield json.dumps({"type": "text", "content": delta}) + "\n"
            except Exception as e:
                msg = f"Erreur IA : {e!s}".replace("\n", " ")[:2000]
                full_buf = msg
                yield json.dumps({"type": "text", "content": msg}) + "\n"
            rid = uuid.uuid4().hex[:10]
            result = {
                "goal": "chat_llm",
                "plan": [],
                "tool_logs": [
                    {
                        "type": "tool",
                        "title": "Assistant IA",
                        "details": f"Modèle {llm_model()} · req {rid}",
                    },
                ],
                "tools_used": ["LLMChat"],
                "result_summary": "Réponse conversationnelle.",
                "response_text": full_buf.strip(),
                "fixed_code": "",
                "original_code": "",
                "changes": [],
            }
            yield json.dumps({"type": "complete", "payload": result}) + "\n"
            return

        # —— Code fix path (deterministic agent) —— #
        text = first.get("response_text") or ""
        words = text.split()
        if not words:
            yield json.dumps({"type": "complete", "payload": first}) + "\n"
            return
        for i, word in enumerate(words):
            chunk = word + (" " if i < len(words) - 1 else "")
            yield json.dumps({"type": "text", "content": chunk}) + "\n"
            await asyncio.sleep(0.022)
        yield json.dumps({"type": "complete", "payload": first}) + "\n"

    return StreamingResponse(event_generator(), media_type="application/x-ndjson")


if __name__ == "__main__":
    uvicorn.run("server:app", host="127.0.0.1", port=8000, reload=False)
