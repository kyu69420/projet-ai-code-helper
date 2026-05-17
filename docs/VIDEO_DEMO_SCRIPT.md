# Video Demonstration Script (Real Demo)

Target duration: 4 to 6 minutes.

## Scene 1 - Introduction (30s)

- Show project title: "Autonomous Code Helper".
- Explain objective: autonomous agent with tools, planning, multi-step reasoning, and dynamic interaction.

## Scene 2 - Architecture Quick Tour (45s)

- Open `README.md` and show project structure.
- Open:
  - `backend/agent_model.py`
  - `backend/server.py`
  - `src/App.jsx`
- Explain frontend/backend separation.

## Scene 3 - Run the System (45s)

In terminal 1:
```bash
python -m pip install -r requirements.txt
python backend/server.py
```

In terminal 2:
```bash
npm install
npm run dev
```

Open [http://localhost:5173](http://localhost:5173).

## Scene 4 - Dynamic Interaction (60s)

- Enter a vague task: "help me".
- Show clarification behavior and suggested refinements.
- Click a suggestion and run it.

## Scene 5 - Multi-step Reasoning + Tools (60-90s)

- Enter a specific task:
  - "Fix failing unit tests in user service and explain root cause."
- Show:
  - generated plan steps,
  - tool activity (`CodeSearch`, `TestRunner`, `PatchEngine`),
  - final summary.

## Scene 6 - Dashboard Evidence (30s)

- Highlight memory and stats:
  - tasks completed
  - tools executed
  - plans generated

## Scene 7 - Close with Limitations & Roadmap (30s)

- Mention current limits (simulated tools, no persistent memory).
- Mention next iteration:
  - real LLM,
  - real tool adapters,
  - production security and observability.
