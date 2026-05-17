# Autonomous Code Helper (React + Python)

An autonomous agent prototype that solves coding tasks with:
- tool orchestration (2+ tools)
- action planning
- multi-step reasoning
- dynamic interaction
- mandatory user interface

This project is designed as a realistic application structure (frontend + backend API).

## Project Structure

```text
my-app/
  backend/
    agent_model.py         # Autonomous agent logic (planning + tool selection)
    server.py              # FastAPI server and API routes
  src/
    App.jsx                # UI workflow, chat interaction, API calls
    App.css                # Application styles
    index.css              # Global styles
  docs/
    ARCHITECTURE.md
    VIDEO_DEMO_SCRIPT.md
    PRESENTATION_15_MIN.md
  requirements.txt
  package.json
```

## Core Features

1. **Tools (>=2)**
   - `CodeSearch`
   - `PlanBuilder`
   - `PatchEngine`
   - `TestRunner`

2. **Planning**
   - Generates a task-specific plan (debug/feature/refactor/analyze).

3. **Multi-step reasoning**
   - Produces step-by-step logs and final synthesis.

4. **Dynamic interaction**
   - Clarifies vague requests and proposes suggestions.

5. **UI (Mandatory)**
   - Chat area
   - Plan panel
   - Tool activity panel
   - Memory and metrics

## Run Locally

### 1) Frontend

```bash
npm install
npm run dev
```

Frontend URL: [http://localhost:5173](http://localhost:5173)

### 2) Python Backend

```bash
python -m pip install -r requirements.txt
python backend/server.py
```

Backend URL: [http://127.0.0.1:8000](http://127.0.0.1:8000)

Health check:

```bash
curl http://127.0.0.1:8000/health
```

The `/health` response includes `llm_configured` and `llm_model` once `OPENAI_API_KEY` is set.

### Optional — general chat (OpenAI-compatible LLM)

Set environment variables before starting the backend, then reload the frontend:

```bash
set OPENAI_API_KEY=your_key_here
# Optional: LM Studio / vLLM / Azure OpenAI-compatible base URL
set OPENAI_BASE_URL=https://api.openai.com
set OPENAI_CHAT_MODEL=gpt-4o-mini
python backend/server.py
```

Behaviour: **if executable code can be inferred** from `task` + `code`, the deterministic local fixer runs. **Otherwise**, when a key is set, the assistant answers with normal multi-turn conversation using the streamed chat completions API (`messages` tail from the UI).

## API

### POST `/api/agent/run`

Request:

```json
{
  "task": "Explain async/await in JavaScript briefly",
  "code": "",
  "messages": [
    { "role": "user", "content": "Hi" },
    { "role": "assistant", "content": "Hello! How can I help?" }
  ]
}
```

Response (shape):

```json
{
  "goal": "feature",
  "plan": ["...", "..."],
  "tool_logs": [{ "type": "step", "title": "...", "details": "..." }],
  "tools_used": ["CodeSearch", "PlanBuilder", "PatchEngine", "TestRunner"],
  "result_summary": "Feature strategy prepared with phased implementation and validation."
}
```

## Documentation and Presentation Assets

- Technical architecture: `docs/ARCHITECTURE.md`
- Video demo guide: `docs/VIDEO_DEMO_SCRIPT.md`
- 15-minute presentation: `docs/PRESENTATION_15_MIN.md`

## Limitations (Current Version)

- Tool execution is simulated heuristically (no real filesystem edits/tests).
- No external LLM connected yet.
- No persistent storage for sessions/history.
- Basic security model (no authentication/rate limiting).

## Improvement Roadmap

- Integrate a real LLM (OpenAI/local model).
- Connect tools to real executors (search, test, patch).
- Add persistent memory (Redis/PostgreSQL).
- Add auth, quotas, and observability (logs/metrics/traces).
