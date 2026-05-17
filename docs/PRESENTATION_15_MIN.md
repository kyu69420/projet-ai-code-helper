# 15-Minute Presentation Plan

## Slide 1 (1 min) - Title and Problem

- Project: Autonomous Code Helper.
- Problem: developers need faster task decomposition and execution guidance.
- Goal: intelligent assistant close to real application behavior.

## Slide 2 (1 min) - Objectives and Requirements

- Tools (2+)
- Planning
- Multi-step reasoning
- Dynamic interaction
- Mandatory UI

## Slide 3 (2 min) - System Architecture

- Frontend React for interaction and visualization.
- Backend FastAPI for autonomous logic.
- API contract between both layers.

## Slide 4 (2 min) - Agent Internals

- Intent inference (`debug`, `feature`, `refactor`, `analyze`)
- Plan generation
- Tool selection strategy
- Structured reasoning output

## Slide 5 (2 min) - User Experience

- Chat workflow
- Clarification for ambiguous requests
- Plan, tool logs, memory, metrics panels

## Slide 6 (2 min) - Live Demo

- Start backend and frontend
- Run one ambiguous task and one specific task
- Show output interpretation

## Slide 7 (2 min) - Technical Decisions

- Why FastAPI
- Why React/Vite
- Why JSON structured payloads

## Slide 8 (2 min) - Limits and Risks

- Simulated tools, no direct repo execution
- Basic intent model
- No persistence/auth/rate limiting

## Slide 9 (1 min) - Improvements and Roadmap

- Real LLM integration
- Real tool adapters (search/test/patch)
- Persistence + observability + security hardening

## Slide 10 (Final minute) - Conclusion and Q&A

- Requirement coverage recap
- Value delivered
- Next milestones
