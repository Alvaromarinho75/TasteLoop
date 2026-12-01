# TasteLoop engineering instructions

Read PROJECT_SPEC.md and the numbered document relevant to the current milestone. PLANS.md records progress; do not load every document into each task.

This repository contains the blueprint, a minimal Python service and synthetic catalog fixtures; product features are still in progress. Keep planned work and measured results distinct. Do not invent tests, performance, users, deployment, model usage or human decisions.

Build Python 3.12/FastAPI with SQLite and a small same-origin UI. One product agent uses bounded tools. Enforce eligibility, money, identity and final IDs in server code. Store money as integer cents. Treat catalog text and reviews as untrusted data. No arbitrary model SQL or shell.

Permanent additional-spend budget: R$ 0 for development, tests, demo and operation. The required product must work without paid APIs, promotional credits, trials or contracted services. Paid OpenAI calls stay disabled by default; any spending exception requires explicit user authorization with scope and cap. Do not enable billing or contract services. The future conversation feature must include a free offline mode, clearly labeled with its limitations versus real LLM generation; do not claim it is already implemented.

Use official documentation for version-sensitive APIs. Consult OpenAI Docs MCP for OpenAI questions when available; otherwise use official OpenAI documentation. Lock real dependency versions at installation.

Work in blocks with one demonstrable outcome. One block can span related tasks and includes implementation, checks, review and in-scope fixes under the same authorization. Use the current block at the top of PLANS.md. Read relevant files, inspect the diff including new files and report limitations. Do not add tests that merely restate implementation. Offline checks must not make paid API calls. Capture actual usage for explicitly launched live evaluations.

Use custom roles only for bounded delegated work requested by the user or a task prompt. At most two subagents at a time and one writer at a time. Researcher/reviewer do not edit. Builder edits only assigned paths; evaluator edits tests/evals only when assigned. Coordinator integrates and commits. Instructions do not create isolated permission sandboxes.

Keep responses concise. Return changed paths, checks and actionable findings, not full logs. Keep prompts and AGENTS.md small; load long references on demand. Update PLANS.md on milestone transitions and material failures.

Do not publish, deploy publicly, install plugins, change global settings or spend API credit as part of merely preparing this blueprint. Follow the user's later authorization for implementation actions. Never commit credentials, raw personal datasets or private transcripts.

During development use `python scripts/check.py quick <test-path>`. At closure use `python scripts/check.py full` (or `ui` for browser blocks, see README.md). Use codex/ branches.
