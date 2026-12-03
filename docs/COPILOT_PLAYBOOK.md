# Copilot Playbook – Multi-Agent Litigation Preparation Workspace

## How to use this playbook
1. Keep `docs/REQUIREMENTS.md` (scope, design, workflow, test cases) and `docs/SCHEMA.sql` in the repo.
2. Start every Copilot Chat / agent session with:
   `#file:docs/REQUIREMENTS.md #file:docs/SCHEMA.sql #file:docs/COPILOT_PLAYBOOK.md`
3. Run ONE phase prompt at a time. Do not move to the next phase until the
   "Definition of Done" checklist for the current phase is green.
4. After each phase, ask Copilot: "Summarise what you implemented against the
   Definition of Done for Phase N and list any deviations."

## Context anchors (paste into every session)
- System: FastAPI orchestrator coordinating five agents over a Shared Case State
  persisted in PostgreSQL; large artifacts optionally in Object Storage.
- Agents: Document Analyst, Evidence Retrieval (RAG), Timeline, Risk and Review,
  Report Coordinator.
- Execution flow: ingest + index -> Document Analyst and Evidence Retrieval in
  PARALLEL -> Timeline and Risk and Review -> Report Coordinator -> publish via API.
- Guards and Preconditions: documents uploaded, index built.
- Outputs: case summary, timeline, key individuals, evidence table, open
  questions, human review list; per-agent and per-case logs/status.

---

## Phase 0 – Foundations and Shared Case State
### Prompt
Scaffold the project (Python 3.11+, FastAPI, Docker, PostgreSQL). Create the
folder layout app/api, app/agents, app/orchestrator, app/rag, app/models,
app/db, app/guards, app/logging, tests/, scripts/, docker/. Implement SQLAlchemy
models and an Alembic initial migration that exactly matches docs/SCHEMA.sql.
Add a config module with LLM_PROVIDER, EMBEDDING_MODEL, VECTOR_STORE, OCR_TOOL,
MAX_UPLOAD_SIZE_MB, CITATION_RETRY_COUNT. Add Dockerfile, docker-compose
(api + postgres), pytest config, pre-commit, GitHub Actions CI (lint + tests).
### Definition of Done
- [ ] `docker-compose up` starts api + postgres
- [ ] Migration creates every table in docs/SCHEMA.sql
- [ ] Config placeholders exist for all open decisions
- [ ] CI green

## Phase 1 – API Layer, Ingestion, Guards
### Prompt
Implement POST /cases, POST /cases/{case_id}/documents (OCR-if-needed behind an
interface, 413 on oversized file, corrupted file -> document status failed with
error, other files still accepted), POST /cases/{case_id}/run with Guards and
Preconditions (400 {"detail":"No documents uploaded"} when zero docs; build index
if not built), and stub GET /status, /timeline, /report, /logs.
Tests: happy upload, 413, corrupted doc flagged, 400 run-before-upload,
empty corpus graceful message.
### Definition of Done
- [ ] Oversized File, API Misuse, Corrupted Document, Empty Corpus tests pass
- [ ] Case remains intact after a 413

## Phase 2 – RAG Data Plane
### Prompt
Implement Chunker (doc_id, page, line/char offsets), Embedder interface,
VectorStore interface + concrete implementation, Retriever (doc_id, page, line
reference, passage text), GroundedGenerator (every evidence item cited) and the
Citation Guardrail (reject uncited -> retry CITATION_RETRY_COUNT -> mark failed
and log reason in agent_execution_logs).
### Definition of Done
- [ ] Evidence Citations Present test passes
- [ ] Missing Citations guardrail test passes

## Phase 3 – Orchestrator and Parallel Agents
### Prompt
Implement the async orchestrator (Stage 1 parallel: Document Analyst +
Evidence Retrieval; Stage 2: Timeline + Risk and Review; Stage 3: Report
Coordinator). Every agent run writes to agent_execution_logs and updates
case_status progress. Partial failure: capture stack trace, mark agent failed,
continue remaining agents. Implement DocumentAnalystAgent (per-doc + corpus
summaries; people, organizations, dates, topics) and EvidenceRetrievalAgent.
### Definition of Done
- [ ] Parallel Execution test (overlapping windows) passes
- [ ] Partial Agent Failure test passes with stack trace logged

## Phase 4 – Timeline and Risk and Review Agents
### Prompt
Implement TimelineAgent (normalize DD-MM-YYYY, Month Name, ISO; preserve
original span; chronological order; flag conflicts when documents disagree on a
date for the same event; set case_status.conflict_detected; note gaps) and
RiskAndReviewAgent (privilege/confidentiality indicators such as
"Attorney-Client Privileged", PII patterns; emit risk_flags with reasons;
populate human_review_list).
### Definition of Done
- [ ] Timeline Normalization, Conflicting Dates, Risk Flagging tests pass
- [ ] Status shows "conflict detected"

## Phase 5 – Report Coordinator and Human Review
### Prompt
Implement ReportCoordinatorAgent: aggregate summaries, entities, timeline,
evidence table, risk flags; resolve simple inconsistencies and record each
resolution; surface unresolved conflicts and open questions; note failed/missing
documents and failed agents; emit Final Review Package (JSON + Markdown) with
case summary, timeline, evidence table, key individuals, open questions, human
review list. Add POST /cases/{case_id}/review for reviewer decisions and case
notes, enabling finalization.
### Definition of Done
- [ ] Report Completeness test passes (all six sections)
- [ ] Corrupted Document -> report notes missing doc
- [ ] Partial Agent Failure -> report contains partial results + failure note

## Phase 6 – Observability and UI
### Prompt
Finalize GET /status (overall, per-agent, progress, conflict_detected),
/timeline, /report, /logs (filterable per agent and per case, includes stack
traces). Structured JSON logging with case_id and agent_name. Minimal web UI (or
Swagger UI) with per-agent progress bars, log stream, artifact viewers, and
prominent "conflict detected" indicator.
### Definition of Done
- [ ] All GET endpoints tested
- [ ] UI shows progress bars, logs, artifacts

## Phase 7 – Tests, Demo, Deployment, CI
### Prompt
Create tests/test_positive.py (6 cases) and tests/test_negative.py (7 cases)
using synthetic PDFs and mocked LLM/embeddings. Create scripts/demo.py
demonstrating conflict detection and review gating. Harden Docker (multi-stage,
healthchecks, .env.example, Makefile). CI: lint, tests, docker build, coverage.
Complete README with tools table (name, license, URL, purpose) and versions.
### Definition of Done
- [ ] 13 test cases green in CI
- [ ] Demo script runs end to end
- [ ] Deployment scripts and README complete

---

## Final Delivery Summary (fill in after Phase 7)
| Deliverable | Status | Evidence |
|---|---|---|
| FastAPI service with core endpoints | | |
| Multi-agent pipeline (5 agents) | | |
| Shared case-state store and artifacts | | |
| Minimal web UI / Swagger UI | | |
| Test suite + demo script | | |
| Deployment scripts and basic CI | | |