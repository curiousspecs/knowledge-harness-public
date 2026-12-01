# Survey 6: adjacent infrastructure (subagent report, saved 2026-11-06)

Provenance: a research-scan subagent returned this; ~28 WebFetch calls, no searches, nothing installed or run. V = it read the page in its session, C = claimed/not read. I have NOT re-checked any row; treat every row as RELAYED. GitHub pages gave no dates; dates are from PyPI pages where reached. Its Windows edition fact (Home) came from the session header; Substrate/CURRENT.md was not read.

| # | Name | Licence | Last release | Relevant functions | Windows | Weight | Risks |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 1 | DBOS Transact (Python), github.com/dbos-inc/dbos-transact-py | MIT (V) | 3.4.0, 2026-10-28 | durable workflows checkpointed to Postgres, resume at last step; durable queues; cron; pause/resume (V) | "OS independent" only; SQLite not described | medium | Postgres dependency; page half read |
| 2 | Temporal | MIT (V) | n/a | durable execution, retries (V); local dev server (C) | not verified | heavy | over-engineered; persistence of dev server unconfirmed |
| 3 | Prefect | Apache-2.0 (V) | 3.9.1, 2026-10-30 | cron, retries, caching, event automations, UI (V) | not verified | medium | persistence not described |
| 4 | Dagster | Apache-2.0 (V) | 1.13.29, 2026-11-05 | asset orchestration (C) | not verified | medium-heavy | fits data pipelines, not agent runs |
| 5 | Hatchet | MIT (V) | n/a | retries, cron, durable sleep, events, UI, OTel (V) | macOS/Linux/WSL; CLI needs Docker | heavy | poor native-Windows fit |
| 6 | Windmill | AGPLv3 (V) | n/a | waitForApproval gate, triggers, PowerShell scripts, MCP server, Git sync (V) | not stated | heavy | AGPL; Postgres, Docker, nsjail (Linux) |
| 7 | Restate | not read | n/a | durable execution, timers, OTel (V) | macOS/Linux binaries only shown | medium | no Windows binary seen |
| 8 | APScheduler 3.x | MIT (V) | 3.11.3, 2026-06-28 | persistent job stores (SQLAlchemy), runs missed jobs with cutoff (V) | pure Python (C) | light | schedules, no multi-step durability; 4.0 alpha |
| 9 | Inspect AI | MIT (V) | 0.3.287, 2026-10-31 | LLM eval framework, tools, scorers (V); logs/sandbox/approvals (C) | OS independent wheel (V) | medium | built for evals |
| 10 | Langfuse | MIT except ee (V) | n/a | OTel tracing, prompt versions, evals (V) | Docker Compose | heavy | self-host telemetry on by default |
| 11 | OTel GenAI semantic conventions | not read | n/a | span/event/metric schema for agents, MCP (C) | spec | light | spec NOT read; content moved to a new repo |
| 12 | Graphiti (Zep) | Apache-2.0 (V) | 0.31.2, 2026-10-20 | temporal facts invalidated not deleted; provenance to source episodes; hybrid search; Anthropic/Ollama (V) | no Windows section | heavy | graph DB + LLM per ingest; telemetry default on |
| 13 | mem0 | Apache-2.0 (V) | 2.2.1, 2026-09-25 | multi-level memory, temporal retrieval, docker-compose server (V) | unlisted | medium | default LLM OpenAI |
| 14 | Letta | Apache-2.0 (V) | n/a | stateful agents with memory (V) | not stated | medium | repo mid-migration |
| 15 | Cognee | Apache-2.0 (V) | 1.6.6, 2026-10-29 | memory/knowledge-graph pipeline (C) | Windows classifier (V) | medium | default stores unknown |
| 16 | prov (W3C PROV) | MIT (V) | 3.2.3, 2026-10-19 | PROV-N/JSON/O/XML read-write, NetworkX conversion (V) | OS independent | light | model library, no storage or hash chain |
| 17 | rocrate | Apache-2.0 (V) | 0.16.0, 2026-10-06 | packages data + metadata, RO-Crate 1.0-1.3, CLI (V) | Python 3.9+ | light | packaging, not live store |
| 18 | MCP Python SDK (mcp) | MIT (V) | 2.3.0, 2026-10-02 | build servers: tools, resources, prompts; stdio/HTTP/SSE (V) | unlisted | light | 2.x API differs from old tutorials |
| 19 | Quarto | MIT (V) | n/a | executable docs (Python/R/Julia/JS) (V); Windows installer (V) | yes | medium | freeze/execute provenance unchecked |
| 20 | keyring | MIT (V) | 25.7.0, 2025-11-16 | OS credential store incl. Windows Credential Locker (V) | yes | light | year old; in-process code can read secrets |
Also noted: Windows Sandbox is not supported on Windows Home (V, Microsoft doc).

## Functions seen, ranked by usefulness (agent's opinion)
1 persisted job store that survives restarts and runs missed jobs (APScheduler, DBOS); 2 resume from last completed step (DBOS and peers); 3 human approval gate that pauses without holding a worker (Windmill waitForApproval); 4 bi-temporal facts with invalidation and provenance to source (Graphiti); 5 W3C PROV serialisation (prov); 6 packaging a run with metadata (rocrate); 7 tracing vocabulary (OTel GenAI); 8 OS-credential-store secrets (keyring); 9 tool/resource server standard (MCP SDK); 10 eval harness with scorers (Inspect AI).

## Build vs reuse (the agent's OPINION)
Build thin: inbox/queue as files, append-only audit log, hash chaining (it did not search for existing tools, so absence is not established). Reuse: APScheduler with SQLite store or Windows Task Scheduler for scheduling. Reuse vocabulary only: PROV and OTel GenAI names. Reuse for export: prov, rocrate. Reuse MCP SDK for exposing tools. Do not adopt: Hatchet, Restate, Windmill, Langfuse, Windows Sandbox. Undecided: DBOS (best durable-step match, Postgres unresolved). Memory stores: Graphiti as a design reference.

## Not established (agent's list)
Most GitHub dates; Windows operation of Prefect, Dagster, DBOS, Temporal, Inspect AI, Graphiti; Restate licence; OTel stability; DBOS on SQLite; Temporal dev-server persistence; Inspect features beyond headline; not opened at all: Airflow, Task Scheduler wrappers, MLflow, Infisical, Litestream, pi-durable runners, job objects, hash-chained audit log tools.
