# Copilot Instructions – Multi-Agent Litigation Preparation Workspace

- Source of truth: docs/REQUIREMENTS.md, docs/SCHEMA.sql, docs/COPILOT_PLAYBOOK.md.
- Stack: Python, FastAPI, PostgreSQL (Shared Case State), Docker, basic CI.
- Agents: Document Analyst, Evidence Retrieval (RAG), Timeline, Risk and Review,
  Report Coordinator. Document Analyst and Evidence Retrieval run in PARALLEL.
- Guards and Preconditions: documents uploaded, index built. Run before upload
  must return 400 "No documents uploaded". Oversized file must return 413.
- Every evidence item MUST carry doc_id + page/line citation (guardrail).
- Every agent run MUST write to agent execution logs (status, start/end, stack trace).
- LLM, embeddings, vector store, and OCR MUST be behind interfaces so tests can mock them.
- Work ONE playbook phase at a time. Never implement a later phase unasked.
- Follow docs/SCHEMA.sql exactly for models and migrations.
- Items marked [OPEN] in REQUIREMENTS.md must be asked about, not assumed.